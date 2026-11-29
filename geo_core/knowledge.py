from __future__ import annotations

import json
import math
import re
import unicodedata
from pathlib import Path
from typing import Any

EN_TOKEN_RE = re.compile(r"[a-z0-9]+")
CJK_RE = re.compile(r"[\u3400-\u9fff]+")

# Field weights are intentionally transparent and deterministic. This is a small
# local corpus, so a dependency-free weighted lexical ranker is preferable to
# adding an embedding service or an opaque probability model.
FIELD_WEIGHTS = {
    "id": 4.2,
    "feature": 4.0,
    "aliases": 3.5,
    "tags": 3.4,
    "visual_indicators": 3.0,
    "country_names": 2.4,
    "description": 1.5,
    "conditions": 1.1,
    "notes": 0.8,
    "counterexamples": 0.35,
    "limitations": 0.35,
}

STATUS_ADJUSTMENTS = {
    "verified": 0.55,
    "reviewed": 0.3,
    "methodology": 0.1,
    "provisional": -0.1,
    "needs_review": -0.55,
}
STRENGTH_LEVELS = {"weak": 1, "medium": 2, "strong": 3}


def _fold(value: str) -> str:
    value = unicodedata.normalize("NFKC", value or "").casefold().strip()
    return re.sub(r"[\s._'’\-]+", "", value)


def tokenize(text: str) -> set[str]:
    """English words plus Chinese bigrams, so partial Chinese queries match."""
    value = unicodedata.normalize("NFKC", text or "").casefold()
    tokens = set(EN_TOKEN_RE.findall(value))
    for run in CJK_RE.findall(value):
        if len(run) == 1:
            tokens.add(run)
        else:
            tokens.update(run[i:i + 2] for i in range(len(run) - 1))
    return tokens


