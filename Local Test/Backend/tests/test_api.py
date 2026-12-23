import os
import tempfile
from datetime import date, datetime, time, timedelta, timezone
from io import BytesIO
from pathlib import Path

os.environ["DATABASE_URL"] = "sqlite://"

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker
from sqlalchemy.pool import StaticPool
from PIL import Image

from app.api.v1 import profiles, screenshots, users as admin_api
from app.core import config
from app.database.base import Base
from app.database.connection import get_db
from app.main import app
from app.models.daily_stats import DailyStats
from app.models.screenshot import Screenshot
from app.models.session import TrackingSession
from app.models.user import Role, User
from app.services import profile_picture_service, screenshot_service


test_engine = create_engine(
    "sqlite://",
    connect_args={"check_same_thread": False},
    poolclass=StaticPool,
)
TestSessionLocal = sessionmaker(bind=test_engine, autoflush=False, autocommit=False)


@pytest.fixture
def client(monkeypatch: pytest.MonkeyPatch):
    Base.metadata.create_all(bind=test_engine)
    upload_dir = tempfile.TemporaryDirectory()
    temp_upload_dir = Path(upload_dir.name)
    monkeypatch.setattr(config, "UPLOAD_DIR", temp_upload_dir)
    monkeypatch.setattr(screenshot_service, "UPLOAD_DIR", temp_upload_dir)
    monkeypatch.setattr(screenshots, "UPLOAD_DIR", temp_upload_dir)
    monkeypatch.setattr(profile_picture_service, "UPLOAD_DIR", temp_upload_dir)
    monkeypatch.setattr(profiles, "UPLOAD_DIR", temp_upload_dir)
    monkeypatch.setattr(admin_api, "UPLOAD_DIR", temp_upload_dir)

    def override_get_db():
        db = TestSessionLocal()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=test_engine)
    upload_dir.cleanup()


def register(
    client: TestClient,
    email: str = "tracker@example.com",
) -> tuple[str, dict]:
    response = client.post(
        "/api/v1/auth/register",
        json={"email": email, "password": "long-test-password", "name": "Tracker"},
    )
    assert response.status_code == 201
    payload = response.json()
    return payload["access_token"], payload["user"]


def add_screenshot(
    client: TestClient,
    auth: dict[str, str],
    session_id: str,
    label: str,
    captured_at: datetime,
) -> dict:
    activity_response = client.post(
        "/api/v1/activities",
        headers=auth,
        json={
            "session_id": session_id,
            "label": label,
            "confidence": 0.9,
            "captured_at": captured_at.isoformat(),
        },
    )
    assert activity_response.status_code == 201
    image = BytesIO()
    Image.new("RGB", (16, 12), color="#375577").save(image, format="PNG")
    screenshot_response = client.post(
        "/api/v1/screenshots/upload",
        headers=auth,
        data={"activity_id": activity_response.json()["id"]},
        files={"file": ("capture.png", image.getvalue(), "image/png")},
    )
    assert screenshot_response.status_code == 201
    return screenshot_response.json()


