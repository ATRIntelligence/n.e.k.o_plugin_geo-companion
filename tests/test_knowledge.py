import json
import tempfile
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from geo_core.knowledge import KnowledgeBase


def source(name="Test source", url="https://example.org/source", source_type="official"):
    return {
        "name": name,
        "url": url,
        "license": "Test fixture; no external content copied",
        "source_type": source_type,
    }


class KnowledgeBaseTests(unittest.TestCase):
    def test_bundled_geo_sleuth_comparison_corpus(self):
        bundled = Path(__file__).parents[1] / "knowledge"
        kb = KnowledgeBase(bundled)
        kb.load()
        self.assertEqual(kb.load_report["errors"], [])
        results = kb.search("驾驶座 靠左通行", limit=10)
        self.assertTrue(any(item["id"] == "gs_driving_side" for item in results))
        uzbek = kb.search("乌兹别克语字母", limit=10)
        self.assertTrue(any(item["id"] == "gs_uzbek_letters" for item in uzbek))
        clue = next(item for item in results if item["id"] == "gs_driving_side")
        self.assertEqual(clue["review_status"], "community_reference")
        self.assertIn("counterexamples", clue)
        self.assertIn("geo-sleuth", clue["source"]["url"])
        self.assertFalse(any(item.get("review_status") == "verified" for item in kb.records))

    def write_records(self, root: Path, records):
        (root / "record.json").write_text(
            json.dumps(records, ensure_ascii=False), encoding="utf-8"
        )

    def test_chinese_partial_query_matches_longer_phrase(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write_records(root, [{
                "id": "road-1", "scope": "global", "category": "road",
                "feature": "道路标线与路面", "description": "观察车道线和路缘",
                "visual_indicators": ["车道线", "路缘"], "tags": ["道路"],
                "strength": "weak", "review_status": "reviewed",
                "counterexamples": ["不同道路可能采用相同标线"],
                "source": source(),
            }])
            kb = KnowledgeBase(root)
            kb.load()
            self.assertEqual(kb.search("道路")[0]["id"], "road-1")
            self.assertEqual(kb.search("车道")[0]["id"], "road-1")

    def test_country_search_includes_global_and_matching_country_only(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write_records(root, [
                {
                    "id": "global-sign", "scope": "global", "category": "signage",
                    "feature": "官方双语道路标志", "description": "双语官方标志",
                    "tags": ["bilingual sign"], "strength": "medium",
                    "review_status": "reviewed", "counterexamples": ["旅游区标志"],
                    "source": source(),
                },
                {
                    "id": "jp-sign", "scope": "country", "country_code": "JP",
                    "country_names": ["Japan", "日本"], "category": "signage",
                    "feature": "日本止まれ停止标志", "description": "日本道路停止标志",
                    "tags": ["止まれ"], "strength": "strong", "review_status": "verified",
                    "counterexamples": ["主题公园复制标志"], "source": source(),
                },
                {
                    "id": "gb-sign", "scope": "country", "country_code": "GB",
                    "country_names": ["United Kingdom", "英国"], "category": "signage",
                    "feature": "英国路牌", "description": "英国道路标志",
                    "tags": ["UK sign"], "strength": "medium", "review_status": "verified",
                    "counterexamples": ["海外领地需单独判断"], "source": source(),
                },
            ])
            kb = KnowledgeBase(root)
            kb.load()
            result = kb.search("标志", country="Japan", limit=10)
            ids = {item["id"] for item in result}
            self.assertIn("global-sign", ids)
            self.assertIn("jp-sign", ids)
            self.assertNotIn("gb-sign", ids)

    def test_verified_record_ranks_above_provisional_for_same_clue(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write_records(root, [
                {
                    "id": "community", "scope": "global", "category": "road",
                    "feature": "靠左通行", "description": "靠左通行观察",
                    "tags": ["左侧通行"], "strength": "medium",
                    "review_status": "provisional", "counterexamples": ["镜像画面"],
                    "source": source("Community", "https://example.org/community", "community_reference"),
                },
                {
                    "id": "verified", "scope": "global", "category": "road",
                    "feature": "靠左通行", "description": "靠左通行规则",
                    "tags": ["左侧通行"], "strength": "medium",
                    "review_status": "verified", "counterexamples": ["施工临时交通"],
                    "source": source(),
                },
            ])
            kb = KnowledgeBase(root)
            kb.load()
            result = kb.search("靠左通行", limit=10)
            self.assertEqual(result[0]["id"], "verified")
            self.assertIn("review_warning", result[1])

    def test_provisional_filter_and_minimum_strength(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write_records(root, [
                {
                    "id": "weak", "scope": "global", "category": "road",
                    "feature": "车牌外形", "description": "观察车牌形状",
                    "tags": ["车牌"], "strength": "weak", "review_status": "provisional",
                    "counterexamples": ["摩托车牌照不同"], "source": source("Community", "https://example.org/a", "community_reference"),
                },
                {
                    "id": "strong", "scope": "global", "category": "road",
                    "feature": "车牌形状", "description": "观察车辆牌照外形",
                    "tags": ["车牌"], "strength": "strong", "review_status": "verified",
                    "counterexamples": ["进口车辆可能有其他格式"], "source": source(),
                },
            ])
            kb = KnowledgeBase(root)
            kb.load()
            result = kb.search("车牌", include_provisional=False, min_strength="medium")
            self.assertEqual([item["id"] for item in result], ["strong"])

    def test_bad_source_is_skipped_and_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write_records(root, [{
                "id": "unsourced", "scope": "global", "category": "road",
                "feature": "没有来源的线索", "description": "不应作为可信记录",
                "strength": "medium", "review_status": "verified",
                "counterexamples": ["未知"], "source": {"name": "missing license"},
            }])
            kb = KnowledgeBase(root)
            kb.load()
            self.assertEqual(kb.count, 0)
            self.assertTrue(any("incomplete source metadata" in error for error in kb.load_report["errors"]))

    def test_result_exposes_sources_cautions_and_match_reasons(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            self.write_records(root, [{
                "id": "sign-1", "scope": "global", "category": "signage",
                "feature": "direction sign typography", "description": "Distinctive route number and sign color",
                "visual_indicators": ["route number", "typography"], "country_code": "XX",
                "tags": ["方向牌"], "strength": "medium", "review_status": "reviewed",
                "counterexamples": ["同一标志可能跨境使用"], "source": source(),
            }])
            kb = KnowledgeBase(root)
            kb.load()
            result = kb.search("route number", category="signage")
            self.assertEqual(len(result), 1)
            self.assertEqual(result[0]["id"], "sign-1")
            self.assertTrue(result[0]["source"]["url"])
            self.assertTrue(result[0]["cautions"])
            self.assertTrue(result[0]["match_reasons"])
            self.assertIn("不是地理定位概率", result[0]["review_warning"])


if __name__ == "__main__":
    unittest.main()