class KnowledgeBase:
    """Auditable local JSON clue index with weighted multilingual retrieval.

    Search scores are ranking hints, not probabilities. Country-filtered searches
    retain global clues and add matching country-specific records.
    """

    SEARCH_FIELDS = tuple(FIELD_WEIGHTS)
    REQUIRED_FIELDS = ("id", "category", "feature", "description", "source")
    PROVISIONAL_STATUSES = {"provisional", "needs_review"}

    def __init__(self, root: Path, fallback_root: Path | None = None):
        self.root = Path(root)
        self.roots = [self.root]
        if fallback_root is not None and Path(fallback_root) != self.root:
            self.roots.append(Path(fallback_root))
        self.records: list[dict[str, Any]] = []
        self.load_errors: list[str] = []
        self.load_warnings: list[str] = []
        self.files_seen = 0
        self.files_loaded = 0
        self._document_frequency: dict[str, int] = {}

    @property
    def count(self) -> int:
        return len(self.records)

    @property
    def load_report(self) -> dict[str, Any]:
        return {
            "loaded_records": self.count,
            "files_seen": self.files_seen,
            "files_loaded": self.files_loaded,
            "errors": list(self.load_errors),
            "warnings": list(self.load_warnings),
        }

    @staticmethod
    def _as_text(value: Any) -> str:
        if isinstance(value, (list, tuple, set)):
            return " ".join(KnowledgeBase._as_text(item) for item in value)
        if isinstance(value, dict):
            return " ".join(
                f"{KnowledgeBase._as_text(key)} {KnowledgeBase._as_text(item)}"
                for key, item in value.items()
            )
        return str(value or "")

    @staticmethod
    def _source_is_complete(source: Any) -> bool:
        if not isinstance(source, dict):
            return False
        required = ("name", "license")
        if any(not str(source.get(key, "")).strip() for key in required):
            return False
        # Project-authored methodology can legitimately have no external URL.
        if source.get("source_type") == "project_authored":
            return True
        return bool(str(source.get("url", "")).strip())

    def _validate_record(self, record: dict[str, Any], source_file: str) -> bool:
        missing = [
            field for field in self.REQUIRED_FIELDS
            if record.get(field) in (None, "", [], {})
        ]
        if missing:
            self.load_errors.append(
                f"{source_file}: skipped record missing {', '.join(missing)}"
            )
            return False
        if not self._source_is_complete(record.get("source")):
            self.load_errors.append(
                f"{source_file}#{record.get('id')}: skipped record with incomplete source metadata"
            )
            return False

        status = str(record.get("review_status", "needs_review")).casefold()
        strength = str(record.get("strength", record.get("reliability", "weak"))).casefold()
        if strength in {"strong", "medium", "weak"} and not record.get("counterexamples"):
            self.load_warnings.append(
                f"{source_file}#{record.get('id')}: no counterexamples recorded"
            )
        if status in self.PROVISIONAL_STATUSES:
            self.load_warnings.append(
                f"{source_file}#{record.get('id')}: provisional knowledge; show with a caution"
            )
        if record.get("scope") == "country" and not record.get("country_code"):
            self.load_errors.append(
                f"{source_file}#{record.get('id')}: country-scoped record has no country_code"
            )
            return False
        return True

    def _rebuild_document_frequency(self) -> None:
        frequency: dict[str, int] = {}
        for record in self.records:
            tokens: set[str] = set()
            for field in self.SEARCH_FIELDS:
                tokens.update(tokenize(self._as_text(record.get(field, ""))))
            for token in tokens:
                frequency[token] = frequency.get(token, 0) + 1
        self._document_frequency = frequency

    def load(self) -> None:
        self.records.clear()
        self.load_errors.clear()
        self.load_warnings.clear()
        self.files_seen = 0
        self.files_loaded = 0
        seen: set[str] = set()

        for data_root in self.roots:
            if not data_root.exists():
                continue
            for path in sorted(data_root.rglob("*.json")):
                if path.name in {"index.json", "schema.json"}:
                    continue
                self.files_seen += 1
                try:
                    raw = json.loads(path.read_text(encoding="utf-8"))
                except (OSError, json.JSONDecodeError) as exc:
                    self.load_errors.append(f"{path}: unable to read JSON ({exc})")
                    continue

                if isinstance(raw, list):
                    candidates = raw
                elif isinstance(raw, dict):
                    candidates = raw.get("features", raw.get("records", []))
                    if isinstance(candidates, dict):
                        flattened = []
                        for category, items in candidates.items():
                            if isinstance(items, list):
                                for item in items:
                                    if isinstance(item, dict):
                                        item = dict(item)
                                        item.setdefault("category", category)
                                        flattened.append(item)
                        candidates = flattened
                else:
                    self.load_errors.append(f"{path}: expected a JSON list or object")
                    continue

                if not isinstance(candidates, list):
                    self.load_errors.append(f"{path}: expected 'features' or 'records' to be a list")
                    continue

                added_from_file = 0
                for item in candidates:
                    if not isinstance(item, dict):
                        self.load_warnings.append(f"{path}: skipped non-object record")
                        continue
                    record = dict(item)
                    record.setdefault("source_file", str(path.relative_to(data_root)))
                    record.setdefault("scope", "country" if record.get("country_code") else "global")
                    record.setdefault("review_status", "needs_review")
                    record.setdefault("strength", record.get("reliability", "weak"))
                    record.setdefault("tags", [])
                    record.setdefault("aliases", [])
                    record.setdefault("visual_indicators", [])
                    record.setdefault("counterexamples", [])

                    identity = str(record.get("id") or "").strip()
                    if identity and identity in seen:
                        self.load_warnings.append(f"{path}: duplicate id '{identity}' ignored")
                        continue
                    if not self._validate_record(record, str(path)):
                        continue
                    if identity:
                        seen.add(identity)
                    self.records.append(record)
                    added_from_file += 1
                if added_from_file:
                    self.files_loaded += 1

        self._rebuild_document_frequency()

    def _record_country_match(self, record: dict[str, Any], country_key: str) -> bool:
        scope = str(record.get("scope", "global")).casefold()
        if scope == "global" or not record.get("country_code"):
            return True
        values = [record.get("country_code", ""), record.get("country", "")]
        values.extend(record.get("country_names", []) if isinstance(record.get("country_names"), list) else [])
        aliases = record.get("country_aliases", [])
        if isinstance(aliases, list):
            values.extend(aliases)
        return any(_fold(str(value)) == country_key for value in values if value)

    def _idf(self, token: str) -> float:
        df = self._document_frequency.get(token, 0)
        return math.log(1.0 + (self.count + 0.5) / (df + 0.5))

    @staticmethod
    def _quality_adjustment(record: dict[str, Any]) -> float:
        status = str(record.get("review_status", "needs_review")).casefold()
        strength = str(record.get("strength", "weak")).casefold()
        source = record.get("source") if isinstance(record.get("source"), dict) else {}
        source_type = str(source.get("source_type", "")).casefold()
        adjustment = STATUS_ADJUSTMENTS.get(status, -0.25)
        if source_type in {"official", "government", "primary_source"}:
            adjustment += 0.25
        elif source_type in {"authoritative", "standards_body"}:
            adjustment += 0.18
        elif source_type == "project_authored":
            adjustment += 0.05
        adjustment += {"strong": 0.18, "medium": 0.08}.get(strength, 0.0)
        return adjustment

    def search(
        self,
        query: str,
        category: str = "",
        country: str = "",
        limit: int = 5,
        min_strength: str = "",
        include_provisional: bool = True,
    ) -> list[dict[str, Any]]:
        query_tokens = tokenize(query)
        category_key = _fold(category)
        country_key = _fold(country)
        min_strength_key = str(min_strength or "").casefold().strip()
        if min_strength_key and min_strength_key not in STRENGTH_LEVELS:
            min_strength_key = ""

        if not query_tokens and not category_key and not country_key:
            return []

        query_weight = sum(self._idf(token) for token in query_tokens) or 1.0
        query_phrase = _fold(query)
        scored: list[tuple[float, float, dict[str, Any]]] = []

        for record in self.records:
            rec_category = _fold(str(record.get("category", "")))
            if category_key and category_key not in rec_category:
                continue
            if country_key and not self._record_country_match(record, country_key):
                continue

            status = str(record.get("review_status", "needs_review")).casefold()
            if not include_provisional and status in self.PROVISIONAL_STATUSES:
                continue

            strength = str(record.get("strength", "weak")).casefold()
            if min_strength_key and STRENGTH_LEVELS.get(strength, 0) < STRENGTH_LEVELS[min_strength_key]:
                continue

            field_score = 0.0
            match_reasons: list[str] = []
            for field, weight in FIELD_WEIGHTS.items():
                field_text = self._as_text(record.get(field, ""))
                field_tokens = tokenize(field_text)
                overlap = query_tokens & field_tokens
                if overlap:
                    field_score += weight * sum(self._idf(token) for token in overlap) / query_weight
                    if field in {"feature", "id"}:
                        reason = "特征名称匹配"
                    elif field in {"aliases", "tags"}:
                        reason = "标签或别名匹配"
                    elif field == "visual_indicators":
                        reason = "画面指标匹配"
                    elif field == "country_names":
                        reason = "国家名称匹配"
                    elif field == "counterexamples":
                        reason = "反例文本匹配"
                    else:
                        reason = "说明文本匹配"
                    if reason not in match_reasons:
                        match_reasons.append(reason)
                if query_phrase and field in {"feature", "aliases", "tags", "visual_indicators"}:
                    folded_field = _fold(field_text)
                    if folded_field and query_phrase in folded_field:
                        field_score += 1.15 if field == "feature" else 0.7
                        phrase_reason = "完整短语匹配"
                        if phrase_reason not in match_reasons:
                            match_reasons.append(phrase_reason)

            if not query_tokens:
                field_score = 0.01
            if field_score <= 0 and not (not query_tokens and (category_key or country_key)):
                continue

            quality_adjustment = self._quality_adjustment(record)
            rank_score = field_score + quality_adjustment
            item = dict(record)
            item["match_score"] = round(field_score, 3)
            item["rank_score"] = round(rank_score, 3)
            item["match_reasons"] = match_reasons or ["按筛选条件匹配"]
            item["quality_adjustment"] = round(quality_adjustment, 3)
            item["cautions"] = list(record.get("counterexamples", [])) if isinstance(record.get("counterexamples"), list) else [str(record.get("counterexamples"))]
            if status in self.PROVISIONAL_STATUSES:
                item["review_warning"] = "该条目尚未完成独立来源核验；只能作为候选线索，不能单独排除地点。"
            else:
                item["review_warning"] = "检索分数仅用于排序，不是地理定位概率。"
            scored.append((rank_score, field_score, item))

        scored.sort(key=lambda pair: (-pair[0], -pair[1], str(pair[2].get("id", ""))))
        return [item for _, _, item in scored[: max(1, min(20, int(limit)))]]