def test_auth_session_activity_screenshot_and_analytics(client: TestClient):
    token, user = register(client)
    auth = {"Authorization": f"Bearer {token}"}
    assert client.get("/api/v1/auth/me", headers=auth).json()["id"] == user["id"]
    login_response = client.post(
        "/api/v1/auth/login",
        json={"email": "tracker@example.com", "password": "long-test-password"},
    )
    assert login_response.status_code == 200
    assert login_response.json()["user"]["id"] == user["id"]
    assert login_response.json()["user"]["profile_picture_url"] is None

    session_response = client.post(
        "/api/v1/sessions/start",
        headers=auth,
        json={"device_name": "workstation"},
    )
    assert session_response.status_code == 201
    session = session_response.json()

    activity_response = client.post(
        "/api/v1/activities",
        headers=auth,
        json={
            "session_id": session["id"],
            "label": "productive",
            "confidence": 0.95,
            "captured_at": session["started_at"],
        },
    )
    assert activity_response.status_code == 201
    activity = activity_response.json()

    screenshot_response = client.post(
        "/api/v1/screenshots/upload",
        headers=auth,
        data={"activity_id": activity["id"]},
        files={"file": ("capture.png", b"\x89PNG\r\n\x1a\nimage data", "image/png")},
    )
    assert screenshot_response.status_code == 201
    assert screenshot_response.json()["activity_id"] == activity["id"]
    duplicate_screenshot = client.post(
        "/api/v1/screenshots/upload",
        headers=auth,
        data={"activity_id": activity["id"]},
        files={"file": ("capture.png", b"\x89PNG\r\n\x1a\nimage data", "image/png")},
    )
    assert duplicate_screenshot.status_code == 409

    with TestSessionLocal() as db:
        db.add(
            DailyStats(
                user_id=user["id"],
                date=date.fromisoformat(session["started_at"][:10]),
                productive_sec=120,
                media_sec=30,
                gaming_sec=0,
            )
        )
        db.commit()
    daily = client.get(
        f"/api/v1/analytics/daily?date={session['started_at'][:10]}",
        headers=auth,
    )
    assert daily.status_code == 200
    assert daily.json()["productive_sec"] == 120


