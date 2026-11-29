from __future__ import annotations

from io import BytesIO
from typing import Any


class FrameTracker:
    """Cheap frame-change detector. Uses Pillow when available; no hard dependency."""

    def __init__(self, threshold: float = 0.18):
        self.threshold = max(0.01, min(1.0, float(threshold)))
        self._baseline: tuple[int, ...] | None = None
        self._last_digest: str | None = None

    def reset(self) -> None:
        self._baseline = None
        self._last_digest = None

    @staticmethod
    def _fingerprint(image_bytes: bytes) -> tuple[int, ...] | None:
        try:
            from PIL import Image  # Optional dependency; plugin remains usable without it.
            image = Image.open(BytesIO(image_bytes)).convert("L").resize((16, 9))
            return tuple(image.getdata())
        except ImportError:
            return None
        except Exception:
            return None

    def update(self, image_bytes: bytes, digest: str) -> dict[str, Any]:
        """Return changed/score/method. First frame is a baseline, not an alert."""
        current = self._fingerprint(image_bytes)
        if current is not None and self._baseline is not None:
            score = sum(abs(a - b) for a, b in zip(current, self._baseline)) / (len(current) * 255)
            changed = score >= self.threshold
            method = "perceptual_grid"
            if changed:
                self._baseline = current
        elif current is not None:
            score, changed, method = 1.0, True, "perceptual_grid_baseline"
            self._baseline = current
        else:
            changed = digest != self._last_digest
            score = 1.0 if changed else 0.0
            method = "exact_digest_fallback"
        self._last_digest = digest
        return {"changed": changed, "score": round(score, 4), "method": method}
