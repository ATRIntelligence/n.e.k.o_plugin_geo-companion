from __future__ import annotations

import asyncio
import hashlib
import json
import threading
import time
from pathlib import Path
from typing import Any

from plugin.sdk.plugin import (
    Err,
    NekoPluginBase,
    Ok,
    SdkError,
    lifecycle,
    llm_tool,
    neko_plugin,
    plugin_entry,
    timer_interval,
    tr,
)

from .capture.windows import CaptureError, WindowsWindowCapture, select_game_window
from .geo_core.frame_tracker import FrameTracker
from .geo_core.evidence import EvidenceManager
from .geo_core.knowledge import KnowledgeBase
from .geo_core.round_manager import RoundManager
from .geo_core.vision import build_frame_prompt


@neko_plugin
class NekoGeoCompanion(NekoPluginBase):
    """Windows-first GeoGuessr/Tuxun companion for N.E.K.O."""

    def __init__(self, ctx: Any):
        super().__init__(ctx)
        # Keep the plugin instantiable on non-Windows hosts; the Win32 capture
        # adapter only exists where it can actually run.
        try:
            self._capture: WindowsWindowCapture | None = WindowsWindowCapture()
            self._capture_error: str | None = None
        except RuntimeError as exc:
            self._capture = None
            self._capture_error = str(exc)
        self._knowledge = KnowledgeBase(
            self.config_dir / "knowledge",
            fallback_root=Path(__file__).parent / "knowledge",
        )
        self._state_lock = threading.RLock()
        self._last_image_hash: str | None = None
        self._last_upload_at = 0.0
        self._last_window_key: str | None = None
        self._frame_tracker = FrameTracker()
        self._last_analysis_at = 0.0
        self._pending_scene_change = False
        self._pending_scene_change_fallback = False
        self._session_file = self.data_path("round_session.json")
        self._session_file.parent.mkdir(parents=True, exist_ok=True)
        self._session = self._load_session()
        self._evidence_manager = EvidenceManager(self._session, self._state_lock)

    async def _geo_config(self) -> dict:
        cfg = await self.config.dump()
        return cfg.get("geo", {}) if isinstance(cfg, dict) else {}

    def _load_session(self) -> dict:
        if self._session_file.exists():
            try:
                data = json.loads(self._session_file.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    data.setdefault("round_id", "round-1")
                    data.setdefault("game", "unknown")
                    data.setdefault("evidence", [])
                    data.setdefault("evidence_relations", [])
                    data.setdefault("evidence_relation_sequence", 0)
                    data.setdefault("started_at", time.time())
                    data.setdefault("game_state", "unknown")
                    data.setdefault("pending_game_state", "")
                    data.setdefault("pending_state_count", 0)
                    data.setdefault("game_round_number", 0)
                    data.setdefault("round_frames", 0)
                    return data
            except (OSError, json.JSONDecodeError):
                self.logger.warning("Could not read saved round session; starting a fresh one.")
        return {
            "round_id": f"round-{int(time.time())}",
            "game": "unknown",
            "started_at": time.time(),
            "evidence": [],
            "evidence_relations": [],
            "evidence_relation_sequence": 0,
            "game_state": "unknown",
            "pending_game_state": "",
            "pending_state_count": 0,
            "game_round_number": 0,
            "round_frames": 0,
        }

    def _save_session(self) -> None:
        with self._state_lock:
            tmp = self._session_file.with_suffix(".tmp")
            tmp.write_text(
                json.dumps(self._session, ensure_ascii=False, indent=2),
                encoding="utf-8",
            )
            tmp.replace(self._session_file)

    @lifecycle(id="startup")
    async def on_startup(self, **_):
        self._knowledge.load()
        self.logger.info("Neko Geo Companion ready; automatic capture is disabled by default.")
        report = self._knowledge.load_report
        if report["errors"] or report["warnings"]:
            self.logger.warning(
                "Knowledge base loaded with %s error(s) and %s warning(s).",
                len(report["errors"]), len(report["warnings"]),
            )
        return Ok({
            "status": "ready",
            "knowledge_records": self._knowledge.count,
            "knowledge_load_report": report,
            "capture_enabled": False,
        })

    @lifecycle(id="shutdown")
    async def on_shutdown(self, **_):
        self._save_session()
        return Ok({"status": "stopped"})

    @lifecycle(id="config_change")
    async def on_config_change(self, new_config=None, **_):
        # Timer reads live config on each tick, so no cached config needs updating.
        return Ok({"status": "config_refreshed"})

    @timer_interval(
        id="geo_capture_monitor",
        seconds=5,
        name="Geo Companion smart frame monitor",
        auto_start=True,
    )
    async def monitor_game_window(self, **_):
        """Capture cheaply and send only baseline/significant frames for vision analysis."""
        geo = await self._geo_config()
        if not geo.get("capture_enabled", False):
            return Ok({"status": "capture_disabled"})

        analysis_interval = max(10, int(geo.get("analysis_interval_seconds", 25)))
        state_confirm_interval = max(8, int(geo.get("state_confirmation_interval_seconds", 10)))
        self._frame_tracker.threshold = max(0.01, min(1.0, float(geo.get("min_scene_change", 0.18))))
        keywords = geo.get("window_title_keywords") or ["GeoGuessr", "图寻", "Tuxun"]
        only_foreground = bool(geo.get("capture_only_when_game_is_foreground", True))

        try:
            if self._capture is None:
                return Ok({"status": "capture_unavailable", "reason": self._capture_error or "capture adapter unavailable"})
            window = await asyncio.to_thread(self._capture.find_game_window, keywords, only_foreground)
            if not window:
                return Ok({"status": "game_window_not_found"})
            frame = await asyncio.to_thread(self._capture.capture_via_bridge, window)
            if not frame:
                return Ok({"status": "capture_unavailable"})
            image_bytes, mime = frame
            if len(image_bytes) > int(geo.get("max_image_bytes", 8 * 1024 * 1024)):
                self.logger.warning("Captured image exceeds configured max_image_bytes; skipped.")
                return Ok({"status": "image_too_large"})

            digest = hashlib.sha256(image_bytes).hexdigest()
            now = time.time()
            pending_state = bool(self._session.get("pending_game_state"))
            state_confirmation_due = pending_state and now - self._last_analysis_at >= state_confirm_interval
            digest_changed = digest != self._last_image_hash
            if not digest_changed and not state_confirmation_due and not self._pending_scene_change:
                return Ok({"status": "unchanged_frame"})
            if digest_changed:
                change = self._frame_tracker.update(image_bytes, digest)
                if change["changed"]:
                    self._pending_scene_change = True
                    self._pending_scene_change_fallback = change["method"] == "exact_digest_fallback"
            else:
                change = {"changed": False, "score": 0.0, "method": "same_frame_state_confirmation"}
            first_frame = self._last_image_hash is None
            fallback = self._pending_scene_change_fallback or change["method"] == "exact_digest_fallback"
            required_interval = max(analysis_interval, 60 if fallback else analysis_interval)
            scene_analysis_due = self._pending_scene_change and now - self._last_analysis_at >= required_interval
            if not first_frame and not state_confirmation_due and not scene_analysis_due:
                self._last_image_hash = digest
                return Ok({"status": "frame_observed_no_model_call", "change": change, "state": self._session.get("game_state", "unknown"), "pending_scene_analysis": self._pending_scene_change})

            image_part = {"type": "image", "data": image_bytes, "mime": mime}
            game = self._detect_game(window["title"])
            with self._state_lock:
                self._session["game"] = game
                self._session["last_window_title"] = window["title"]
                self._session["last_frame_at"] = now
                self._session["round_frames"] = int(self._session.get("round_frames", 0)) + 1
                prior_evidence = list(self._session.get("evidence", []))
                round_id = str(self._session.get("round_id", "unknown"))
                current_game_state = str(self._session.get("game_state", "unknown"))
            # Fast observation is the default. Deep analysis is reserved for
            # the first useful frame, pending state transitions, and result review.
            force_deep_analysis = bool(first_frame or state_confirmation_due or current_game_state == "round_result")
            prompt = build_frame_prompt(
                game, window["title"], prior_evidence, round_id=round_id,
                current_game_state=current_game_state,
                force_deep_analysis=force_deep_analysis,
            )
            ai_behavior = "respond" if geo.get("respond_after_capture", True) else "read"
            result = self.push_message(
                source="neko_geo_companion", visibility=["chat"], ai_behavior=ai_behavior,
                parts=[{"type": "text", "text": prompt}, image_part], priority=3,
            )
            if not result.get("submitted"):
                self.logger.warning("N.E.K.O. rejected captured frame: {}", result.get("reason"))
                return Ok({"status": "message_rejected", "reason": result.get("reason")})

            self._last_image_hash = digest
            self._last_upload_at = now
            self._last_analysis_at = now
            self._pending_scene_change = False
            self._pending_scene_change_fallback = False
            self._last_window_key = str(window["hwnd"])
            self._save_session()
            return Ok({
                "status": "frame_sent_to_vision", "game": game,
                "window_title": window["title"], "change": change,
                "round_id": round_id, "game_state": self._session.get("game_state", "unknown"),
                "state_confirmation": state_confirmation_due,
                "mime": mime, "bytes": len(image_bytes),
            })
        except CaptureError as exc:
            self.logger.warning("Capture unavailable: {}", str(exc))
            return Ok({"status": "capture_error", "reason": str(exc)})
        except Exception:
            self.logger.exception("Unexpected error in Geo Companion capture monitor")
            return Err(SdkError("Unexpected capture monitor error"))

    @staticmethod
    def _detect_game(title: str) -> str:
        low = title.casefold()
        if "tuxun" in low or "图寻" in title:
            return "tuxun"
        if "geoguessr" in low:
            return "geoguessr"
        return "unknown"

    @plugin_entry(
        id="geo_capture_now",
        name=tr("entry.geo_capture_now.name", default="Analyze current game frame"),
        description=tr(
            "entry.geo_capture_now.description",
            default="Capture the best-matching Tuxun or GeoGuessr window (even when it sits in the background) and force a deep analysis, regardless of automatic change detection.",
        ),
    )
    async def capture_now(self, **_):
        geo = await self._geo_config()
        keywords = geo.get("window_title_keywords") or ["GeoGuessr", "图寻", "Tuxun"]
        if self._capture is None:
            return Err(SdkError(self._capture_error or "Window capture is only available on Windows."))
        try:
            # Manual capture intentionally ignores the foreground constraint: the
            # plugin panel usually owns the foreground right after the user clicks.
            foreground = await asyncio.to_thread(self._capture.foreground_hwnd)
            matches = await asyncio.to_thread(self._capture.find_game_windows, keywords, False)
            self.logger.info("[Geo Debug] Foreground HWND: {}", foreground)
            self.logger.info("[Geo Debug] Matched game windows: {}", self._describe_windows(matches))
            if not matches:
                self.logger.warning(
                    "[Geo Debug] No eligible game window (visible, not minimized, title matches {})",
                    keywords,
                )
                return Err(SdkError(f"No visible, non-minimized window matched game keywords: {keywords}"))
            window, contenders = select_game_window(matches)
            self.logger.info("[Geo Debug] Selected window title: {}", window["title"])
            self.logger.info("[Geo Debug] Selected HWND: {}", window["hwnd"])
            ambiguous = len(contenders) > 1
            if ambiguous:
                self.logger.warning(
                    "[Geo Debug] Ambiguous target: {} windows matched; using the highest-ranked one: {}",
                    len(contenders),
                    [f"{item['title'][:60]}(hwnd={item['hwnd']})" for item in contenders[:5]],
                )
            self.logger.info("[Geo Debug] Capture started")
            try:
                image_bytes, mime = await asyncio.to_thread(self._capture.capture_via_bridge, window)
            except CaptureError as exc:
                self.logger.warning("[Geo Debug] Capture failed at stage 'bridge_screenshot': {}", exc)
                return Err(SdkError(f"Capture failed at stage 'bridge_screenshot': {exc}"))
            self.logger.info("[Geo Debug] Capture completed")
            self.logger.info(
                "[Geo Debug] Bridge source id: {}",
                getattr(self._capture, "last_source_id", "") or "(not reported)",
            )
            self.logger.info("[Geo Debug] Screenshot bytes: {}", len(image_bytes))
            self.logger.info("[Geo Debug] Screenshot MIME: {}", mime)
            if len(image_bytes) > int(geo.get("max_image_bytes", 8 * 1024 * 1024)):
                self.logger.warning("[Geo Debug] Screenshot exceeds max_image_bytes: {}", len(image_bytes))
                return Err(SdkError("Captured image exceeds max_image_bytes."))
            game = self._detect_game(window["title"])
            image_part = {"type": "image", "data": image_bytes, "mime": mime}
            with self._state_lock:
                evidence = list(self._session.get("evidence", []))
                round_id = str(self._session.get("round_id", "unknown"))
                current_game_state = str(self._session.get("game_state", "unknown"))
            result = self.push_message(
                source="neko_geo_companion", visibility=["chat"], ai_behavior="respond",
                parts=[{"type": "text", "text": build_frame_prompt(game, window["title"], evidence, round_id=round_id, current_game_state=current_game_state, force_deep_analysis=True)}, image_part],
                priority=4,
            )
            if not result.get("submitted"):
                self.logger.warning("[Geo Debug] push_message rejected the image: {}", result.get("reason"))
                return Err(SdkError(f"Image message was not accepted: {result.get('reason')}"))
            digest = hashlib.sha256(image_bytes).hexdigest()
            self._last_image_hash = digest
            self._last_analysis_at = time.time()
            self._pending_scene_change = False
            self._pending_scene_change_fallback = False
            self._frame_tracker.update(image_bytes, digest)
            return Ok({
                "status": "submitted",
                "mode": "forced_deep_analysis",
                "window": window["title"],
                "selected": {
                    "title": window["title"],
                    "hwnd": window["hwnd"],
                    "pid": window["pid"],
                    "matched_keyword": window.get("matched_keyword"),
                    "is_foreground": bool(window.get("is_foreground")),
                },
                "foreground_hwnd": foreground,
                "candidate_count": len(contenders),
                "ambiguous": ambiguous,
                "candidates": [
                    {
                        "title": item["title"],
                        "hwnd": item["hwnd"],
                        "matched_keyword": item.get("matched_keyword"),
                        "is_foreground": bool(item.get("is_foreground")),
                    }
                    for item in contenders[:10]
                ],
                "image": {"bytes": len(image_bytes), "mime": mime},
            })
        except Exception:
            self.logger.exception("[Geo Debug] Unexpected failure in manual capture")
            return Err(SdkError("Unexpected failure during manual capture; see plugin logs."))

    @staticmethod
    def _describe_windows(windows: list[dict], limit: int = 10) -> str:
        if not windows:
            return "0 match(es)"
        parts = [
            "{}(hwnd={}, pid={}, keyword={}, foreground={})".format(
                str(item.get("title", ""))[:80],
                item.get("hwnd"),
                item.get("pid"),
                item.get("matched_keyword"),
                bool(item.get("is_foreground")),
            )
            for item in windows[:limit]
        ]
        suffix = f" ... (+{len(windows) - limit} more)" if len(windows) > limit else ""
        return f"{len(windows)} match(es): " + "; ".join(parts) + suffix

    @plugin_entry(
        id="geo_new_round",
        name=tr("entry.geo_new_round.name", default="Start a new Geo round"),
        description=tr(
            "entry.geo_new_round.description",
            default="Manually clear current-round evidence and start a new Tuxun or GeoGuessr round.",
        ),
    )
    async def new_round(self, game: str = "unknown", **_):
        if game not in {"unknown", "tuxun", "geoguessr"}:
            return Err(SdkError("game must be unknown, tuxun, or geoguessr"))
        with self._state_lock:
            manager = RoundManager(self._session)
            manager.start_new_round(game=game)
            self._session["game_state"] = "in_round"
            self._session["pending_game_state"] = ""
            self._session["pending_state_count"] = 0
            self._last_image_hash = None
            self._pending_scene_change = False
            self._pending_scene_change_fallback = False
            self._frame_tracker.reset()
        self._save_session()
        return Ok({"status": "new_round_started", "round": self._session["round_id"], "game": self._session["game"]})

    @plugin_entry(
        id="geo_set_capture",
        name=tr("entry.geo_set_capture.name", default="Enable or disable automatic capture"),
        description=tr(
            "entry.geo_set_capture.description",
            default="Explicitly enable or disable automatic game-window capture. Capture is off by default.",
        ),
    )
    async def set_capture(self, enabled: bool, **_):
        # ctx.update_own_config is the host's profile-less config write path
        # (deep-merged into the effective config and persisted).
        result = await self.ctx.update_own_config(
            {"geo": {"capture_enabled": bool(enabled)}}, timeout=10.0
        )
        if isinstance(result, dict) and result.get("success") is False:
            return Err(SdkError(f"Config update was not persisted: {result.get('message', 'unknown')}"))
        return Ok({
            "capture_enabled": bool(enabled),
            "message": "Automatic capture enabled." if enabled else "Automatic capture paused.",
        })

    @llm_tool(
        name="search_geo_clues",
        description="Search the auditable local geographic clue library. Country-filtered searches include global clues plus records for that country. Results show evidence strength, review status, sources, match reasons, and counterexamples; ranking scores are not probabilities.",
        parameters={
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Describe the visible clue, sign text, road feature, vehicle detail, or landscape."},
                "category": {"type": "string", "description": "Optional category: road, signage, infrastructure, architecture, vegetation, terrain, camera_meta."},
                "country": {"type": "string", "description": "Optional ISO country code or country name, e.g. JP, GB, Japan. Global clues remain included."},
                "min_strength": {"type": "string", "enum": ["weak", "medium", "strong"], "description": "Optional minimum evidence strength. Strong includes only strong records; medium includes medium and strong; weak includes all three."},
                "include_provisional": {"type": "boolean", "description": "Whether to include community-derived or not-yet-verified clues. Defaults to true; provisional results carry an explicit warning."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 10},
            },
            "required": ["query"],
        },
    )
    async def search_geo_clues(
        self, *, query: str, category: str = "", country: str = "",
        min_strength: str = "", include_provisional: bool = True, limit: int = 5
    ):
        results = self._knowledge.search(
            query=query,
            category=category,
            country=country,
            min_strength=min_strength,
            include_provisional=bool(include_provisional),
            limit=max(1, min(10, int(limit))),
        )
        return {
            "query": query,
            "country_filter": country or None,
            "count": len(results),
            "ranking_note": "match_score and rank_score are retrieval ranking hints, not probabilities.",
            "results": results,
        }

    @llm_tool(
        name="update_game_state",
        description="Report the visually identified game UI state. The plugin confirms transitions across multiple observations and manages round lifecycle; UNKNOWN never clears memory.",
        parameters={
            "type": "object",
            "properties": {
                "state": {"type": "string", "enum": ["lobby", "in_round", "round_result", "unknown"]},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "game": {"type": "string", "enum": ["unknown", "tuxun", "geoguessr"]},
                "reason": {"type": "string"},
            },
            "required": ["state", "confidence", "reason"],
        },
    )
    async def update_game_state(self, *, state: str, confidence: float, reason: str, game: str = "unknown"):
        with self._state_lock:
            manager = RoundManager(self._session)
            result = manager.observe(state, confidence, game, reason)
        self._save_session()
        return {**result, "round_id": self._session.get("round_id"), "game_state": self._session.get("game_state", "unknown")}

    @llm_tool(
        name="record_geo_clue",
        description="Add one or several auditable items to the current round evidence ledger. Prefer the clues array to batch up to 12 genuinely distinct observations from one screenshot in a single call. Separate direct observations from inferences; retain frame/source traceability and deduplicate repeated clues. Confidence is subjective, not a calibrated probability.",
        parameters={
            "type": "object",
            "properties": {
                "clue": {"type": "string"},
                "category": {"type": "string"},
                "reason": {"type": "string"},
                "candidate_country": {"type": "string"},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                "stance": {"type": "string", "enum": ["supports", "opposes", "neutral"]},
                "evidence_kind": {"type": "string", "enum": ["observation", "inference", "external_reference", "counterexample"]},
                "frame_id": {"type": "string"},
                "source_ref": {"type": "string"},
                "clues": {
                    "type": "array", "minItems": 1, "maxItems": 12,
                    "description": "Batch mode. Each item requires clue, category, and reason; optional fields override the shared defaults.",
                    "items": {
                        "type": "object",
                        "properties": {
                            "clue": {"type": "string"}, "category": {"type": "string"},
                            "reason": {"type": "string"}, "candidate_country": {"type": "string"},
                            "confidence": {"type": "number", "minimum": 0, "maximum": 1},
                            "stance": {"type": "string", "enum": ["supports", "opposes", "neutral"]},
                            "evidence_kind": {"type": "string", "enum": ["observation", "inference", "external_reference", "counterexample"]},
                            "frame_id": {"type": "string"}, "source_ref": {"type": "string"}
                        },
                        "required": ["clue", "category", "reason"]
                    }
                },
            },
            "required": [],
        },
    )
    async def record_geo_clue(
        self, clue: str = "", category: str = "", reason: str = "",
        candidate_country: str = "", confidence: float = 0.5,
        stance: str = "supports", evidence_kind: str = "observation",
        frame_id: str = "", source_ref: str = "",
        clues: list[dict[str, Any]] | None = None,
    ):
        shared = {
            "candidate_country": candidate_country, "confidence": confidence,
            "stance": stance, "evidence_kind": evidence_kind,
            "frame_id": frame_id, "source_ref": source_ref,
        }
        if clues is not None:
            if clue.strip():
                return {"success": False, "reason": "use_either_legacy_single_fields_or_clues_array"}
            items = [{**shared, **item} for item in clues if isinstance(item, dict)]
            if len(items) != len(clues):
                return {"success": False, "reason": "each_batch_item_must_be_an_object"}
            result = self._evidence_manager.record_many(items)
        else:
            if not (clue.strip() and category.strip() and reason.strip()):
                return {"success": False, "reason": "clue_category_reason_required"}
            result = self._evidence_manager.record(
                clue=clue, category=category, reason=reason, **shared,
            )
        if result.get("success"):
            self._save_session()
        return result

    @llm_tool(
        name="get_round_evidence",
        description="List current-round evidence. Optional filters can narrow by category, stance, candidate, or evidence kind. Includes audit status and provenance.",
        parameters={
            "type": "object",
            "properties": {
                "category": {"type": "string"},
                "stance": {"type": "string", "enum": ["supports", "opposes", "neutral"]},
                "candidate_country": {"type": "string"},
                "evidence_kind": {"type": "string", "enum": ["observation", "inference", "external_reference", "counterexample"]},
                "include_withdrawn": {"type": "boolean"},
            },
            "required": [],
        },
    )
    async def get_round_evidence(
        self, category: str = "", stance: str = "",
        candidate_country: str = "", evidence_kind: str = "",
        include_withdrawn: bool = False,
    ):
        return self._evidence_manager.list(
            category=category, stance=stance,
            candidate_country=candidate_country, evidence_kind=evidence_kind,
            include_withdrawn=include_withdrawn,
        )

    @llm_tool(
        name="link_geo_evidence",
        description="Create an auditable relationship between two active evidence items in the current round. Use derived_from when one clue is inferred from another; same_source/shared_frame for shared provenance; corroborates for independently observed support; contradicts for conflicting clues.",
        parameters={
            "type": "object",
            "properties": {
                "source_evidence_id": {"type": "string"},
                "target_evidence_id": {"type": "string"},
                "relation": {"type": "string", "enum": ["corroborates", "contradicts", "derived_from", "same_source", "shared_frame", "related_to"]},
                "reason": {"type": "string"},
            },
            "required": ["source_evidence_id", "target_evidence_id", "relation", "reason"],
        },
    )
    async def link_geo_evidence(
        self, *, source_evidence_id: str, target_evidence_id: str,
        relation: str, reason: str,
    ):
        result = self._evidence_manager.link(
            source_evidence_id=source_evidence_id,
            target_evidence_id=target_evidence_id,
            relation=relation, reason=reason,
        )
        if result.get("success") and result.get("created"):
            self._save_session()
        return result

    @llm_tool(
        name="get_geo_evidence_network",
        description="Deep-analysis tool: inspect the current round evidence relationship graph when evidence conflicts, a reasoning chain needs auditing, or a detailed review is requested. Do not call for every routine screenshot; inactive evidence and links are hidden unless requested.",
        parameters={
            "type": "object",
            "properties": {
                "evidence_id": {"type": "string"},
                "include_withdrawn": {"type": "boolean"},
            },
            "required": [],
        },
    )
    async def get_geo_evidence_network(self, evidence_id: str = "", include_withdrawn: bool = False):
        return self._evidence_manager.network(
            evidence_id=evidence_id, include_withdrawn=include_withdrawn,
        )

    @llm_tool(
        name="revise_geo_evidence",
        description="Correct or withdraw an evidence item without deleting its audit history. Use when later observations disprove or materially change an earlier clue.",
        parameters={
            "type": "object",
            "properties": {
                "evidence_id": {"type": "string"},
                "action": {"type": "string", "enum": ["correct", "withdraw"]},
                "reason": {"type": "string"},
                "clue": {"type": "string"},
                "stance": {"type": "string", "enum": ["supports", "opposes", "neutral"]},
                "confidence": {"type": "number", "minimum": 0, "maximum": 1},
            },
            "required": ["evidence_id", "action", "reason"],
        },
    )
    async def revise_geo_evidence(
        self, *, evidence_id: str, action: str, reason: str,
        clue: str = "", stance: str = "neutral", confidence: float = 0.5,
    ):
        result = self._evidence_manager.revise(
            evidence_id=evidence_id, action=action, reason=reason,
            clue=clue, stance=stance, confidence=confidence,
        )
        if result.get("success"):
            self._save_session()
        return result

    @llm_tool(
        name="compare_geo_candidates",
        description="Deep-analysis tool: compare candidate countries or regions after enough distinct clues have accumulated, or when the player asks for a location assessment. Avoid calling after every screenshot. Treat this as a transparent heuristic, not a statistically calibrated location probability.",
        parameters={
            "type": "object",
            "properties": {
                "candidates": {
                    "type": "array",
                    "items": {"type": "string"},
                    "minItems": 2,
                    "maxItems": 8,
                }
            },
            "required": ["candidates"],
        },
    )
    async def compare_geo_candidates(self, *, candidates: list[str]):
        return self._evidence_manager.compare(candidates)
