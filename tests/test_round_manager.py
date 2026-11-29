import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from geo_core.round_manager import RoundManager


class RoundManagerTests(unittest.TestCase):
    def test_requires_two_observations_for_transition(self):
        session = {"round_id": "old", "game_state": "lobby", "evidence": [{"clue": "old"}], "game_round_number": 0}
        manager = RoundManager(session)
        first = manager.observe("in_round", 0.9, "tuxun", "play screen")
        self.assertFalse(first["transition"])
        self.assertEqual(session["round_id"], "old")
        second = manager.observe("in_round", 0.9, "tuxun", "same state")
        self.assertTrue(second["new_round"])
        self.assertEqual(session["evidence"], [])
        self.assertEqual(session["game_round_number"], 1)

    def test_result_to_next_round_creates_new_id_and_clears_old_clues(self):
        session = {"round_id": "r1", "game_state": "round_result", "evidence": [{"clue": "old"}], "game_round_number": 1}
        manager = RoundManager(session)
        manager.observe("in_round", 0.95, "geoguessr", "new round screen")
        result = manager.observe("in_round", 0.95, "geoguessr", "same new round screen")
        self.assertTrue(result["new_round"])
        self.assertNotEqual(session["round_id"], "r1")
        self.assertEqual(session["game_round_number"], 2)
        self.assertEqual(session["evidence"], [])

    def test_unknown_never_clears_evidence(self):
        session = {"round_id": "r1", "game_state": "in_round", "evidence": [{"clue": "road"}]}
        session["pending_game_state"] = "round_result"
        session["pending_state_count"] = 1
        result = RoundManager(session).observe("unknown", 0.99, reason="blurred")
        self.assertFalse(result["accepted"])
        self.assertEqual(len(session["evidence"]), 1)
        self.assertEqual(session["pending_game_state"], "")

    def test_new_round_clears_evidence_relationship_graph(self):
        session = {
            "round_id": "round-old", "game_state": "round_result",
            "evidence": [{"evidence_id": "old-ev-1"}],
            "evidence_relations": [{"relation_id": "old-rel-1"}],
        }
        manager = RoundManager(session)
        manager.start_new_round("tuxun")
        self.assertEqual(session["evidence"], [])
        self.assertEqual(session["evidence_relations"], [])
        self.assertEqual(session["evidence_relation_sequence"], 0)


if __name__ == "__main__":
    unittest.main()
