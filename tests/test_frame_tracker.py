import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from geo_core.frame_tracker import FrameTracker


class FrameTrackerTests(unittest.TestCase):
    def test_digest_fallback_detects_first_and_changed_frames(self):
        tracker = FrameTracker()
        first = tracker.update(b"frame-a", "a")
        same = tracker.update(b"frame-a", "a")
        changed = tracker.update(b"frame-b", "b")
        self.assertTrue(first["changed"])
        self.assertFalse(same["changed"])
        self.assertTrue(changed["changed"])

if __name__ == "__main__":
    unittest.main()
