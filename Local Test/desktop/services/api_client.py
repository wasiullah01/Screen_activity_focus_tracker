from __future__ import annotations

import os
from threading import RLock
from typing import Any

import requests


class ApiError(RuntimeError):
    def __init__(self, status_code: int, message: str):
        super().__init__(message)
        self.status_code = status_code


class ApiClient:
    def __init__(
        self,
        base_url: str | None = None,
        timeout: float = 15.0,
    ):
        self.base_url = (
            base_url or os.getenv("SCREEN_TRACKER_API_URL", "http://127.0.0.1:8000/api/v1")
        ).rstrip("/")
        self.timeout = timeout
        self._access_token: str | None = None
        self._session = requests.Session()
        # Protect the shared requests session and token when worker threads make calls.
        self._request_lock = RLock()

    def set_access_token(self, access_token: str | None) -> None:
        with self._request_lock:
            self._access_token = access_token

    def _request(self, method: str, path: str, **kwargs: Any) -> Any:
        headers = kwargs.pop("headers", {})
        with self._request_lock:
            if self._access_token:
                headers["Authorization"] = f"Bearer {self._access_token}"
            try:
                response = self._session.request(
                    method,
                    f"{self.base_url}/{path.lstrip('/')}",
                    headers=headers,
                    timeout=self.timeout,
                    **kwargs,
                )
            except requests.RequestException as exc:
                raise ApiError(0, f"Could not reach the API: {exc}") from exc
        if not response.ok:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            raise ApiError(response.status_code, str(detail))
        if response.status_code == 204 or not response.content:
            return None
        return response.json()

    def register(self, email: str, password: str, name: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/auth/register",
            json={"email": email, "password": password, "name": name},
        )

    def login(self, email: str, password: str) -> dict[str, Any]:
        return self._request(
            "POST",
            "/auth/login",
            json={"email": email, "password": password},
        )

    def current_user(self) -> dict[str, Any]:
        return self._request("GET", "/auth/me")

    def start_session(self, device_name: str | None = None) -> dict[str, Any]:
        return self._request("POST", "/sessions/start", json={"device_name": device_name})

    def end_session(self, session_id: str) -> dict[str, Any]:
        return self._request("PATCH", f"/sessions/{session_id}/end", json={})

    def create_activity(
        self,
        session_id: str,
        label: str,
        confidence: float,
        captured_at: str,
    ) -> dict[str, Any]:
        return self._request(
            "POST",
            "/activities",
            json={
                "session_id": session_id,
                "label": label,
                "confidence": confidence,
                "captured_at": captured_at,
            },
        )

    def upload_screenshot(
        self,
        activity_id: str,
        image_bytes: bytes,
        filename: str = "capture.png",
        media_type: str = "image/png",
    ) -> dict[str, Any]:
        # requests builds the multipart boundary for both the activity ID and image.
        return self._request(
            "POST",
            "/screenshots/upload",
            data={"activity_id": activity_id},
            files={"file": (filename, image_bytes, media_type)},
        )

    def screenshot_history(
        self,
        page: int = 1,
        page_size: int = 12,
        label: str | None = None,
        date: str | None = None,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"page": page, "page_size": page_size}
        if label is not None:
            params["label"] = label
        if date is not None:
            params["date"] = date
        return self._request("GET", "/screenshots", params=params)

    def screenshot_image(self, screenshot_id: str, thumbnail: bool = True) -> bytes:
        with self._request_lock:
            headers = {}
            if self._access_token:
                headers["Authorization"] = f"Bearer {self._access_token}"
            try:
                response = self._session.get(
                    f"{self.base_url}/screenshots/{screenshot_id}/image",
                    headers=headers,
                    params={"thumbnail": str(thumbnail).lower()},
                    timeout=self.timeout,
                )
            except requests.RequestException as exc:
                raise ApiError(0, f"Could not reach the API: {exc}") from exc
        if not response.ok:
            try:
                detail = response.json().get("detail", response.text)
            except ValueError:
                detail = response.text
            raise ApiError(response.status_code, str(detail))
        return response.content

    def daily_analytics(self, day: str) -> dict[str, Any]:
        return self._request("GET", "/analytics/daily", params={"date": day})

    def weekly_analytics(self, week_start: str) -> dict[str, Any]:
        return self._request("GET", "/analytics/weekly", params={"week_start": week_start})

    def close(self) -> None:
        with self._request_lock:
            self._session.close()
