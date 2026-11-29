import struct
import sys
import unittest
import zlib
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parents[1]))
from capture.windows import CaptureError, _validate_image_bytes, select_game_window


def _png_1x1() -> bytes:
    """A real, decodable 1x1 black PNG (works with or without Pillow)."""

    def chunk(tag: bytes, data: bytes) -> bytes:
        return (
            struct.pack(">I", len(data))
            + tag
            + data
            + struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF)
        )

    ihdr = struct.pack(">IIBBBBB", 1, 1, 8, 2, 0, 0, 0)
    idat = zlib.compress(b"\x00\x00\x00\x00")
    return b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", ihdr) + chunk(b"IDAT", idat) + chunk(b"IEND", b"")


def _pillow_available() -> bool:
    try:
        import PIL  # noqa: F401
    except Exception:
        return False
    return True


def _win(hwnd, title, keyword_index=0, z=0, foreground=False, keyword=None):
    return {
        "hwnd": hwnd,
        "pid": 1000 + hwnd,
        "title": title,
        "matched_keyword": keyword if keyword is not None else f"kw{keyword_index}",
        "matched_keyword_index": keyword_index,
        "is_foreground": foreground,
        "z_index": z,
    }


class SelectGameWindowTests(unittest.TestCase):
    def test_empty_matches_select_nothing(self):
        selected, contenders = select_game_window([])
        self.assertIsNone(selected)
        self.assertEqual(contenders, [])

    def test_single_match_is_selected_without_ambiguity(self):
        window = _win(100, "GeoGuessr - 地图探索")
        selected, contenders = select_game_window([window])
        self.assertEqual(selected["hwnd"], 100)
        self.assertEqual(len(contenders), 1)

    def test_topmost_window_wins_when_keywords_tie(self):
        background = _win(200, "GeoGuessr - 地图探索", keyword_index=0, z=1)
        occluded = _win(300, "GeoGuessr - 另一个标签页", keyword_index=0, z=0)
        selected, contenders = select_game_window([background, occluded])
        self.assertEqual(selected["hwnd"], 300)
        self.assertGreater(len(contenders), 1, "two candidates must be reported as ambiguous")

    def test_foreground_game_window_wins_over_background_rank(self):
        foreground = _win(400, "图寻 - 街景", keyword_index=2, z=3, foreground=True)
        background = _win(500, "GeoGuessr", keyword_index=0, z=0)
        selected, _ = select_game_window([background, foreground])
        self.assertEqual(selected["hwnd"], 400)

    def test_configured_keyword_order_beats_z_order(self):
        tuxun = _win(600, "图寻 - 街景", keyword_index=1, z=4)
        geoguessr = _win(700, "GeoGuessr", keyword_index=0, z=0)
        selected, _ = select_game_window([tuxun, geoguessr])
        self.assertEqual(selected["hwnd"], 700)

    def test_matches_without_extra_fields_do_not_crash(self):
        selected, contenders = select_game_window([{"hwnd": 1, "pid": 2, "title": "GeoGuessr"}])
        self.assertEqual(selected["hwnd"], 1)
        self.assertEqual(len(contenders), 1)


class ImagePayloadValidationTests(unittest.TestCase):
    def test_real_png_is_accepted_and_decodable(self):
        _validate_image_bytes(_png_1x1(), "image/png")

    def test_real_png_rejected_when_declared_as_jpeg(self):
        with self.assertRaises(CaptureError):
            _validate_image_bytes(_png_1x1(), "image/jpeg")

    def test_mismatched_payload_rejected(self):
        with self.assertRaises(CaptureError):
            _validate_image_bytes(b"not-an-image", "image/jpeg")

    def test_webp_without_container_marker_rejected(self):
        with self.assertRaises(CaptureError):
            _validate_image_bytes(b"RIFF" + b"\x00\x00\x00\x00" + b"NOPE" + b"\x00" * 8, "image/webp")

    @unittest.skipIf(
        _pillow_available(),
        "synthetic JPEG header is not decodable; the decode gate is covered by the PNG test",
    )
    def test_jpeg_header_accepted_without_pillow(self):
        _validate_image_bytes(b"\xff\xd8\xff\xe0" + b"\x00" * 32, "image/jpeg")

    @unittest.skipIf(
        _pillow_available(),
        "synthetic WebP header is not decodable; the decode gate is covered by the PNG test",
    )
    def test_webp_header_accepted_without_pillow(self):
        _validate_image_bytes(
            b"RIFF" + b"\x00\x00\x00\x00" + b"WEBP" + b"\x00" * 16, "image/webp"
        )


if __name__ == "__main__":
    unittest.main()
