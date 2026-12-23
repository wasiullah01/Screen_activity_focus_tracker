from __future__ import annotations

from datetime import datetime, timezone

from desktop.services.api_client import ApiClient
from desktop.storage.local_storage import LocalStorage


class TrackingService:
    def __init__(self, api_client: ApiClient, storage: LocalStorage):
        self.api_client = api_client
        self.storage = storage
        self.session_id: str | None = None

    def grant_tracking_consent(self) -> None:
        self.storage.set("tracking_consent", True)

    def revoke_tracking_consent(self) -> None:
        if self.session_id is not None:
            self.stop()
        self.storage.set("tracking_consent", False)

    @property
    def tracking_consent(self) -> bool:
        return bool(self.storage.get("tracking_consent", False))

    def start(self, device_name: str | None = None) -> str:
        # Consent is checked again here so callers cannot bypass the UI confirmation.
        if not self.tracking_consent:
            raise PermissionError("Explicit tracking consent is required before screen capture.")
        if self.session_id is not None:
            raise RuntimeError("A tracking session is already active.")
        session = self.api_client.start_session(device_name=device_name)
        self.session_id = session["id"]
        return self.session_id

    def record_activity(
        self,
        label: str,
        confidence: float,
        screenshot: bytes | None = None,
    ) -> dict:
        # Recheck consent and session state for every sample, not only at session start.
        if not self.tracking_consent:
            raise PermissionError("Tracking consent has been revoked.")
        if self.session_id is None:
            raise RuntimeError("Start a tracking session before recording activity.")
        if label not in ("productive", "media", "gaming"):
            raise ValueError("label must be productive, media, or gaming.")
        if not 0 <= confidence <= 1:
            raise ValueError("confidence must be between 0 and 1.")
        captured_at = datetime.now(timezone.utc).isoformat()
        activity = self.api_client.create_activity(
            session_id=self.session_id,
            label=label,
            confidence=confidence,
            captured_at=captured_at,
        )
        if screenshot is not None:
            self.api_client.upload_screenshot(activity["id"], screenshot)
        return activity

    def stop(self) -> dict | None:
        if self.session_id is None:
            return None
        session_id = self.session_id
        result = self.api_client.end_session(session_id)
        self.session_id = None
        return result
