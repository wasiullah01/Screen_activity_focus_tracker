from __future__ import annotations

from threading import Event, Thread
from time import monotonic
from typing import Callable

from desktop.engine.activity_classifier import ActivityClassification, ActivityClassifier
from desktop.services.screenshot_service import ScreenshotService
from desktop.services.tracking_service import TrackingService


CAPTURE_INTERVAL_SECONDS = 10.0


class TrackingWorker:
    def __init__(
        self,
        tracking_service: TrackingService,
        screenshot_service: ScreenshotService,
        classifier: ActivityClassifier,
        interval_seconds: float = CAPTURE_INTERVAL_SECONDS,
        on_activity: Callable[[ActivityClassification, dict], None] | None = None,
    ):
        if interval_seconds <= 0:
            raise ValueError("interval_seconds must be positive.")
        self.tracking_service = tracking_service
        self.screenshot_service = screenshot_service
        self.classifier = classifier
        self.interval_seconds = interval_seconds
        self.on_activity = on_activity
        self._stop_event = Event()
        self._thread: Thread | None = None
        self.error: Exception | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            raise RuntimeError("Tracking worker is already running.")
        if self.tracking_service.session_id is None:
            raise RuntimeError("Start an explicitly consented tracking session first.")
        self._stop_event.clear()
        self.error = None
        self._thread = Thread(target=self._run, name="screen-tracker", daemon=True)
        self._thread.start()

    def stop(self, timeout: float | None = None) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout)
            if self._thread.is_alive():
                raise TimeoutError("Tracking worker did not stop before the timeout.")
            self._thread = None
        if self.error is not None:
            raise RuntimeError("Tracking worker failed.") from self.error
        self.tracking_service.stop()

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def _run(self) -> None:
        try:
            # Use a monotonic clock so wall-clock changes do not skew capture spacing.
            next_capture = monotonic()
            while not self._stop_event.is_set():
                if not self.tracking_service.tracking_consent:
                    raise PermissionError("Tracking consent has been revoked.")
                frame = self.screenshot_service.screen_capture.capture()
                classification = self.classifier.classify(frame)
                screenshot = self.screenshot_service.encode_png(frame)
                activity = self.tracking_service.record_activity(
                    label=classification.label,
                    confidence=classification.confidence,
                    screenshot=screenshot,
                )
                if self.on_activity is not None:
                    # The callback runs on this worker thread; UI consumers should queue it.
                    self.on_activity(classification, activity)
                next_capture += self.interval_seconds
                self._stop_event.wait(max(0.0, next_capture - monotonic()))
        except Exception as exc:
            self.error = exc
            self._stop_event.set()
            try:
                self.tracking_service.stop()
            except Exception as cleanup_error:
                exc.add_note(f"Could not end the remote session after worker failure: {cleanup_error}")
