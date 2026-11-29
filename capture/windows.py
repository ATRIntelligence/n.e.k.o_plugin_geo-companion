from __future__ import annotations

import base64
import ctypes
import json
import urllib.error
import urllib.request
from ctypes import wintypes
from dataclasses import dataclass
from io import BytesIO


class CaptureError(RuntimeError):
    pass


@dataclass
class GameWindow:
    hwnd: int
    pid: int
    title: str


def _keyword_rank(window: dict) -> tuple[int, int, int]:
    """Deterministic ranking for candidate game windows.

    1. the window the user is looking at (foreground) wins first;
    2. then the configured keyword order (``window_title_keywords``);
    3. then z-order (EnumWindows yields topmost windows first).
    """
    return (
        0 if window.get("is_foreground") else 1,
        int(window.get("matched_keyword_index", 0)),
        int(window.get("z_index", 0)),
    )


def select_game_window(matches: list[dict]) -> tuple[dict | None, list[dict]]:
    """Pick one target window from candidate matches.

    Returns ``(selected, contenders)``. ``contenders`` holds every candidate
    sorted by rank; callers must surface ambiguity when it contains more than
    one entry so the wrong window is never captured silently.
    """
    if not matches:
        return None, []
    ranked = sorted(matches, key=_keyword_rank)
    return ranked[0], ranked


