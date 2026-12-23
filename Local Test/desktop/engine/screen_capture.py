from __future__ import annotations

from PIL import Image
from mss import mss


class ScreenCapture:
    def capture(self, monitor_index: int = 1) -> Image.Image:
        with mss() as capture:
            # MSS index 0 is the combined virtual display; real monitor indices start at 1.
            if monitor_index < 1 or monitor_index >= len(capture.monitors):
                raise ValueError(f"Monitor index must be between 1 and {len(capture.monitors) - 1}.")
            frame = capture.grab(capture.monitors[monitor_index])
            return Image.frombytes("RGB", frame.size, frame.rgb)
