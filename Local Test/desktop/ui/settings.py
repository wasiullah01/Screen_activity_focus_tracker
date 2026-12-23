from __future__ import annotations

import math
import tkinter as tk
from tkinter import messagebox
from typing import Any, Callable

from desktop.services.tracking_service import TrackingService
from desktop.storage.local_storage import LocalStorage
from desktop.workers.tracking_worker import CAPTURE_INTERVAL_SECONDS


_BACKGROUND = "#222427"
_CARD = "#2b2d31"
_TEXT = "#f0f3f5"
_MUTED = "#a7b0b8"
_ACCENT = "#7772f2"


class SettingsPage(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        user: dict[str, Any],
        storage: LocalStorage,
        tracking_service: TrackingService,
        daily_target_hours: float,
        on_back: Callable[[], None],
        on_target_changed: Callable[[float], None],
        on_logout: Callable[[], None],
    ):
        super().__init__(master, bg=_BACKGROUND)
        self.user = user
        self.storage = storage
        self.tracking_service = tracking_service
        self.daily_target_hours = daily_target_hours
        self.on_back = on_back
        self.on_target_changed = on_target_changed
        self.on_logout = on_logout
        self.target_value = tk.StringVar(value=f"{daily_target_hours:g}")
        self._build()
        self._update_consent_status()

    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(2, weight=1)

        top = tk.Frame(self, bg=_BACKGROUND)
        top.grid(row=0, column=0, sticky="ew", padx=26, pady=(20, 8))
        tk.Button(
            top,
            text="‹  Back to dashboard",
            command=self.on_back,
            bg=_BACKGROUND,
            fg=_MUTED,
            activebackground=_BACKGROUND,
            activeforeground=_TEXT,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 9),
        ).pack(side="left")
        tk.Button(
            top,
            text="Log out",
            command=self.on_logout,
            bg=_BACKGROUND,
            fg=_MUTED,
            activebackground=_BACKGROUND,
            activeforeground=_TEXT,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 9),
        ).pack(side="right")

        heading = tk.Frame(self, bg=_BACKGROUND)
        heading.grid(row=1, column=0, sticky="ew", padx=26, pady=(7, 18))
        tk.Label(
            heading,
            text="Settings",
            bg=_BACKGROUND,
            fg=_TEXT,
            font=("Segoe UI Semibold", 23),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            heading,
            text="Personalize your daily goal and review your tracking privacy.",
            bg=_BACKGROUND,
            fg=_MUTED,
            font=("Segoe UI", 10),
            anchor="w",
        ).pack(fill="x", pady=(5, 0))

        cards = tk.Frame(self, bg=_BACKGROUND)
        cards.grid(row=2, column=0, sticky="new", padx=26, pady=(0, 24))
        cards.grid_columnconfigure(0, weight=1)

        self._build_account_card(cards)
        self._build_goal_card(cards)
        self._build_privacy_card(cards)

    def _build_account_card(self, master: tk.Misc) -> None:
        card = self._card(master, "Account")
        name = self.user.get("name") or "Screen Tracker user"
        email = self.user.get("email") or "No email available"
        tk.Label(
            card,
            text=name,
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI Semibold", 12),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            card,
            text=email,
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(fill="x", pady=(3, 0))

    def _build_goal_card(self, master: tk.Misc) -> None:
        card = self._card(master, "Daily focus goal")
        tk.Label(
            card,
            text="Choose how much focused time you want to aim for each day.",
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(fill="x", pady=(0, 12))

        controls = tk.Frame(card, bg=_CARD)
        controls.pack(anchor="w")
        self.target_spinbox = tk.Spinbox(
            controls,
            from_=1,
            to=16,
            increment=0.5,
            format="%.1f",
            textvariable=self.target_value,
            width=7,
            bg="#202226",
            fg=_TEXT,
            buttonbackground="#383a40",
            insertbackground=_TEXT,
            relief="flat",
            font=("Segoe UI", 10),
        )
        self.target_spinbox.pack(side="left", ipady=6)
        tk.Label(
            controls,
            text="hours per day",
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI", 9),
        ).pack(side="left", padx=9)
        tk.Button(
            controls,
            text="Save goal",
            command=self._save_goal,
            bg=_ACCENT,
            fg="white",
            activebackground="#625de0",
            activeforeground="white",
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI Semibold", 9),
            padx=14,
            pady=7,
        ).pack(side="left", padx=(9, 0))
        self.goal_status = tk.Label(
            card,
            text="Use 1 to 16 hours in half-hour steps.",
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 8),
            anchor="w",
        )
        self.goal_status.pack(fill="x", pady=(8, 0))

    def _build_privacy_card(self, master: tk.Misc) -> None:
        card = self._card(master, "Tracking & privacy")
        self.consent_status = tk.Label(
            card,
            text="",
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI Semibold", 10),
            anchor="w",
        )
        self.consent_status.pack(fill="x")
        self.consent_detail = tk.Label(
            card,
            text=(
                "Screenshots are captured only during an active focus session: "
                f"one at the start, then every {int(CAPTURE_INTERVAL_SECONDS)} seconds. "
                "They are uploaded to "
                "your account and are visible in Screenshot History. You can stop "
                "a session at any time."
            ),
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=760,
        )
        self.consent_detail.pack(fill="x", pady=(6, 10))
        self.revoke_button = tk.Button(
            card,
            text="Forget saved consent",
            command=self._revoke_consent,
            bg="#383a40",
            fg=_TEXT,
            activebackground="#464950",
            activeforeground=_TEXT,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 9),
            padx=11,
            pady=6,
        )
        self.revoke_button.pack(anchor="w")

    def _save_goal(self) -> None:
        try:
            hours = float(self.target_value.get())
        except ValueError:
            self.goal_status.configure(
                text="Enter a number from 1 to 16.",
                fg="#f08c8c",
            )
            return
        if (
            not math.isfinite(hours)
            or not 1 <= hours <= 16
            or not math.isclose(hours * 2, round(hours * 2))
        ):
            self.goal_status.configure(
                text="Choose between 1 and 16 hours in half-hour steps.",
                fg="#f08c8c",
            )
            return
        try:
            self.storage.set("daily_target_hours", hours)
        except (OSError, ValueError) as exc:
            self.goal_status.configure(
                text=f"Could not save the goal: {exc}",
                fg="#f08c8c",
            )
            return
        self.daily_target_hours = hours
        self.on_target_changed(hours)
        self.goal_status.configure(text="Daily goal saved.", fg="#71d7a5")

    def _revoke_consent(self) -> None:
        if self.tracking_service.session_id is not None:
            self._update_consent_status()
            return
        if not self.tracking_service.tracking_consent:
            self._update_consent_status()
            return
        if not messagebox.askyesno(
            "Forget saved consent?",
            "You will need to confirm tracking again before starting another focus session.",
            parent=self.winfo_toplevel(),
        ):
            return
        try:
            self.tracking_service.revoke_tracking_consent()
        except (OSError, ValueError) as exc:
            self.consent_status.configure(
                text=f"Could not update consent: {exc}",
                fg="#f08c8c",
            )
            return
        self._update_consent_status()

    def _update_consent_status(self) -> None:
        consent_saved = self.tracking_service.tracking_consent
        active = self.tracking_service.session_id is not None
        if active:
            text, color = "Tracking is active", "#71d7a5"
            self.revoke_button.configure(state="disabled")
            self.consent_detail.configure(
                text=(
                    "A focus session is currently recording. End it from the dashboard "
                    "before changing saved consent."
                )
            )
        elif consent_saved:
            text, color = "Saved consent is on", "#71d7a5"
            self.revoke_button.configure(state="normal")
            self.consent_detail.configure(
                text=(
                    "Screenshots are captured only during an active focus session: "
                    f"one at the start, then every {int(CAPTURE_INTERVAL_SECONDS)} seconds. "
                    "They are uploaded to "
                    "your account and are visible in Screenshot History. You can stop "
                    "a session at any time."
                )
            )
        else:
            text, color = "No tracking consent saved", _MUTED
            self.revoke_button.configure(state="disabled")
            self.consent_detail.configure(
                text=(
                    "Tracking stays off until you choose Start Focus and confirm. "
                    "After you confirm, screenshots are captured immediately and "
                    f"every {int(CAPTURE_INTERVAL_SECONDS)} seconds while that session is active."
                )
            )
        self.consent_status.configure(text=text, fg=color)

    @staticmethod
    def _card(master: tk.Misc, title: str) -> tk.Frame:
        card = tk.Frame(master, bg=_CARD, padx=16, pady=14)
        card.pack(fill="x", pady=(0, 10))
        tk.Label(
            card,
            text=title,
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI Semibold", 11),
            anchor="w",
        ).pack(fill="x", pady=(0, 9))
        return card