class WindowsWindowCapture:
    """Enumerate game windows with Win32 and capture them through N.E.K.O.'s local bridge."""

    BASE_URL = "http://127.0.0.1:48911"

    def __init__(self, base_url: str | None = None):
        self.base_url = (base_url or self.BASE_URL).rstrip("/")
        if not hasattr(ctypes, "windll"):
            raise RuntimeError("WindowsWindowCapture can only run on Windows.")
        self.user32 = ctypes.windll.user32
        # HWND is pointer-sized on 64-bit Windows; set the return type explicitly
        # to prevent ctypes' default 32-bit integer truncation.
        self.user32.GetForegroundWindow.restype = wintypes.HWND
        # Last desktopCapturer source id reported by the renderer (diagnostics only).
        self.last_source_id = ""

    def foreground_hwnd(self) -> int:
        """Current foreground HWND, or 0 when Windows reports none."""
        return int(self.user32.GetForegroundWindow())

    def find_game_windows(
        self,
        title_keywords: list[str],
        foreground_only: bool = False,
    ) -> list[dict]:
        """Enumerate visible, non-minimized windows whose title hits a keyword.

        Matches are returned in EnumWindows order (z-order, topmost first) and
        carry ``matched_keyword``/``matched_keyword_index``/``is_foreground``/
        ``z_index`` so callers can rank them deterministically.
        """
        keywords = [str(k).strip() for k in (title_keywords or []) if str(k).strip()]
        foreground = self.foreground_hwnd()
        matches: list[dict] = []

        enum_callback_type = ctypes.WINFUNCTYPE(
            wintypes.BOOL, wintypes.HWND, wintypes.LPARAM
        )

        def callback(hwnd, _lparam):
            if not self.user32.IsWindowVisible(hwnd):
                return True
            if self.user32.IsIconic(hwnd):
                return True
            hwnd_int = int(hwnd)
            if foreground_only and hwnd_int != foreground:
                return True

            length = self.user32.GetWindowTextLengthW(hwnd)
            if length <= 0:
                return True
            title_buf = ctypes.create_unicode_buffer(length + 1)
            self.user32.GetWindowTextW(hwnd, title_buf, length + 1)
            title = title_buf.value.strip()
            if not title:
                return True

            lowered = title.casefold()
            matched_index = -1
            for index, keyword in enumerate(keywords):
                if keyword.casefold() in lowered:
                    matched_index = index
                    break
            if matched_index < 0:
                return True

            pid = wintypes.DWORD(0)
            self.user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            matches.append({
                "hwnd": hwnd_int,
                "pid": int(pid.value),
                "title": title,
                "matched_keyword": keywords[matched_index],
                "matched_keyword_index": matched_index,
                "is_foreground": hwnd_int == foreground,
                "z_index": len(matches),
            })
            return True

        callback_ref = enum_callback_type(callback)
        if not self.user32.EnumWindows(callback_ref, 0):
            raise CaptureError("EnumWindows failed.")
        return matches

    def find_game_window(
        self,
        title_keywords: list[str],
        foreground_only: bool = True,
    ) -> dict | None:
        """Backward-compatible single-window lookup (topmost match in z-order)."""
        matches = self.find_game_windows(title_keywords, foreground_only=foreground_only)
        return matches[0] if matches else None

    def capture_via_bridge(self, window: dict) -> tuple[bytes, str]:
        """The official bridge accepts a native HWND as target_id and returns a data URL."""
        try:
            with urllib.request.urlopen(
                self.base_url + "/api/capture/health", timeout=4
            ) as response:
                health = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            if exc.code == 503:
                raise CaptureError("No N.E.K.O. Electron renderer is connected to Capture Bridge.") from exc
            raise CaptureError(f"Capture Bridge health check failed: HTTP {exc.code}") from exc
        except (OSError, json.JSONDecodeError) as exc:
            raise CaptureError(f"Cannot reach N.E.K.O. Capture Bridge: {exc}") from exc

        if not health.get("available", False):
            raise CaptureError("Capture Bridge is unavailable; open the N.E.K.O. desktop renderer.")

        payload = json.dumps({
            "target_id": int(window["hwnd"]),
            "pid": int(window["pid"]),
            "title": str(window["title"])[:512],
        }).encode("utf-8")

        request = urllib.request.Request(
            self.base_url + "/api/capture/screenshot",
            data=payload,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=35) as response:
                result = json.loads(response.read().decode("utf-8"))
        except urllib.error.HTTPError as exc:
            detail = ""
            try:
                detail = exc.read().decode("utf-8", errors="replace")[:300]
            except Exception:
                pass
            raise CaptureError(f"Screenshot request failed: HTTP {exc.code} {detail}") from exc
        except (OSError, json.JSONDecodeError) as exc:
            raise CaptureError(f"Screenshot request failed: {exc}") from exc

        if not result.get("success"):
            raise CaptureError(f"Capture Bridge returned an unsuccessful result: {result.get('error', 'unknown_error')}")
        self.last_source_id = str(result.get("source_id") or "")

        data_url = result.get("image", "")
        if not isinstance(data_url, str) or "," not in data_url:
            raise CaptureError("Capture Bridge response did not contain a valid image data URL.")

        header, encoded = data_url.split(",", 1)
        mime = header.removeprefix("data:").split(";", 1)[0] or "image/jpeg"
        try:
            image_bytes = base64.b64decode(encoded, validate=True)
        except Exception as exc:
            raise CaptureError("Capture Bridge returned invalid base64 image data.") from exc

        if not image_bytes:
            raise CaptureError("Capture Bridge returned an empty image.")
        if mime not in {"image/jpeg", "image/png", "image/webp"}:
            raise CaptureError(f"Unsupported screenshot MIME type: {mime}")
        _validate_image_bytes(image_bytes, mime)
        return image_bytes, mime


def _validate_image_bytes(image_bytes: bytes, mime: str) -> None:
    """Reject payloads that claim success but cannot be a real screenshot.

    Header check is dependency-free; when Pillow happens to be installed the
    full decode is verified as well, so a "submitted" result never hides a
    garbage/black-empty capture.
    """
    headers = {
        "image/png": (b"\x89PNG\r\n\x1a\n", None),
        "image/jpeg": (b"\xff\xd8\xff", None),
        "image/webp": (b"RIFF", b"WEBP"),
    }
    expected, secondary = headers.get(mime, (None, None))
    if expected is not None and not image_bytes.startswith(expected):
        raise CaptureError(
            f"Screenshot payload is not valid {mime} data (header check failed)."
        )
    if secondary is not None and image_bytes[8:12] != secondary:
        raise CaptureError("Screenshot payload is not a valid WebP container.")
    try:
        from PIL import Image  # Optional dependency; capture works without it.
    except ImportError:
        return
    except Exception:
        return
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            image.verify()
        with Image.open(BytesIO(image_bytes)) as image:
            width, height = image.size
    except Exception as exc:
        raise CaptureError(f"Screenshot bytes could not be decoded as an image: {exc}") from exc
    if width <= 0 or height <= 0:
        raise CaptureError("Decoded screenshot has a zero size.")
