import logging
import tkinter as tk
from tkinter import messagebox

from desktop.services.api_client import ApiClient
from desktop.services.auth_service import AuthService
from desktop.services.tracking_service import TrackingService
from desktop.storage.local_storage import LocalStorage
from desktop.ui.dashboard import DashboardPage
from desktop.ui.login import LoginPage


def main() -> None:
    logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
    root = tk.Tk()
    api_client = ApiClient()
    storage = LocalStorage()
    auth_service = AuthService(api_client, storage)
    tracking_service = TrackingService(api_client, storage)
    login_page: LoginPage | None = None
    dashboard: DashboardPage | None = None

    def close_application() -> None:
        try:
            if dashboard is not None:
                dashboard.stop_tracking()
            else:
                tracking_service.stop()
        except Exception as exc:
            # Keep the app open when a remote session may still need explicit cleanup.
            if tracking_service.session_id is not None:
                messagebox.showerror(
                    "Could not end focus session",
                    f"The focus session could not be ended: {exc}",
                    parent=root,
                )
                return
            logging.exception("Tracking stopped with an error while closing")
        root.destroy()

    def show_dashboard(user: dict) -> None:
        nonlocal dashboard, login_page
        if login_page is not None:
            login_page.destroy()
            login_page = None
        dashboard = DashboardPage(
            root,
            api_client,
            tracking_service,
            storage,
            user,
            on_logout=log_out,
        )
        dashboard.pack(fill="both", expand=True)
        root.protocol("WM_DELETE_WINDOW", close_application)

    def show_login() -> None:
        nonlocal login_page
        root.protocol("WM_DELETE_WINDOW", close_application)
        login_page = LoginPage(root, auth_service, on_login=show_dashboard)

    def log_out() -> None:
        nonlocal dashboard
        try:
            if dashboard is not None:
                dashboard.stop_tracking()
            else:
                tracking_service.stop()
            tracking_service.revoke_tracking_consent()
            auth_service.logout()
        except Exception as exc:
            if tracking_service.session_id is not None:
                messagebox.showerror("Could not log out", str(exc), parent=root)
                return
            logging.exception("Tracking stopped with an error during logout")
            tracking_service.revoke_tracking_consent()
            auth_service.logout()
        if dashboard is not None:
            dashboard.destroy()
            dashboard = None
        show_login()

    try:
        show_login()
        root.mainloop()
    finally:
        api_client.close()


if __name__ == "__main__":
    main()