def test_private_routes_reject_missing_authentication(client: TestClient):
    me_response = client.get("/api/v1/auth/me")
    admin_response = client.get("/api/v1/admin/users")
    assert me_response.status_code == 401
    assert admin_response.status_code == 401

    token, _ = register(client)
    admin_response = client.get(
        "/api/v1/admin/users",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert admin_response.status_code == 403


def test_admin_can_review_all_users_activities_and_screenshots(client: TestClient):
    admin_token, admin_user = register(client, "admin@example.com")
    user_token, regular_user = register(client, "regular@example.com")
    admin_auth = {"Authorization": f"Bearer {admin_token}"}
    user_auth = {"Authorization": f"Bearer {user_token}"}
    assert regular_user["role"] == "user"

    with TestSessionLocal() as db:
        db.get(User, admin_user["id"]).role = Role.ADMIN
        db.commit()

    admin_session = client.post(
        "/api/v1/sessions/start",
        headers=admin_auth,
        json={"device_name": "admin-device"},
    ).json()
    regular_session = client.post(
        "/api/v1/sessions/start",
        headers=user_auth,
        json={"device_name": "user-device"},
    ).json()
    admin_activity = add_screenshot(
        client,
        admin_auth,
        admin_session["id"],
        "productive",
        datetime.fromisoformat(admin_session["started_at"]),
    )
    regular_activity = add_screenshot(
        client,
        user_auth,
        regular_session["id"],
        "media",
        datetime.fromisoformat(regular_session["started_at"]),
    )

    assert client.get("/api/v1/admin/activities", headers=user_auth).status_code == 403
    admin_activities = client.get("/api/v1/admin/activities", headers=admin_auth)
    assert admin_activities.status_code == 200
    assert admin_activities.json()["total"] == 2
    assert {item["user_id"] for item in admin_activities.json()["items"]} == {
        admin_user["id"],
        regular_user["id"],
    }

    own_history = client.get("/api/v1/screenshots", headers=user_auth)
    assert own_history.status_code == 200
    assert own_history.json()["total"] == 1
    assert own_history.json()["items"][0]["activity_id"] == regular_activity["activity_id"]

    admin_image = client.get(
        f"/api/v1/admin/activities/{regular_activity['activity_id']}/image?thumbnail=true",
        headers=admin_auth,
    )
    forbidden_image = client.get(
        f"/api/v1/admin/activities/{admin_activity['activity_id']}/image",
        headers=user_auth,
    )
    assert admin_image.status_code == 200
    assert admin_image.headers["content-type"] == "image/jpeg"
    assert forbidden_image.status_code == 403

    listed_users = client.get("/api/v1/admin/users?search=regular", headers=admin_auth)
    assert listed_users.status_code == 200
    assert listed_users.json()["total"] == 1
    assert listed_users.json()["items"][0]["id"] == regular_user["id"]


def test_admin_dashboard_reports_sessions_confidence_export_and_user_status(client: TestClient):
    admin_token, admin = register(client, "dashboard-admin@example.com")
    member_token, member = register(client, "dashboard-member@example.com")
    admin_auth = {"Authorization": f"Bearer {admin_token}"}
    with TestSessionLocal() as db:
        db.get(User, admin["id"]).role = Role.ADMIN
        db.commit()
    member_auth = {"Authorization": f"Bearer {member_token}"}
    assert client.get("/api/v1/admin/overview", headers=member_auth).status_code == 403
    assert client.get("/api/v1/admin/sessions", headers=member_auth).status_code == 403
    assert client.get("/api/v1/admin/activities/export", headers=member_auth).status_code == 403

    session = client.post(
        "/api/v1/sessions/start",
        headers=admin_auth,
        json={"device_name": "dashboard-test"},
    ).json()
    started_at = datetime.fromisoformat(session["started_at"])
    add_screenshot(client, admin_auth, session["id"], "productive", started_at)
    add_screenshot(
        client,
        admin_auth,
        session["id"],
        "productive",
        started_at + timedelta(seconds=70),
    )
    date_filter = started_at.date().isoformat()

    overview = client.get(
        f"/api/v1/admin/overview?date={date_filter}",
        headers=admin_auth,
    )
    assert overview.status_code == 200
    data = overview.json()
    assert data["user_count"] == 2
    assert data["active_user_count"] == 2
    assert data["active_session_count"] == 1
    assert data["session_count"] == 1
    assert data["activity_count"] == 2
    assert data["category_counts"]["productive"] == 2
    assert data["category_seconds"]["productive"] >= 60
    assert data["average_confidence"] == pytest.approx(0.9)
    assert data["average_confidence_by_label"]["productive"] == pytest.approx(0.9)

    sessions = client.get("/api/v1/admin/sessions", headers=admin_auth)
    assert sessions.status_code == 200
    assert sessions.json()["total"] == 1
    assert sessions.json()["items"][0]["activity_count"] == 2

    report = client.get(
        f"/api/v1/admin/activities/export?date={date_filter}&label=productive",
        headers=admin_auth,
    )
    assert report.status_code == 200
    assert report.headers["content-type"].startswith("text/csv")
    assert report.text.count("productive") == 2

    client.post(
        "/api/v1/sessions/start",
        headers=member_auth,
        json={"device_name": "disable-test"},
    ).json()
    update = client.patch(
        f"/api/v1/admin/users/{member['id']}",
        headers=admin_auth,
        json={"role": "admin"},
    )
    assert update.status_code == 200
    assert update.json()["role"] == "admin"

    disable = client.patch(
        f"/api/v1/admin/users/{member['id']}",
        headers=admin_auth,
        json={"is_active": False},
    )
    assert disable.status_code == 200
    assert disable.json()["is_active"] is False
    active_sessions = client.get(
        "/api/v1/admin/sessions?active_only=true",
        headers=admin_auth,
    )
    assert active_sessions.status_code == 200
    assert active_sessions.json()["total"] == 1
    assert all(item["user_id"] != member["id"] for item in active_sessions.json()["items"])
    assert client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {member_token}"},
    ).status_code == 403
    assert client.post(
        "/api/v1/auth/login",
        json={"email": "dashboard-member@example.com", "password": "long-test-password"},
    ).status_code == 403


def test_admin_dashboard_prevents_self_demotion_or_disable(client: TestClient):
    token, admin = register(client, "last-admin@example.com")
    auth = {"Authorization": f"Bearer {token}"}
    with TestSessionLocal() as db:
        db.get(User, admin["id"]).role = Role.ADMIN
        db.commit()

    self_disable = client.patch(
        f"/api/v1/admin/users/{admin['id']}",
        headers=auth,
        json={"is_active": False},
    )
    self_demote = client.patch(
        f"/api/v1/admin/users/{admin['id']}",
        headers=auth,
        json={"role": "user"},
    )
    assert self_disable.status_code == 409
    assert self_demote.status_code == 409


