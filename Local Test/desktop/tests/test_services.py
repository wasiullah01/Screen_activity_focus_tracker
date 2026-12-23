from pathlib import Path
from threading import Event
from unittest.mock import Mock

import pytest
from PIL import Image

from desktop.engine.activity_classifier import ActivityClassification, ActivityClassifier
from desktop.engine.feature_extractor import extract_features
from desktop.engine.screen_capture import ScreenCapture
from desktop.services.api_client import ApiClient
from desktop.services.screenshot_service import ScreenshotService
from desktop.services.tracking_service import TrackingService
from desktop.storage.local_storage import LocalStorage
from desktop.ui.dashboard import format_duration
from desktop.workers.tracking_worker import TrackingWorker


class FakeApiClient:
    def __init__(self):
        self.calls = []

    def start_session(self, device_name=None):
        self.calls.append(("start", device_name))
        return {"id": "test-session"}

    def create_activity(self, **payload):
        self.calls.append(("activity", payload))
        return {"id": "test-activity"}

    def upload_screenshot(self, activity_id, screenshot):
        self.calls.append(("screenshot", activity_id, screenshot))

    def end_session(self, session_id):
        self.calls.append(("end", session_id))
        return {"id": session_id, "ended_at": "now"}


class FakeScreenCapture:
    def capture(self):
        return Image.new("RGB", (3, 2), color="#334455")


def test_tracking_requires_consent_and_sends_activity(tmp_path: Path):
    api = FakeApiClient()
    service = TrackingService(api, LocalStorage(tmp_path / "settings.json"))

    with pytest.raises(PermissionError):
        service.start("workstation")

    service.grant_tracking_consent()
    assert service.start("workstation") == "test-session"
    activity = service.record_activity("productive", 0.9, b"image")
    assert activity["id"] == "test-activity"
    assert [call[0] for call in api.calls] == ["start", "activity", "screenshot"]
    assert service.stop()["id"] == "test-session"


def test_local_storage_persists_preferences(tmp_path: Path):
    path = tmp_path / "settings.json"
    LocalStorage(path).set("tracking_consent", True)
    assert LocalStorage(path).get("tracking_consent") is True


def test_api_client_uses_backend_contract_and_auth_token():
    client = ApiClient("http://localhost:8000/api/v1")
    client.set_access_token("test-token")
    response = Mock(ok=True, status_code=200, content=b'{"id":"activity"}')
    response.json.return_value = {"id": "activity"}
    client._session.request = Mock(return_value=response)

    result = client.create_activity(
        "session-id",
        "productive",
        0.8,
        "2026-12-22T12:00:00+00:00",
    )

    assert result == {"id": "activity"}
    args, kwargs = client._session.request.call_args
    assert args[:2] == ("POST", "http://localhost:8000/api/v1/activities")
    assert kwargs["headers"]["Authorization"] == "Bearer test-token"
    assert kwargs["json"] == {
        "session_id": "session-id",
        "label": "productive",
        "confidence": 0.8,
        "captured_at": "2026-12-22T12:00:00+00:00",
    }


def test_api_client_lists_screenshot_history_and_fetches_authenticated_thumbnail():
    client = ApiClient("http://localhost:8000/api/v1")
    client.set_access_token("test-token")
    history_response = Mock(ok=True, status_code=200, content=b'{"items":[]}')
    history_response.json.return_value = {"items": []}
    client._session.request = Mock(return_value=history_response)

    history = client.screenshot_history(
        page=2,
        page_size=8,
        label="productive",
        date="2026-12-22",
    )
    assert history == {"items": []}
    _, history_kwargs = client._session.request.call_args
    assert history_kwargs["params"] == {
        "page": 2,
        "page_size": 8,
        "label": "productive",
        "date": "2026-12-22",
    }
    assert history_kwargs["headers"]["Authorization"] == "Bearer test-token"

    image_response = Mock(ok=True, content=b"thumbnail")
    client._session.get = Mock(return_value=image_response)
    assert client.screenshot_image("screenshot-id") == b"thumbnail"
    image_args, image_kwargs = client._session.get.call_args
    assert image_args[0] == (
        "http://localhost:8000/api/v1/screenshots/screenshot-id/image"
    )
    assert image_kwargs["params"] == {"thumbnail": "true"}
    assert image_kwargs["headers"]["Authorization"] == "Bearer test-token"


def test_classifier_adapter_uses_model_and_visual_features():
    classifier = ActivityClassifier(
        predictor=lambda features: ActivityClassification(
            "media",
            0.75 if features["brightness"] > 0 else 0.5,
        )
    )
    result = classifier.classify(Image.new("RGB", (20, 10), color="white"))

    assert result == ActivityClassification("media", 0.75)
    assert extract_features(Image.new("RGB", (20, 10), color="white"))["width"] == 20


def test_dashboard_duration_formatting():
    assert format_duration(4500) == "1 hr 15 min"
    assert format_duration(900) == "15 min"
    assert format_duration(-1) == "0 min"


def test_screen_capture_uses_primary_monitor_without_real_capture(monkeypatch: pytest.MonkeyPatch):
    class FakeFrame:
        size = (1, 1)
        rgb = b"\x10\x20\x30"

    class FakeCapture:
        monitors = [{}, {"left": 0, "top": 0, "width": 1, "height": 1}]

        def __enter__(self):
            return self

        def __exit__(self, *_):
            return None

        def grab(self, monitor):
            assert monitor == self.monitors[1]
            return FakeFrame()

    monkeypatch.setattr("desktop.engine.screen_capture.mss", FakeCapture)
    image = ScreenCapture().capture()

    assert image.getpixel((0, 0)) == (16, 32, 48)


def test_tracking_rejects_unknown_labels(tmp_path: Path):
    api = FakeApiClient()
    storage = LocalStorage(tmp_path / "settings.json")
    service = TrackingService(api, storage)
    service.grant_tracking_consent()
    service.start()

    with pytest.raises(ValueError, match="label"):
        service.record_activity("unknown", 0.5)

    service.stop()


def test_tracking_worker_captures_and_uploads_with_selected_category(tmp_path: Path):
    api = FakeApiClient()
    storage = LocalStorage(tmp_path / "settings.json")
    service = TrackingService(api, storage)
    service.grant_tracking_consent()
    service.start("test-device")
    classifier = ActivityClassifier(
        lambda _features: ActivityClassification("media", 1.0)
    )
    captured_labels = []
    captured_three = Event()

    def on_activity(result, _activity):
        captured_labels.append(result.label)
        if len(captured_labels) >= 3:
            captured_three.set()

    worker = TrackingWorker(
        service,
        ScreenshotService(FakeScreenCapture()),
        classifier,
        interval_seconds=0.1,
        on_activity=on_activity,
    )

    worker.start()
    assert captured_three.wait(timeout=3)
    worker.stop(timeout=3)
    assert worker.is_running is False
    screenshot_count = sum(call[0] == "screenshot" for call in api.calls)
    assert screenshot_count >= 3
    assert captured_labels == ["media"] * screenshot_count
    assert [call[0] for call in api.calls] == (
        ["start"] + ["activity", "screenshot"] * screenshot_count + ["end"]
    )
    assert all(
        call[1]["label"] == "media"
        for call in api.calls
        if call[0] == "activity"
    )
    assert all(
        call[2].startswith(b"\x89PNG")
        for call in api.calls
        if call[0] == "screenshot"
    )
