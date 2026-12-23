from __future__ import annotations

from io import BytesIO

from PIL import Image

from desktop.engine.screen_capture import ScreenCapture


class ScreenshotService:
    def __init__(self, screen_capture: ScreenCapture | None = None):
        self.screen_capture = screen_capture or ScreenCapture()

    def capture_png(self) -> bytes:
        image = self.screen_capture.capture()
        return self.encode_png(image)

    @staticmethod
    def encode_png(image: Image.Image) -> bytes:
        output = BytesIO()
        image.save(output, format="PNG", optimize=True)
        return output.getvalue()

    @staticmethod
    def image_from_bytes(image_bytes: bytes) -> Image.Image:
        with Image.open(BytesIO(image_bytes)) as image:
            # Return a detached copy so callers can use it after the file wrapper closes.
            return image.copy()