def test_profile_picture_upload_is_owner_scoped_and_removable(client: TestClient):
    owner_token, owner = register(client, "picture-owner@example.com")
    admin_token, admin = register(client, "picture-admin@example.com")
    other_token, _ = register(client, "picture-other@example.com")
    owner_auth = {"Authorization": f"Bearer {owner_token}"}
    admin_auth = {"Authorization": f"Bearer {admin_token}"}
    other_auth = {"Authorization": f"Bearer {other_token}"}
    with TestSessionLocal() as db:
        db.get(User, admin["id"]).role = Role.ADMIN
        db.commit()

    image = BytesIO()
    Image.new("RGB", (24, 24), color="#496988").save(image, format="PNG")
    image_contents = image.getvalue()
    uploaded = client.post(
        "/api/v1/users/me/profile-picture",
        headers=owner_auth,
        files={"file": ("profile.png", image_contents, "image/png")},
    )
    assert uploaded.status_code == 200
    assert uploaded.json()["profile_picture_url"] == f"/api/v1/users/{owner['id']}/profile-picture"

    own_picture = client.get(uploaded.json()["profile_picture_url"], headers=owner_auth)
    private_picture = client.get(uploaded.json()["profile_picture_url"], headers=admin_auth)
    forbidden_picture = client.get(uploaded.json()["profile_picture_url"], headers=other_auth)
    assert own_picture.status_code == 200
    assert own_picture.headers["content-type"] == "image/png"
    assert private_picture.status_code == 200
    assert forbidden_picture.status_code == 404

    invalid_upload = client.post(
        "/api/v1/users/me/profile-picture",
        headers=owner_auth,
        files={"file": ("fake.png", b"not an image", "image/png")},
    )
    assert invalid_upload.status_code == 415

    removed = client.delete("/api/v1/users/me/profile-picture", headers=owner_auth)
    assert removed.status_code == 200
    assert removed.json()["profile_picture_url"] is None
    assert client.get(uploaded.json()["profile_picture_url"], headers=owner_auth).status_code == 404


def test_activity_samples_accumulate_daily_stats_until_session_end(client: TestClient):
    token, _ = register(client)
    auth = {"Authorization": f"Bearer {token}"}
    session_response = client.post(
        "/api/v1/sessions/start",
        headers=auth,
        json={"device_name": "desktop"},
    )
    assert session_response.status_code == 201
    session = session_response.json()
    started_at = datetime.fromisoformat(session["started_at"])
    midnight = datetime.combine(
        started_at.date() + timedelta(days=1),
        time.min,
        tzinfo=timezone.utc,
    )
    first_sample = midnight - timedelta(minutes=2)
    second_sample = first_sample + timedelta(minutes=10)
    third_sample = second_sample + timedelta(minutes=2)
    ended_at = third_sample + timedelta(seconds=60)

    for label, captured_at in (
        ("productive", first_sample),
        ("media", second_sample),
        ("gaming", third_sample),
    ):
        response = client.post(
            "/api/v1/activities",
            headers=auth,
            json={
                "session_id": session["id"],
                "label": label,
                "confidence": 1.0,
                "captured_at": captured_at.isoformat(),
            },
        )
        assert response.status_code == 201

    end_response = client.patch(
        f"/api/v1/sessions/{session['id']}/end",
        headers=auth,
        json={"ended_at": ended_at.isoformat()},
    )
    assert end_response.status_code == 200

    daily_totals = {}
    for stat_date in {first_sample.date(), second_sample.date(), third_sample.date()}:
        analytics = client.get(
            f"/api/v1/analytics/daily?date={stat_date.isoformat()}",
            headers=auth,
        )
        assert analytics.status_code == 200
        daily_totals[stat_date] = analytics.json()
    assert daily_totals[first_sample.date()]["productive_sec"] == 120
    assert daily_totals[second_sample.date()]["productive_sec"] == 180
    assert daily_totals[second_sample.date()]["media_sec"] == 120
    assert daily_totals[third_sample.date()]["gaming_sec"] == 60


