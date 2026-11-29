import asyncio
import ctypes
import sys
import threading
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))

from capture.windows import WindowsWindowCapture
from geo_core.frame_tracker import FrameTracker

from plugin.plugins.neko_geo_companion import NekoGeoCompanion
from plugin.plugins.neko_geo_companion.capture.windows import CaptureError
from plugin.sdk.plugin import Err, Ok

JPEG = b"\xff\xd8\xff\xe0" + b"\x00" * 64


class _Logger:
    def __init__(self):
        self.lines = []

    def _record(self, level, message, *args):
        text = str(message)
        if args:
            try:
                text = text.format(*args)
            except Exception:
                text = f"{text} {args!r}"
        self.lines.append((level, text))

    def debug(self, message, *args, **kwargs):
        self._record("debug", message, *args)

    def info(self, message, *args, **kwargs):
        self._record("info", message, *args)

    def warning(self, message, *args, **kwargs):
        self._record("warning", message, *args)

    def error(self, message, *args, **kwargs):
        self._record("error", message, *args)

    def exception(self, message, *args, **kwargs):
        self._record("exception", message, *args)

    def text(self):
        return "\n".join(text for _level, text in self.lines)


class _Capture:
    def __init__(self, matches, image=(JPEG, "image/jpeg"), failure=None):
        self.matches = matches
        self.image = image
        self.failure = failure
        self.captured = []
        self.foreground_requests = 0
        self.foreground_value = 0x4242  # plugin panel owns the foreground

    def foreground_hwnd(self):
        self.foreground_requests += 1
        return self.foreground_value

    def find_game_windows(self, title_keywords, foreground_only=False):
        assert foreground_only is False, "manual capture must not filter by foreground"
        return list(self.matches)

    def capture_via_bridge(self, window):
        if self.failure is not None:
            raise self.failure
        self.captured.append(window)
        return self.image

    def find_game_window(self, title_keywords, foreground_only=True):
        raise AssertionError("manual capture must use find_game_windows, not find_game_window")


def _window(hwnd, title, keyword_index=0, z=0, foreground=False):
    return {
        "hwnd": hwnd,
        "pid": 4000 + hwnd,
        "title": title,
        "matched_keyword": "GeoGuessr" if keyword_index == 0 else "图寻",
        "matched_keyword_index": keyword_index,
        "is_foreground": foreground,
        "z_index": z,
    }


def _make_plugin(capture):
    async def _geo_config():
        return {
            "geo": {
                "window_title_keywords": ["GeoGuessr", "图寻", "Tuxun"],
                "max_image_bytes": 8 * 1024 * 1024,
            }
        }

    plugin = object.__new__(NekoGeoCompanion)
    plugin._capture = capture
    plugin._capture_error = None
    plugin._session = {
        "round_id": "round-test",
        "game": "geoguessr",
        "game_state": "in_round",
        "evidence": [],
    }
    plugin._state_lock = threading.RLock()
    plugin._frame_tracker = FrameTracker()
    plugin._last_image_hash = None
    plugin._last_analysis_at = 0.0
    plugin._pending_scene_change = False
    plugin._pending_scene_change_fallback = False
    plugin._session_file = Path("unused")
    plugin.logger = _Logger()
    plugin._geo_config = _geo_config
    plugin.pushed = []

    def _push_message(**kwargs):
        plugin.pushed.append(kwargs)
        return {"submitted": True}

    plugin.push_message = _push_message
    return plugin


class ManualCaptureTests(unittest.TestCase):
    def test_background_game_window_is_found_while_panel_is_foreground(self):
        capture = _Capture([_window(0x111, "GeoGuessr - 地图探索")])
        plugin = _make_plugin(capture)
        result = asyncio.run(plugin.capture_now())
        self.assertIsInstance(result, Ok)
        payload = result.value
        self.assertEqual(payload["status"], "submitted")
        self.assertEqual(payload["selected"]["hwnd"], 0x111)
        self.assertFalse(payload["selected"]["is_foreground"])
        self.assertEqual(payload["foreground_hwnd"], 0x4242)
        self.assertFalse(payload["ambiguous"])
        self.assertEqual(capture.captured[0]["hwnd"], 0x111)
        self.assertEqual(len(plugin.pushed), 1)
        parts = plugin.pushed[0]["parts"]
        self.assertEqual(parts[1]["type"], "image")
        self.assertEqual(parts[1]["data"], JPEG)
        self.assertEqual(parts[1]["mime"], "image/jpeg")
        log = plugin.logger.text()
        for expected in (
            "[Geo Debug] Foreground HWND: ",
            "[Geo Debug] Matched game windows: ",
            "[Geo Debug] Selected window title: ",
            "[Geo Debug] Selected HWND: ",
            "[Geo Debug] Capture started",
            "[Geo Debug] Capture completed",
            "[Geo Debug] Bridge source id: ",
            "[Geo Debug] Screenshot bytes: ",
            "[Geo Debug] Screenshot MIME: ",
        ):
            self.assertIn(expected, log)

    def test_no_matching_window_reports_keywords(self):
        capture = _Capture([])
        plugin = _make_plugin(capture)
        result = asyncio.run(plugin.capture_now())
        self.assertIsInstance(result, Err)
        self.assertIn("GeoGuessr", str(result.error))
        self.assertEqual(plugin.pushed, [])

    def test_multiple_candidates_are_reported_as_ambiguous(self):
        capture = _Capture([
            _window(0x222, "GeoGuessr - 标签页 A", z=1),
            _window(0x333, "GeoGuessr - 标签页 B", z=0),
        ])
        plugin = _make_plugin(capture)
        result = asyncio.run(plugin.capture_now())
        self.assertIsInstance(result, Ok)
        payload = result.value
        self.assertTrue(payload["ambiguous"])
        self.assertEqual(payload["candidate_count"], 2)
        self.assertEqual(payload["selected"]["hwnd"], 0x333)  # topmost in z-order
        self.assertIn("Ambiguous target", plugin.logger.text())

    def test_bridge_failure_reports_stage_and_reason(self):
        capture = _Capture([_window(0x111, "GeoGuessr")], failure=CaptureError("source_not_found"))
        plugin = _make_plugin(capture)
        result = asyncio.run(plugin.capture_now())
        self.assertIsInstance(result, Err)
        self.assertIn("bridge_screenshot", str(result.error))
        self.assertIn("source_not_found", str(result.error))
        self.assertEqual(plugin.pushed, [])


@unittest.skipUnless(hasattr(ctypes, "windll"), "Windows-only enumeration check")
class WindowEnumerationSmokeTests(unittest.TestCase):
    def test_enumeration_survives_without_matches(self):
        capture = WindowsWindowCapture()
        matches = capture.find_game_windows(["__no_such_game_window_keyword__"], foreground_only=False)
        self.assertIsInstance(matches, list)
        self.assertEqual(matches, [])
        self.assertIsInstance(capture.foreground_hwnd(), int)


if __name__ == "__main__":
    unittest.main()
