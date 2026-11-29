from __future__ import annotations

import re
import threading
import time
from typing import Any


VALID_STANCES = {"supports", "opposes", "neutral"}
VALID_KINDS = {"observation", "inference", "external_reference", "counterexample"}
VALID_RELATIONS = {
    "corroborates",       # independent evidence points in the same direction
    "contradicts",        # evidence conflicts with the other item
    "derived_from",       # source_evidence_id is derived from target_evidence_id
    "same_source",        # both items rely on the same underlying source
    "shared_frame",       # both items were observed in the same screenshot frame
    "related_to",         # relevant context, with no stronger claim
}
DEPENDENCY_RELATIONS = {"derived_from", "same_source", "shared_frame"}
SYMMETRIC_RELATIONS = VALID_RELATIONS - {"derived_from"}


class EvidenceManager:
    """Round-scoped evidence ledger and relationship graph with audit history."""

    def __init__(self, session: dict[str, Any], lock: threading.RLock | None = None):
        self.session = session
        self.lock = lock or threading.RLock()
        self.session.setdefault("evidence", [])
        self.session.setdefault("evidence_sequence", 0)
        self.session.setdefault("evidence_relations", [])
        self.session.setdefault("evidence_relation_sequence", 0)

    @staticmethod
    def _normal(value: str) -> str:
        return re.sub(r"\s+", " ", str(value or "").strip().casefold())

    def _next_id(self) -> str:
        self.session["evidence_sequence"] = int(self.session.get("evidence_sequence", 0)) + 1
        round_key = str(self.session.get("round_id", "round")).replace("/", "-")
        return f"{round_key}-ev-{self.session['evidence_sequence']:04d}"

    def _next_relation_id(self) -> str:
        self.session["evidence_relation_sequence"] = int(self.session.get("evidence_relation_sequence", 0)) + 1
        round_key = str(self.session.get("round_id", "round")).replace("/", "-")
        return f"{round_key}-rel-{self.session['evidence_relation_sequence']:04d}"

    def _find_active_unlocked(self, evidence_id: str) -> dict[str, Any] | None:
        for item in self.session.setdefault("evidence", []):
            if item.get("evidence_id") == evidence_id and item.get("round_id") == self.session.get("round_id"):
                if item.get("status", "active") == "active":
                    return item
        return None

    def _relation_exists_unlocked(self, source_id: str, target_id: str, relation: str) -> bool:
        for edge in self.session.setdefault("evidence_relations", []):
            if edge.get("relation") != relation:
                continue
            pair = (edge.get("source_evidence_id"), edge.get("target_evidence_id"))
            if pair == (source_id, target_id):
                return True
            if relation in SYMMETRIC_RELATIONS and pair == (target_id, source_id):
                return True
        return False

    def _add_relation_unlocked(
        self, source_id: str, target_id: str, relation: str,
        reason: str, *, origin: str = "manual",
    ) -> dict[str, Any]:
        if self._relation_exists_unlocked(source_id, target_id, relation):
            return {"created": False, "duplicate": True}
        edge = {
            "relation_id": self._next_relation_id(),
            "round_id": str(self.session.get("round_id", "unknown")),
            "source_evidence_id": source_id,
            "target_evidence_id": target_id,
            "relation": relation,
            "reason": str(reason)[:1000],
            "origin": origin,
            "recorded_at": time.time(),
            "status": "active",
        }
        self.session.setdefault("evidence_relations", []).append(edge)
        return {"created": True, "duplicate": False, "relation_record": edge}

    def record(
        self, *, clue: str, category: str, reason: str,
        candidate_country: str = "", confidence: float = 0.5,
        stance: str = "supports", evidence_kind: str = "observation",
        frame_id: str = "", source_ref: str = "",
    ) -> dict[str, Any]:
        clue, category, reason = str(clue).strip(), str(category).strip(), str(reason).strip()
        if not clue or not category or not reason:
            return {"success": False, "reason": "clue_category_and_reason_required"}
        if evidence_kind not in VALID_KINDS:
            evidence_kind = "observation"
        if stance not in VALID_STANCES:
            stance = "neutral"
        confidence = max(0.0, min(1.0, float(confidence)))
        with self.lock:
            if self.session.get("game_state", "unknown") != "in_round":
                return {"success": False, "reason": "no_confirmed_active_round", "game_state": self.session.get("game_state", "unknown")}
            round_id = str(self.session.get("round_id", "unknown"))
            evidence = self.session.setdefault("evidence", [])
            dedupe_key = (self._normal(clue), self._normal(category), self._normal(candidate_country), stance, evidence_kind)
            for item in reversed(evidence):
                if item.get("status", "active") != "active":
                    continue
                old_key = (self._normal(item.get("clue")), self._normal(item.get("category")), self._normal(item.get("candidate_country")), item.get("stance", "neutral"), item.get("evidence_kind", "observation"))
                if old_key == dedupe_key:
                    item.setdefault("seen_again_at", []).append(time.time())
                    auto_links = []
                    if frame_id and frame_id not in item.setdefault("frame_ids", []):
                        item["frame_ids"].append(frame_id)
                    if frame_id:
                        for other in evidence:
                            if other is item or other.get("status", "active") != "active":
                                continue
                            other_id = other.get("evidence_id")
                            if other_id and frame_id in set(other.get("frame_ids", [])):
                                link = self._add_relation_unlocked(
                                    item.get("evidence_id", ""), other_id, "shared_frame",
                                    f"Both evidence items were observed in screenshot frame {frame_id}.", origin="automatic",
                                )
                                if link.get("created"):
                                    auto_links.append(link["relation_record"]["relation_id"])
                    return {
                        "success": True, "duplicate": True, "round_id": round_id,
                        "record": item, "auto_relation_ids": auto_links,
                    }

            record = {
                "evidence_id": self._next_id(),
                "round_id": round_id,
                "clue": clue[:500],
                "category": category[:80],
                "reason": reason[:1000],
                "candidate_country": str(candidate_country)[:80],
                "confidence": confidence,
                "stance": stance,
                "evidence_kind": evidence_kind,
                "status": "active",
                "frame_ids": [str(frame_id)[:160]] if frame_id else [],
                "source_ref": str(source_ref)[:1000],
                "recorded_at": time.time(),
                "revision_history": [],
            }
            evidence.append(record)

            # Conservative provenance links: same source references and shared
            # screenshot frames are recorded as dependencies, not new clues.
            auto_links = []
            for old in evidence[:-1]:
                if old.get("status", "active") != "active":
                    continue
                old_id = old.get("evidence_id")
                if not old_id:
                    continue
                if source_ref and self._normal(source_ref) == self._normal(old.get("source_ref", "")):
                    link = self._add_relation_unlocked(
                        record["evidence_id"], old_id, "same_source",
                        "Both evidence items cite the same source_ref.", origin="automatic",
                    )
                    if link.get("created"):
                        auto_links.append(link["relation_record"]["relation_id"])
                old_frames = set(old.get("frame_ids", []))
                if frame_id and frame_id in old_frames:
                    link = self._add_relation_unlocked(
                        record["evidence_id"], old_id, "shared_frame",
                        f"Both evidence items were observed in screenshot frame {frame_id}.", origin="automatic",
                    )
                    if link.get("created"):
                        auto_links.append(link["relation_record"]["relation_id"])
            return {
                "success": True, "duplicate": False, "round_id": round_id,
                "record": record, "auto_relation_ids": auto_links,
            }


    def record_many(self, items: list[dict[str, Any]]) -> dict[str, Any]:
        """Record several observations in one model-tool interaction.

        Validation happens before writes so malformed batches do not leave a
        partially updated evidence ledger. Each item still uses the normal
        deduplication, provenance linking, and round checks.
        """
        if not isinstance(items, list) or not items or len(items) > 12:
            return {"success": False, "reason": "batch_must_contain_1_to_12_items"}
        required = ("clue", "category", "reason")
        normalized: list[dict[str, Any]] = []
        for index, item in enumerate(items):
            if not isinstance(item, dict) or any(not str(item.get(key, "")).strip() for key in required):
                return {"success": False, "reason": "each_item_requires_clue_category_reason", "item_index": index}
            normalized.append(dict(item))
        results = [self.record(**item) for item in normalized]
        failed = [i for i, result in enumerate(results) if not result.get("success")]
        if failed:
            # Round state can change between calls only through another thread;
            # report the failure explicitly rather than claiming atomic success.
            return {"success": False, "reason": "one_or_more_items_failed", "failed_indices": failed, "results": results}
        return {
            "success": True,
            "round_id": self.session.get("round_id"),
            "submitted_count": len(normalized),
            "created_count": sum(1 for result in results if not result.get("duplicate")),
            "duplicate_count": sum(1 for result in results if result.get("duplicate")),
            "auto_relation_count": sum(len(result.get("auto_relation_ids", [])) for result in results),
            "results": results,
        }

    def link(
        self, *, source_evidence_id: str, target_evidence_id: str,
        relation: str, reason: str,
    ) -> dict[str, Any]:
        if relation not in VALID_RELATIONS or not str(reason).strip():
            return {"success": False, "reason": "valid_relation_and_reason_required", "valid_relations": sorted(VALID_RELATIONS)}
        if source_evidence_id == target_evidence_id:
            return {"success": False, "reason": "self_relationship_not_allowed"}
        with self.lock:
            source = self._find_active_unlocked(source_evidence_id)
            target = self._find_active_unlocked(target_evidence_id)
            if source is None or target is None:
                return {"success": False, "reason": "both_evidence_items_must_be_active_in_current_round"}
            result = self._add_relation_unlocked(
                source_evidence_id, target_evidence_id, relation, reason,
            )
            return {"success": True, **result, "semantics": self._relation_semantics(relation)}

    @staticmethod
    def _relation_semantics(relation: str) -> str:
        return {
            "corroborates": "The two items independently point in a compatible direction; this link alone does not verify independence.",
            "contradicts": "The two items conflict and should be reviewed together.",
            "derived_from": "source_evidence_id is derived from target_evidence_id and must not be counted as independent support.",
            "same_source": "Both items rely on the same underlying source and are grouped when estimating independent support.",
            "shared_frame": "Both items come from the same screenshot frame and are grouped when estimating independent support.",
            "related_to": "The items are contextually related; no support, contradiction, or dependency is implied.",
        }.get(relation, "")

    def network(self, *, evidence_id: str = "", include_withdrawn: bool = False) -> dict[str, Any]:
        with self.lock:
            all_items = list(self.session.get("evidence", []))
            current_round = self.session.get("round_id")
            rows = [
                x for x in all_items
                if x.get("round_id", current_round) == current_round
                and (include_withdrawn or x.get("status", "active") == "active")
            ]
            valid_ids = {x.get("evidence_id") for x in rows if x.get("evidence_id")}
            edges = [
                x for x in self.session.get("evidence_relations", [])
                if (include_withdrawn or x.get("status", "active") == "active")
                and x.get("round_id") == self.session.get("round_id")
                and x.get("source_evidence_id") in valid_ids
                and x.get("target_evidence_id") in valid_ids
            ]
            if evidence_id:
                if evidence_id not in valid_ids:
                    return {"success": False, "reason": "evidence_id_not_found_or_inactive", "round_id": self.session.get("round_id")}
                edges = [x for x in edges if evidence_id in {x.get("source_evidence_id"), x.get("target_evidence_id")}]
                neighbor_ids = {evidence_id}
                for edge in edges:
                    neighbor_ids.add(edge["source_evidence_id"])
                    neighbor_ids.add(edge["target_evidence_id"])
                rows = [x for x in rows if x.get("evidence_id") in neighbor_ids]
            degree: dict[str, int] = {key: 0 for key in valid_ids}
            for edge in edges:
                degree[edge["source_evidence_id"]] = degree.get(edge["source_evidence_id"], 0) + 1
                degree[edge["target_evidence_id"]] = degree.get(edge["target_evidence_id"], 0) + 1
            return {
                "success": True,
                "round_id": self.session.get("round_id"),
                "node_count": len(rows),
                "relation_count": len(edges),
                "unlinked_node_count": sum(1 for row in rows if degree.get(row.get("evidence_id"), 0) == 0),
                "relation_type_counts": {
                    rel: sum(1 for edge in edges if edge.get("relation") == rel)
                    for rel in sorted(VALID_RELATIONS)
                },
                "nodes": rows,
                "relations": edges,
                "relation_semantics": {rel: self._relation_semantics(rel) for rel in sorted(VALID_RELATIONS)},
                "note": "Relationships describe provenance or reasoning links; they are not automatic proof of truth.",
            }

    def list(
        self, *, category: str = "", stance: str = "",
        candidate_country: str = "", evidence_kind: str = "",
        include_withdrawn: bool = False,
    ) -> dict[str, Any]:
        with self.lock:
            rows = list(self.session.get("evidence", []))
            if not include_withdrawn:
                rows = [x for x in rows if x.get("status", "active") != "withdrawn"]
            if category:
                rows = [x for x in rows if self._normal(category) in self._normal(x.get("category"))]
            if stance:
                rows = [x for x in rows if x.get("stance") == stance]
            if candidate_country:
                rows = [x for x in rows if self._normal(candidate_country) == self._normal(x.get("candidate_country"))]
            if evidence_kind:
                rows = [x for x in rows if x.get("evidence_kind", "observation") == evidence_kind]
            return {
                "round_id": self.session.get("round_id"),
                "game": self.session.get("game", "unknown"),
                "game_state": self.session.get("game_state", "unknown"),
                "game_round_number": self.session.get("game_round_number", 0),
                "evidence_count": len(rows),
                "active_evidence_count": sum(1 for x in rows if x.get("status", "active") == "active"),
                "filters": {"category": category or None, "stance": stance or None, "candidate_country": candidate_country or None, "evidence_kind": evidence_kind or None},
                "evidence": rows,
            }

    def compare(self, candidates: list[str]) -> dict[str, Any]:
        with self.lock:
            current_round = self.session.get("round_id")
            evidence = [
                x for x in self.session.get("evidence", [])
                if x.get("round_id", current_round) == current_round
                and x.get("status", "active") == "active"
            ]
            edges = [
                x for x in self.session.get("evidence_relations", [])
                if x.get("round_id") == self.session.get("round_id")
                and x.get("status", "active") == "active"
            ]
            # Collapse only explicit provenance/dependency edges. A corroborates
            # edge remains separately countable; a related_to edge is neutral.
            parent = {x.get("evidence_id"): x.get("evidence_id") for x in evidence if x.get("evidence_id")}
            def find(item_id: str) -> str:
                while parent[item_id] != item_id:
                    parent[item_id] = parent[parent[item_id]]
                    item_id = parent[item_id]
                return item_id
            def union(left: str, right: str) -> None:
                if left in parent and right in parent:
                    a, b = find(left), find(right)
                    if a != b:
                        parent[b] = a
            for edge in edges:
                if edge.get("round_id") != self.session.get("round_id") or edge.get("relation") not in DEPENDENCY_RELATIONS:
                    continue
                union(edge.get("source_evidence_id", ""), edge.get("target_evidence_id", ""))

            contradiction_edges = [x for x in edges if x.get("relation") == "contradicts"]
            corroboration_edges = [x for x in edges if x.get("relation") == "corroborates"]
            rows = []
            for candidate in candidates[:8]:
                key = self._normal(candidate)
                relevant = [x for x in evidence if self._normal(x.get("candidate_country", "")) == key]
                supporting = [x for x in relevant if x.get("stance", "supports") == "supports"]
                opposing = [x for x in relevant if x.get("stance") == "opposes"]
                neutral = [x for x in relevant if x.get("stance") == "neutral"]

                def independent_weight(items: list[dict[str, Any]]) -> tuple[float, int]:
                    groups: dict[str, list[dict[str, Any]]] = {}
                    for item in items:
                        item_id = item.get("evidence_id")
                        group_id = find(item_id) if item_id in parent else str(item_id)
                        groups.setdefault(group_id, []).append(item)
                    return round(sum(max(float(x.get("confidence", 0.5)) for x in group) for group in groups.values()), 3), len(groups)

                support_raw = round(sum(float(x.get("confidence", 0.5)) for x in supporting), 3)
                oppose_raw = round(sum(float(x.get("confidence", 0.5)) for x in opposing), 3)
                support_adjusted, support_groups = independent_weight(supporting)
                oppose_adjusted, oppose_groups = independent_weight(opposing)
                relevant_ids = {x.get("evidence_id") for x in relevant}
                contradiction_for_candidate = [
                    edge for edge in contradiction_edges
                    if edge.get("source_evidence_id") in relevant_ids or edge.get("target_evidence_id") in relevant_ids
                ]
                corroboration_for_candidate = [
                    edge for edge in corroboration_edges
                    if edge.get("source_evidence_id") in relevant_ids or edge.get("target_evidence_id") in relevant_ids
                ]
                rows.append({
                    "candidate": candidate,
                    "supporting_clues": len(supporting),
                    "opposing_clues": len(opposing),
                    "neutral_clues": len(neutral),
                    "support_weight_sum": support_raw,
                    "oppose_weight_sum": oppose_raw,
                    "independent_support_groups": support_groups,
                    "independent_oppose_groups": oppose_groups,
                    "dependency_adjusted_support_weight": support_adjusted,
                    "dependency_adjusted_oppose_weight": oppose_adjusted,
                    "dependency_discount": {
                        "support": round(support_raw - support_adjusted, 3),
                        "oppose": round(oppose_raw - oppose_adjusted, 3),
                    },
                    "contradiction_relation_count": len(contradiction_for_candidate),
                    "corroboration_relation_count": len(corroboration_for_candidate),
                    "supporting_evidence": supporting,
                    "opposing_evidence": opposing,
                    "neutral_evidence": neutral,
                    "note": "Raw and dependency-adjusted sums are bookkeeping aids, not calibrated probabilities. Only explicit derived_from/same_source/shared_frame links reduce independent support; corroborates links do not prove independence.",
                })
            return {"round_id": self.session.get("round_id"), "comparison": rows}

    def revise(
        self, *, evidence_id: str, action: str, reason: str,
        clue: str = "", stance: str = "neutral", confidence: float = 0.5,
    ) -> dict[str, Any]:
        if action not in {"correct", "withdraw"} or not str(reason).strip():
            return {"success": False, "reason": "valid_action_and_reason_required"}
        with self.lock:
            for item in self.session.setdefault("evidence", []):
                if item.get("evidence_id") != evidence_id:
                    continue
                if item.get("round_id") != self.session.get("round_id"):
                    return {"success": False, "reason": "evidence_not_in_current_round"}
                if item.get("status", "active") == "withdrawn":
                    return {"success": False, "reason": "evidence_already_withdrawn"}
                before = {k: item.get(k) for k in ("clue", "stance", "confidence", "status")}
                revision = {"action": action, "reason": str(reason)[:1000], "at": time.time(), "before": before}
                if action == "withdraw":
                    item["status"] = "withdrawn"
                else:
                    if clue.strip():
                        item["clue"] = clue.strip()[:500]
                    if stance in VALID_STANCES:
                        item["stance"] = stance
                    item["confidence"] = max(0.0, min(1.0, float(confidence)))
                    item["status"] = "active"
                revision["after"] = {k: item.get(k) for k in ("clue", "stance", "confidence", "status")}
                item.setdefault("revision_history", []).append(revision)
                item["updated_at"] = time.time()
                return {"success": True, "record": item}
            return {"success": False, "reason": "evidence_id_not_found"}