def test_screenshot_history_filters_paginates_and_serves_owned_images(client: TestClient):
    token, _ = register(client, "history@example.com")
    other_token, _ = register(client, "other@example.com")
    auth = {"Authorization": f"Bearer {token}"}
    other_auth = {"Authorization": f"Bearer {other_token}"}
    session = client.post(
        "/api/v1/sessions/start",
        headers=auth,
        json={"device_name": "history-test"},
    ).json()
    other_session = client.post(
        "/api/v1/sessions/start",
        headers=other_auth,
        json={"device_name": "other-test"},
    ).json()

    today = datetime.now(timezone.utc).date()
    today_at_noon = datetime.combine(today, time(hour=12), tzinfo=timezone.utc)
    with TestSessionLocal() as db:
        for session_id in (session["id"], other_session["id"]):
            db.get(TrackingSession, session_id).started_at = today_at_noon - timedelta(minutes=1)
        db.commit()
    productive = add_screenshot(
        client,
        auth,
        session["id"],
        "productive",
        today_at_noon,
    )
    media = add_screenshot(
        client,
        auth,
        session["id"],
        "media",
        today_at_noon + timedelta(minutes=1),
    )
    gaming = add_screenshot(
        client,
        auth,
        session["id"],
        "gaming",
        today_at_noon + timedelta(minutes=2),
    )
    add_screenshot(client, other_auth, other_session["id"], "productive", today_at_noon)

    assert client.get("/api/v1/screenshots").status_code == 401
    filtered = client.get(
        f"/api/v1/screenshots?label=productive&date={today.isoformat()}",
        headers=auth,
    )
    assert filtered.status_code == 200
    assert filtered.json()["total"] == 1
    assert filtered.json()["items"][0]["id"] == productive["id"]

    page_one = client.get(
        "/api/v1/screenshots?page=1&page_size=1",
        headers=auth,
    ).json()
    page_two = client.get(
        "/api/v1/screenshots?page=2&page_size=1",
        headers=auth,
    ).json()
    assert page_one["total"] == 3
    assert len(page_one["items"]) == len(page_two["items"]) == 1
    assert page_one["items"][0]["id"] != page_two["items"][0]["id"]
    assert {
        page_one["items"][0]["id"],
        page_two["items"][0]["id"],
    }.issubset({productive["id"], media["id"], gaming["id"]})

    original = client.get(
        f"/api/v1/screenshots/{productive['id']}/image",
        headers=auth,
    )
    thumbnail = client.get(
        f"/api/v1/screenshots/{productive['id']}/image?thumbnail=true",
        headers=auth,
    )
    forbidden = client.get(
        f"/api/v1/screenshots/{productive['id']}/image",
        headers=other_auth,
    )
    assert original.status_code == 200
    assert original.headers["content-type"] == "image/png"
    assert thumbnail.status_code == 200
    assert thumbnail.headers["content-type"] == "image/jpeg"
    assert forbidden.status_code == 404

    with TestSessionLocal() as db:
        db.get(Screenshot, productive["id"]).file_path = "missing.png"
        db.commit()
    missing = client.get(
        f"/api/v1/screenshots/{productive['id']}/image",
        headers=auth,
    )
    assert missing.status_code == 404

    with TestSessionLocal() as db:
        db.get(Screenshot, productive["id"]).file_path = "..\\outside.png"
        db.commit()
    traversal = client.get(
        f"/api/v1/screenshots/{productive['id']}/image",
        headers=auth,
    )
    assert traversal.status_code == 404

    with TestSessionLocal() as db:
        db.get(Screenshot, productive["id"]).file_path = productive["file_path"]
        db.commit()
    (config.UPLOAD_DIR / productive["file_path"]).write_bytes(b"not an image")
    invalid_thumbnail = client.get(
        f"/api/v1/screenshots/{productive['id']}/image?thumbnail=true",
        headers=auth,
    )
    assert invalid_thumbnail.status_code == 415
