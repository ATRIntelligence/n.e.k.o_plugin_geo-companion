import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from geo_core.evidence import EvidenceManager


class EvidenceManagerTests(unittest.TestCase):
    def setUp(self):
        self.session = {"round_id": "round-test", "game": "tuxun", "game_state": "in_round", "evidence": []}
        self.manager = EvidenceManager(self.session, threading.RLock())

    def test_record_has_traceability_and_distinguishes_observation(self):
        result = self.manager.record(
            clue="Yellow center line", category="road", reason="Visible in frame",
            candidate_country="A", confidence=0.8, stance="supports",
            evidence_kind="observation", frame_id="frame-12", source_ref="gs_road_lines",
        )
        self.assertTrue(result["success"])
        item = result["record"]
        self.assertEqual(item["evidence_id"], "round-test-ev-0001")
        self.assertEqual(item["frame_ids"], ["frame-12"])
        self.assertEqual(item["source_ref"], "gs_road_lines")
        self.assertEqual(item["status"], "active")

    def test_duplicate_is_not_added_twice_and_collects_frame_ids(self):
        args = dict(clue="Yellow center line", category="road", reason="Seen", frame_id="f1")
        first = self.manager.record(**args)
        second = self.manager.record(**{**args, "frame_id": "f2"})
        self.assertFalse(first["duplicate"])
        self.assertTrue(second["duplicate"])
        self.assertEqual(len(self.session["evidence"]), 1)
        self.assertEqual(self.session["evidence"][0]["frame_ids"], ["f1", "f2"])

    def test_deduplication_normalizes_whitespace_and_case(self):
        self.manager.record(clue="Yellow  center line", category="Road", reason="Seen")
        result = self.manager.record(clue="yellow center line", category="road", reason="Seen again")
        self.assertTrue(result["duplicate"])
        self.assertEqual(len(self.session["evidence"]), 1)

    def test_record_many_batches_distinct_clues_and_auto_links_shared_frame(self):
        result = self.manager.record_many([
            {"clue": "Yellow center line", "category": "road", "reason": "Visible", "candidate_country": "Japan", "confidence": 0.7, "frame_id": "frame-1"},
            {"clue": "Left-side driving", "category": "traffic", "reason": "Visible", "candidate_country": "Japan", "confidence": 0.8, "frame_id": "frame-1"},
        ])
        self.assertTrue(result["success"])
        self.assertEqual(result["submitted_count"], 2)
        self.assertEqual(result["created_count"], 2)
        self.assertEqual(len(self.session["evidence"]), 2)
        self.assertEqual(len(self.session["evidence_relations"]), 1)
        self.assertEqual(self.session["evidence_relations"][0]["relation"], "shared_frame")

    def test_record_many_validates_before_writing(self):
        result = self.manager.record_many([
            {"clue": "Valid", "category": "road", "reason": "Seen"},
            {"clue": "Missing category", "reason": "Seen"},
        ])
        self.assertFalse(result["success"])
        self.assertEqual(len(self.session["evidence"]), 0)

    def test_record_many_enforces_batch_limit(self):
        result = self.manager.record_many([{"clue": "x", "category": "road", "reason": "seen"}] * 13)
        self.assertFalse(result["success"])
        self.assertEqual(len(self.session["evidence"]), 0)

    def test_revision_keeps_audit_history(self):
        item = self.manager.record(clue="White sign", category="signage", reason="Initial").get("record")
        result = self.manager.revise(
            evidence_id=item["evidence_id"], action="correct",
            reason="Later frame shows it is blue", clue="Blue sign",
            stance="opposes", confidence=0.3,
        )
        self.assertTrue(result["success"])
        self.assertEqual(item["clue"], "Blue sign")
        self.assertEqual(len(item["revision_history"]), 1)
        self.assertEqual(item["revision_history"][0]["before"]["clue"], "White sign")

    def test_withdrawn_evidence_is_hidden_by_default_but_retained(self):
        item = self.manager.record(clue="A clue", category="road", reason="Observed").get("record")
        self.manager.revise(evidence_id=item["evidence_id"], action="withdraw", reason="Mirrored image")
        self.assertEqual(self.manager.list()["evidence_count"], 0)
        self.assertEqual(self.manager.list(include_withdrawn=True)["evidence_count"], 1)


    def test_same_source_is_automatically_linked_and_discounted(self):
        first = self.manager.record(
            clue="Yellow center line", category="road", reason="Frame one",
            candidate_country="Japan", confidence=0.7, source_ref="kb:road-markings",
        )["record"]
        second = self.manager.record(
            clue="Narrow road shoulder", category="road", reason="Another clue from same source",
            candidate_country="Japan", confidence=0.9, source_ref="kb:road-markings",
        )["record"]
        self.assertEqual(len(self.session["evidence_relations"]), 1)
        self.assertEqual(self.session["evidence_relations"][0]["relation"], "same_source")
        compared = self.manager.compare(["Japan"])["comparison"][0]
        self.assertEqual(compared["supporting_clues"], 2)
        self.assertEqual(compared["independent_support_groups"], 1)
        self.assertEqual(compared["support_weight_sum"], 1.6)
        self.assertEqual(compared["dependency_adjusted_support_weight"], 0.9)


    def test_duplicate_seen_in_new_frame_links_to_other_frame_evidence(self):
        first = self.manager.record(
            clue="Yellow center line", category="road", reason="Seen", frame_id="frame-1",
        )["record"]
        second = self.manager.record(
            clue="Blue road sign", category="signage", reason="Seen", frame_id="frame-2",
        )["record"]
        repeated = self.manager.record(
            clue="Yellow center line", category="road", reason="Seen again", frame_id="frame-2",
        )
        self.assertTrue(repeated["duplicate"])
        self.assertEqual(repeated["record"]["evidence_id"], first["evidence_id"])
        self.assertEqual(len(self.session["evidence_relations"]), 1)
        self.assertEqual(self.session["evidence_relations"][0]["target_evidence_id"], second["evidence_id"])

    def test_distinct_unlinked_evidence_remains_independent(self):
        self.manager.record(
            clue="Yellow center line", category="road", reason="Seen",
            candidate_country="Japan", confidence=0.6, source_ref="source-A",
        )
        self.manager.record(
            clue="Left-side driving", category="traffic", reason="Seen",
            candidate_country="Japan", confidence=0.7, source_ref="source-B",
        )
        compared = self.manager.compare(["Japan"])["comparison"][0]
        self.assertEqual(compared["independent_support_groups"], 2)
        self.assertEqual(compared["dependency_adjusted_support_weight"], 1.3)

    def test_shared_frame_auto_link_does_not_duplicate_evidence(self):
        self.manager.record(clue="White sign", category="signage", reason="Observed", frame_id="frame-1")
        self.manager.record(clue="Left-side driving", category="traffic", reason="Observed", frame_id="frame-1")
        self.assertEqual(len(self.session["evidence"]), 2)
        self.assertEqual(self.session["evidence_relations"][0]["relation"], "shared_frame")

    def test_manual_relationship_validation_and_deduplication(self):
        first = self.manager.record(clue="White sign", category="signage", reason="Observed")["record"]
        second = self.manager.record(clue="Yellow line", category="road", reason="Observed")["record"]
        result = self.manager.link(
            source_evidence_id=first["evidence_id"], target_evidence_id=second["evidence_id"],
            relation="corroborates", reason="Both independently support the candidate.",
        )
        self.assertTrue(result["success"])
        again = self.manager.link(
            source_evidence_id=second["evidence_id"], target_evidence_id=first["evidence_id"],
            relation="corroborates", reason="Repeated in reverse order.",
        )
        self.assertTrue(again["duplicate"])
        self.assertEqual(len(self.session["evidence_relations"]), 1)

    def test_derived_from_is_directional_and_dependency_adjusted(self):
        observation = self.manager.record(
            clue="Road sign has Japanese script", category="signage", reason="Directly visible",
            candidate_country="Japan", confidence=0.8, evidence_kind="observation",
        )["record"]
        inference = self.manager.record(
            clue="Likely Japanese town", category="language", reason="Inferred from the sign",
            candidate_country="Japan", confidence=0.95, evidence_kind="inference",
        )["record"]
        result = self.manager.link(
            source_evidence_id=inference["evidence_id"], target_evidence_id=observation["evidence_id"],
            relation="derived_from", reason="The location inference depends on the observed script.",
        )
        self.assertTrue(result["success"])
        comparison = self.manager.compare(["Japan"])["comparison"][0]
        self.assertEqual(comparison["independent_support_groups"], 1)
        self.assertEqual(comparison["dependency_adjusted_support_weight"], 0.95)
        self.assertEqual(comparison["dependency_discount"]["support"], 0.8)

    def test_contradiction_and_network_view(self):
        first = self.manager.record(clue="Sign is blue", category="signage", reason="Frame A")["record"]
        second = self.manager.record(clue="Sign is red", category="signage", reason="Frame B")["record"]
        self.manager.link(
            source_evidence_id=first["evidence_id"], target_evidence_id=second["evidence_id"],
            relation="contradicts", reason="Descriptions conflict.",
        )
        graph = self.manager.network(evidence_id=first["evidence_id"])
        self.assertEqual(graph["node_count"], 2)
        self.assertEqual(graph["relation_count"], 1)
        self.assertEqual(graph["relations"][0]["relation"], "contradicts")

    def test_withdrawn_node_hides_attached_relation_by_default(self):
        first = self.manager.record(clue="Sign is blue", category="signage", reason="Frame A")["record"]
        second = self.manager.record(clue="Sign is red", category="signage", reason="Frame B")["record"]
        self.manager.link(
            source_evidence_id=first["evidence_id"], target_evidence_id=second["evidence_id"],
            relation="contradicts", reason="Descriptions conflict.",
        )
        self.manager.revise(evidence_id=first["evidence_id"], action="withdraw", reason="Wrong interpretation")
        self.assertEqual(self.manager.network()["relation_count"], 0)
        self.assertEqual(self.manager.network(include_withdrawn=True)["relation_count"], 1)

    def test_relation_cannot_cross_round_or_reference_inactive_evidence(self):
        first = self.manager.record(clue="A clue", category="road", reason="Seen")["record"]
        second = self.manager.record(clue="B clue", category="road", reason="Seen")["record"]
        self.session["round_id"] = "round-next"
        result = self.manager.link(
            source_evidence_id=first["evidence_id"], target_evidence_id=second["evidence_id"],
            relation="related_to", reason="Should fail",
        )
        self.assertFalse(result["success"])

    def test_evidence_cannot_be_added_outside_active_round(self):
        self.session["game_state"] = "round_result"
        result = self.manager.record(clue="A clue", category="road", reason="Observed")
        self.assertFalse(result["success"])
        self.assertEqual(result["reason"], "no_confirmed_active_round")


if __name__ == "__main__":
    unittest.main()
