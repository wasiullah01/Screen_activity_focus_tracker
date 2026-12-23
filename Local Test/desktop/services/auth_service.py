from __future__ import annotations

import keyring

from desktop.services.api_client import ApiClient
from desktop.storage.local_storage import LocalStorage


class AuthService:
    KEYRING_SERVICE = "screen-activity-tracker"
    KEYRING_USERNAME = "access-token"

    def __init__(self, api_client: ApiClient, storage: LocalStorage):
        self.api_client = api_client
        self.storage = storage
        self.restore_session()

    def restore_session(self) -> bool:
        # Keep the bearer token in the OS credential store rather than the settings JSON.
        token = keyring.get_password(self.KEYRING_SERVICE, self.KEYRING_USERNAME)
        self.api_client.set_access_token(token)
        return token is not None

    def login(self, email: str, password: str) -> dict:
        result = self.api_client.login(email, password)
        self._save_token(result["access_token"])
        self.storage.set("user", result["user"])
        return result["user"]

    def register(self, email: str, password: str, name: str) -> dict:
        result = self.api_client.register(email, password, name)
        self._save_token(result["access_token"])
        self.storage.set("user", result["user"])
        return result["user"]

    def current_user(self) -> dict:
        user = self.api_client.current_user()
        self.storage.set("user", user)
        return user

    def logout(self) -> None:
        if keyring.get_password(self.KEYRING_SERVICE, self.KEYRING_USERNAME) is not None:
            keyring.delete_password(self.KEYRING_SERVICE, self.KEYRING_USERNAME)
        self.api_client.set_access_token(None)
        self.storage.delete("user")

    def _save_token(self, token: str) -> None:
        keyring.set_password(self.KEYRING_SERVICE, self.KEYRING_USERNAME, token)
        self.api_client.set_access_token(token)
