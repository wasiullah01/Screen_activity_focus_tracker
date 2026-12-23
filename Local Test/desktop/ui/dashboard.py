from __future__ import annotations

from datetime import date, datetime, timedelta, timezone
from queue import Empty, Queue
import threading
import tkinter as tk
from tkinter import messagebox
from typing import Any, Callable

from desktop.services.api_client import ApiClient
from desktop.services.tracking_service import TrackingService
from desktop.engine.activity_classifier import ActivityClassification, ActivityClassifier
from desktop.services.screenshot_service import ScreenshotService
from desktop.storage.local_storage import LocalStorage
from desktop.ui.screenshot_history import ScreenshotHistoryPage
from desktop.ui.settings import SettingsPage
from desktop.workers.tracking_worker import CAPTURE_INTERVAL_SECONDS, TrackingWorker


_BACKGROUND = "#222427"
_SIDEBAR = "#181a1d"
_CARD = "#27292d"
_CARD_ALT = "#2d3034"
_TEXT = "#f0f3f5"
_MUTED = "#a7b0b8"
_CYAN = "#68dfee"
_BLUE = "#3f80f4"
_MINT = "#37e9c2"
_CATEGORY_COLORS = (_CYAN, _BLUE, _MINT)
_CATEGORIES = (
    ("Productive", "productive_sec"),
    ("Media", "media_sec"),
    ("Gaming", "gaming_sec"),
)
_ZERO_STATS = {key: 0 for _, key in _CATEGORIES}


def format_duration(seconds: int) -> str:
    minutes = max(0, seconds) // 60
    hours, remainder = divmod(minutes, 60)
    if hours:
        return f"{hours} hr {remainder} min"
    return f"{remainder} min"


class DashboardPage(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        api_client: ApiClient,
        tracking_service: TrackingService,
        storage: LocalStorage,
        user: dict[str, Any],
        on_logout: Callable[[], None],
    ):
        super().__init__(master, bg=_BACKGROUND)
        self.api_client = api_client
        self.tracking_service = tracking_service
        self.storage = storage
        self.user = user
        self.on_logout = on_logout
        self.selected_date = datetime.now(timezone.utc).date()
        self.period = "day"
        self.target_seconds = int(float(storage.get("daily_target_hours", 8)) * 3600)
        self.focus_started_at: datetime | None = None
        self.stats: dict[str, Any] = dict(_ZERO_STATS)
        self.days: list[dict[str, Any]] = []
        self._analytics_results: Queue[tuple[int, dict[str, Any] | None, str | None]] = Queue()
        # Worker threads report results through queues; Tk widgets are updated on the UI thread.
        self._tracking_updates: Queue[str] = Queue()
        self._analytics_pending: set[int] = set()
        self._session_results: Queue[tuple[str, str | None]] = Queue()
        self.tracking_worker: TrackingWorker | None = None
        self.active_category: str | None = None
        self.selected_category = tk.StringVar(value="Productive")
        self._session_lock = threading.Lock()
        self._request_number = 0
        self._refresh_after: str | None = None
        self._session_poll_after: str | None = None

        master.title("Screen Activity Tracker | Dashboard")
        master.geometry("1200x820")
        master.minsize(880, 650)
        self._build()
        self.history_page: ScreenshotHistoryPage | None = None
        self.settings_page: SettingsPage | None = None
        self._render_stats()
        self.refresh()
        self._update_focus_bar()

    def _build(self) -> None:
        self._build_sidebar()

        self.content = tk.Frame(self, bg=_BACKGROUND, padx=18, pady=14)
        self.content.pack(side="left", fill="both", expand=True)
        self.content.grid_columnconfigure(0, weight=1)
        self.content.grid_rowconfigure(3, weight=1)

        self._build_focus_bar()
        self._build_heading()
        self._build_metrics()
        self._build_charts()
        self._build_bottom_cards()

        self.notice = tk.Label(
            self.content,
            text="",
            bg=_BACKGROUND,
            fg="#f08c8c",
            anchor="w",
            font=("Segoe UI", 9),
        )
        self.notice.grid(row=5, column=0, sticky="ew", pady=(6, 0))

    def _build_sidebar(self) -> None:
        sidebar = tk.Frame(self, bg=_SIDEBAR, width=66)
        self.sidebar = sidebar
        sidebar.pack(side="left", fill="y")
        sidebar.pack_propagate(False)

        logo = tk.Canvas(sidebar, width=38, height=38, bg=_SIDEBAR, highlightthickness=0)
        logo.pack(pady=(14, 22))
        logo.create_polygon(
            5, 4, 18, 4, 11, 18, 0, 18,
            fill="#37d6d0",
            outline="",
        )
        logo.create_polygon(
            23, 4, 35, 4, 28, 18, 16, 18,
            fill="#52b9eb",
            outline="",
        )
        logo.create_polygon(
            11, 20, 25, 20, 18, 34, 4, 34,
            fill="#43bce6",
            outline="",
        )

        self._nav_buttons: list[tk.Button] = []
        for symbol, label in (
            ("⌂", "Overview"),
            ("◴", "Focus"),
            ("▦", "Reports"),
            ("▣", "Screenshots"),
        ):
            button = tk.Button(
                sidebar,
                text=symbol,
                command=lambda name=label: self._navigate(name),
                bg=_SIDEBAR,
                fg=_CYAN if label == "Overview" else _MUTED,
                activebackground=_CARD,
                activeforeground=_CYAN,
                relief="flat",
                borderwidth=0,
                cursor="hand2",
                font=("Segoe UI Symbol", 18),
                width=3,
                pady=7,
            )
            button.pack(pady=5)
            self._nav_buttons.append(button)

        tk.Frame(sidebar, bg=_SIDEBAR).pack(fill="both", expand=True)
        tk.Button(
            sidebar,
            text="⚙",
            command=lambda: self._navigate("Settings"),
            bg=_SIDEBAR,
            fg=_MUTED,
            activebackground=_CARD,
            activeforeground=_TEXT,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI Symbol", 15),
            width=3,
            pady=8,
        ).pack(pady=(0, 12))
        initials = (self.user.get("name") or self.user.get("email") or "U")[:1].upper()
        tk.Label(
            sidebar,
            text=initials,
            bg="#4e6a7d",
            fg="white",
            font=("Segoe UI Semibold", 10),
            width=2,
            height=1,
        ).pack(pady=(0, 18))

    def _build_focus_bar(self) -> None:
        bar = tk.Frame(self.content, bg="#292b2f", padx=12, pady=8)
        bar.grid(row=0, column=0, sticky="ew", pady=(0, 17))
        bar.grid_columnconfigure(3, weight=1)

        tk.Label(
            bar,
            text="⏻",
            bg="#35383c",
            fg=_TEXT,
            font=("Segoe UI Symbol", 14),
            width=3,
            pady=4,
        ).grid(row=0, column=0, padx=(0, 9))
        self.focus_indicator = tk.Canvas(bar, width=23, height=23, bg="#292b2f", highlightthickness=0)
        self.focus_indicator.grid(row=0, column=1, padx=(0, 7))
        self.focus_status = tk.Label(
            bar,
            text="Focus paused",
            bg="#292b2f",
            fg=_MUTED,
            font=("Segoe UI", 9),
        )
        self.focus_status.grid(row=0, column=2, sticky="w")
        self.focus_button = tk.Button(
            bar,
            text="Start Focus  ⌄",
            command=self._toggle_focus,
            bg="#35383c",
            fg=_TEXT,
            activebackground="#41454a",
            activeforeground="white",
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 9),
            padx=12,
            pady=7,
        )
        self.focus_button.grid(row=0, column=4, padx=(12, 0))

        self.category_menu = tk.OptionMenu(
            bar,
            self.selected_category,
            "Productive",
            "Media",
            "Gaming",
        )
        self.category_menu.configure(
            bg="#35383c",
            fg=_TEXT,
            activebackground="#41454a",
            activeforeground=_TEXT,
            highlightthickness=0,
            relief="flat",
            font=("Segoe UI", 9),
            padx=5,
            pady=3,
        )
        self.category_menu["menu"].configure(
            bg="#35383c",
            fg=_TEXT,
            activebackground="#3298d0",
        )
        self.category_menu.grid(row=0, column=3, sticky="e")

        account = tk.Frame(bar, bg="#35383c", padx=10, pady=5)
        account.grid(row=0, column=5, padx=(18, 0))
        tk.Label(
            account,
            text=self.user.get("name") or self.user.get("email") or "Account",
            bg="#35383c",
            fg=_TEXT,
            font=("Segoe UI", 9),
        ).pack(side="left", padx=(0, 9))
        tk.Button(
            account,
            text="Log out",
            command=self.on_logout,
            bg="#35383c",
            fg=_MUTED,
            activebackground="#41454a",
            activeforeground=_TEXT,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 8),
        ).pack(side="left")

    def _build_heading(self) -> None:
        row = tk.Frame(self.content, bg=_BACKGROUND)
        row.grid(row=1, column=0, sticky="ew", pady=(0, 14))
        row.grid_columnconfigure(0, weight=1)

        now = datetime.now()
        greeting = "Good morning" if now.hour < 12 else "Good afternoon" if now.hour < 18 else "Good evening"
        tk.Label(
            row,
            text=f"{greeting}, {self.user.get('name') or 'there'}",
            bg=_BACKGROUND,
            fg=_MUTED,
            font=("Segoe UI", 9),
            anchor="w",
        ).grid(row=0, column=0, sticky="w")
        self.date_heading = tk.Label(
            row,
            text="",
            bg=_BACKGROUND,
            fg=_TEXT,
            font=("Segoe UI Semibold", 21),
            anchor="w",
        )
        self.date_heading.grid(row=1, column=0, sticky="w", pady=(5, 0))

        periods = tk.Frame(row, bg="#303236", padx=3, pady=3)
        periods.grid(row=0, column=1, rowspan=2, sticky="e")
        self.period_buttons: dict[str, tk.Button] = {}
        for name in ("Day", "Week"):
            button = tk.Button(
                periods,
                text=name,
                command=lambda value=name.lower(): self._change_period(value),
                relief="flat",
                borderwidth=0,
                cursor="hand2",
                font=("Segoe UI", 9),
                padx=13,
                pady=6,
            )
            button.pack(side="left", padx=2)
            self.period_buttons[name.lower()] = button
        for name in ("Month", "Year"):
            tk.Label(
                periods,
                text=name,
                bg="#303236",
                fg="#777d83",
                font=("Segoe UI", 9),
                padx=11,
            ).pack(side="left")
        self._update_period_buttons()

        navigation = tk.Frame(row, bg=_BACKGROUND)
        navigation.grid(row=1, column=1, sticky="e", pady=(37, 0))
        tk.Button(
            navigation,
            text="‹",
            command=lambda: self._move_date(-1),
            bg="#303236",
            fg=_TEXT,
            activebackground="#42464b",
            activeforeground=_TEXT,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 14),
            width=3,
        ).pack(side="left", padx=3)
        tk.Button(
            navigation,
            text="Today",
            command=self._go_today,
            bg="#303236",
            fg=_TEXT,
            activebackground="#42464b",
            activeforeground=_TEXT,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 8),
            padx=8,
            pady=5,
        ).pack(side="left", padx=3)
        tk.Button(
            navigation,
            text="›",
            command=lambda: self._move_date(1),
            bg="#303236",
            fg=_TEXT,
            activebackground="#42464b",
            activeforeground=_TEXT,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 14),
            width=3,
        ).pack(side="left", padx=3)
        self._update_heading()

    def _build_metrics(self) -> None:
        row = tk.Frame(self.content, bg=_BACKGROUND)
        row.grid(row=2, column=0, sticky="ew", pady=(0, 13))
        for column in range(3):
            row.grid_columnconfigure(column, weight=1, uniform="metrics")

        self.work_value = self._metric_card(row, "Tracked Time", "0 min", "Across all categories", 0)
        self.target_value = self._metric_card(row, "Productive Goal", "0%", "of 8 hr target", 1, accent=True)
        self.focus_value = self._metric_card(row, "Focus Percent", "0%", "productive share", 2)

    def _metric_card(
        self,
        parent: tk.Widget,
        title: str,
        value: str,
        caption: str,
        column: int,
        accent: bool = False,
    ) -> tk.Label:
        bg = "#31e8c2" if accent else _CARD
        fg = "#11262a" if accent else _TEXT
        muted = "#245d5b" if accent else _MUTED
        card = tk.Frame(parent, bg=bg, padx=16, pady=13, height=105)
        card.grid(row=0, column=column, sticky="ew", padx=(0 if column == 0 else 7, 7 if column < 2 else 0))
        card.grid_propagate(False)
        tk.Label(
            card,
            text=title,
            bg=bg,
            fg=muted,
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(fill="x")
        value_label = tk.Label(
            card,
            text=value,
            bg=bg,
            fg=fg,
            font=("Segoe UI Semibold", 24),
            anchor="w",
        )
        value_label.pack(fill="x", pady=(6, 0))
        tk.Label(
            card,
            text=caption,
            bg=bg,
            fg=muted,
            font=("Segoe UI", 8),
            anchor="w",
        ).pack(fill="x")
        return value_label

    def _build_charts(self) -> None:
        row = tk.Frame(self.content, bg=_BACKGROUND)
        row.grid(row=3, column=0, sticky="nsew", pady=(0, 13))
        row.grid_columnconfigure(0, weight=2, uniform="charts")
        row.grid_columnconfigure(1, weight=1, uniform="charts")
        row.grid_rowconfigure(0, weight=1)

        breakdown = tk.Frame(row, bg=_CARD, padx=15, pady=12)
        breakdown.grid(row=0, column=0, sticky="nsew", padx=(0, 7))
        tk.Label(
            breakdown,
            text="Activity Breakdown",
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI Semibold", 12),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            breakdown,
            text="Time by activity category",
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 8),
            anchor="w",
        ).pack(fill="x", pady=(2, 8))
        self.chart_canvas = tk.Canvas(
            breakdown,
            bg=_CARD,
            height=190,
            highlightthickness=0,
        )
        self.chart_canvas.pack(fill="both", expand=True)
        self.chart_canvas.bind("<Configure>", lambda _event: self._draw_chart())

        summary = tk.Frame(row, bg=_CARD, padx=14, pady=12)
        summary.grid(row=0, column=1, sticky="nsew", padx=(7, 0))
        summary.grid_columnconfigure(0, weight=1)
        self.summary_title = tk.Label(
            summary,
            text="Daily Summary",
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI Semibold", 12),
            anchor="w",
        )
        self.summary_title.grid(row=0, column=0, sticky="ew")
        self.summary_period = tk.Label(
            summary,
            text="",
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 8),
            anchor="w",
        )
        self.summary_period.grid(row=1, column=0, sticky="ew", pady=(2, 0))
        self.donut = tk.Canvas(summary, bg=_CARD, height=180, highlightthickness=0)
        self.donut.grid(row=2, column=0, sticky="nsew", pady=(2, 0))
        self.donut.bind("<Configure>", lambda _event: self._draw_donut())
        self.legend = tk.Frame(summary, bg=_CARD)
        self.legend.grid(row=3, column=0, sticky="ew")

    def _build_bottom_cards(self) -> None:
        row = tk.Frame(self.content, bg=_BACKGROUND)
        row.grid(row=4, column=0, sticky="ew")
        for column in range(3):
            row.grid_columnconfigure(column, weight=1, uniform="bottom")

        self.category_card = self._bottom_card(row, "Categories", 0)
        self.goal_card = self._bottom_card(row, "Daily Goal", 1)
        self.session_card = self._bottom_card(row, "Focus Session", 2)

    def _bottom_card(self, parent: tk.Widget, title: str, column: int) -> tk.Frame:
        card = tk.Frame(parent, bg=_CARD, padx=13, pady=11, height=132)
        card.grid(
            row=0,
            column=column,
            sticky="nsew",
            padx=(0 if column == 0 else 7, 7 if column < 2 else 0),
        )
        card.grid_propagate(False)
        tk.Label(
            card,
            text=title,
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI Semibold", 10),
            anchor="w",
        ).pack(fill="x", pady=(0, 7))
        return card

    def refresh(self) -> None:
        self._request_number += 1
        request_number = self._request_number
        self._analytics_pending.add(request_number)
        selected_date = self.selected_date
        period = self.period
        self.notice.configure(text="Loading activity summary...", fg=_MUTED)
        self._render_stats()

        def fetch() -> None:
            try:
                if period == "day":
                    result = self.api_client.daily_analytics(selected_date.isoformat())
                else:
                    week_start = selected_date - timedelta(days=selected_date.weekday())
                    result = self.api_client.weekly_analytics(week_start.isoformat())
                self._analytics_results.put((request_number, result, None))
            except Exception as exc:
                self._analytics_results.put((request_number, None, str(exc)))

        threading.Thread(target=fetch, name="dashboard-analytics", daemon=True).start()
        if self._refresh_after is None:
            self._refresh_after = self.after(60, self._poll_analytics)

    def _poll_analytics(self) -> None:
        self._refresh_after = None
        latest: tuple[int, dict[str, Any] | None, str | None] | None = None
        results = []
        while True:
            try:
                result = self._analytics_results.get_nowait()
            except Empty:
                break
            self._analytics_pending.discard(result[0])
            results.append(result)
        if results:
            latest = max(results, key=lambda result: result[0])
        if latest is not None:
            request_number, result, error = latest
            # Ignore responses for an older date/period after the user has changed filters.
            if request_number == self._request_number:
                if error is not None:
                    self.notice.configure(text=f"Could not load analytics: {error}", fg="#f08c8c")
                elif result is not None:
                    self.stats = {key: int(result.get(key, 0)) for _, key in _CATEGORIES}
                    self.days = result.get("days", [])
                    self.notice.configure(text="", fg=_MUTED)
                    self._render_stats()
        if self.winfo_exists() and self._request_number in self._analytics_pending:
            self._refresh_after = self.after(60, self._poll_analytics)

    def _render_stats(self) -> None:
        total = sum(self.stats.get(key, 0) for _, key in _CATEGORIES)
        productive = self.stats.get("productive_sec", 0)
        target = self._period_target()
        goal_percent = round(productive / target * 100) if target else 0
        focus_percent = round(productive / total * 100) if total else 0
        self.work_value.configure(text=format_duration(total))
        self.target_value.configure(text=f"{goal_percent}%")
        self.focus_value.configure(text=f"{focus_percent}%")
        goal_caption = f"of {target // 3600} hr target"
        for child in self.target_value.master.winfo_children():
            if isinstance(child, tk.Label) and child.cget("text").endswith("target"):
                child.configure(text=goal_caption)
        self._update_heading()
        self._render_legend()
        self._render_bottom_cards()
        self._draw_chart()
        self._draw_donut()

    def _render_legend(self) -> None:
        for child in self.legend.winfo_children():
            child.destroy()
        for (name, key), color in zip(_CATEGORIES, _CATEGORY_COLORS):
            line = tk.Frame(self.legend, bg=_CARD)
            line.pack(fill="x", pady=2)
            tk.Label(line, text="●", bg=_CARD, fg=color, font=("Segoe UI", 9)).pack(side="left")
            tk.Label(
                line,
                text=name,
                bg=_CARD,
                fg=_TEXT,
                font=("Segoe UI", 8),
            ).pack(side="left", padx=(5, 0))
            tk.Label(
                line,
                text=format_duration(self.stats.get(key, 0)),
                bg=_CARD,
                fg=_TEXT,
                font=("Segoe UI Semibold", 8),
            ).pack(side="right")

    def _render_bottom_cards(self) -> None:
        for card in (self.category_card, self.goal_card, self.session_card):
            for child in card.winfo_children()[1:]:
                child.destroy()

        for (name, key), color in zip(_CATEGORIES, _CATEGORY_COLORS):
            value = self.stats.get(key, 0)
            row = tk.Frame(self.category_card, bg=_CARD)
            row.pack(fill="x", pady=2)
            tk.Label(row, text="●", bg=_CARD, fg=color, font=("Segoe UI", 8)).pack(side="left")
            tk.Label(row, text=name, bg=_CARD, fg=_TEXT, font=("Segoe UI", 8)).pack(side="left", padx=5)
            tk.Label(
                row,
                text=format_duration(value),
                bg=_CARD,
                fg=_MUTED,
                font=("Segoe UI", 8),
            ).pack(side="right")

        productive = self.stats.get("productive_sec", 0)
        target = self._period_target()
        progress = min(1.0, productive / target) if target else 0.0
        tk.Label(
            self.goal_card,
            text=f"{round(progress * 100)}% complete",
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI Semibold", 17),
            anchor="w",
        ).pack(fill="x", pady=(0, 7))
        progress_bar = tk.Canvas(self.goal_card, height=9, bg="#3a3d41", highlightthickness=0)
        progress_bar.pack(fill="x")
        def draw_progress(event: tk.Event) -> None:
            progress_bar.delete("all")
            if progress:
                progress_bar.create_rectangle(
                    0, 0, event.width * progress, event.height, fill=_MINT, outline=""
                )

        progress_bar.bind("<Configure>", draw_progress)
        tk.Label(
            self.goal_card,
            text=f"{format_duration(productive)} of {target // 3600} hr",
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 8),
            anchor="w",
        ).pack(fill="x", pady=(7, 0))

        active = self.tracking_service.session_id is not None
        session_message = (
            f"Capturing every {int(CAPTURE_INTERVAL_SECONDS)} seconds as {self.active_category}."
            if active and self.active_category
            else "Starts consent-based screenshot capture and category tracking."
        )
        tk.Label(
            self.session_card,
            text="Focus is active" if active else "No active focus session",
            bg=_CARD,
            fg=_MINT if active else _MUTED,
            font=("Segoe UI Semibold", 11),
            anchor="w",
        ).pack(fill="x", pady=(4, 4))
        tk.Label(
            self.session_card,
            text=session_message,
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 8),
            anchor="w",
            wraplength=210,
            justify="left",
        ).pack(fill="x")

    def _draw_chart(self) -> None:
        if not hasattr(self, "chart_canvas"):
            return
        canvas = self.chart_canvas
        canvas.delete("all")
        width = max(canvas.winfo_width(), 220)
        height = max(canvas.winfo_height(), 160)
        left, right = 12, width - 12

        if self.period == "week" and self.days:
            totals = [sum(int(day.get(key, 0)) for _, key in _CATEGORIES) for day in self.days]
            maximum = max(totals, default=0) or 1
            plot_top, plot_bottom = 15, height - 27
            slot = (right - left) / max(len(self.days), 1)
            bar_width = min(28, slot * 0.58)
            for index, day in enumerate(self.days):
                x0 = left + index * slot + (slot - bar_width) / 2
                y = plot_bottom
                total = totals[index]
                for (_, key), color in reversed(list(zip(_CATEGORIES, _CATEGORY_COLORS))):
                    value = int(day.get(key, 0))
                    segment_height = (plot_bottom - plot_top) * value / maximum
                    if segment_height > 0:
                        canvas.create_rectangle(
                            x0,
                            y - segment_height,
                            x0 + bar_width,
                            y,
                            fill=color,
                            outline="",
                        )
                        y -= segment_height
                day_value = date.fromisoformat(day["date"])
                canvas.create_text(
                    x0 + bar_width / 2,
                    height - 11,
                    text=day_value.strftime("%a"),
                    fill=_MUTED,
                    font=("Segoe UI", 8),
                )
            for fraction in (0.25, 0.5, 0.75, 1):
                y = plot_bottom - (plot_bottom - plot_top) * fraction
                canvas.create_line(left, y, right, y, fill="#393c40", dash=(2, 4))
            return

        total = sum(int(self.stats.get(key, 0)) for _, key in _CATEGORIES)
        canvas.create_text(
            left,
            22,
            text="TOTAL TRACKED",
            anchor="w",
            fill=_MUTED,
            font=("Segoe UI Semibold", 8),
        )
        canvas.create_text(
            right,
            22,
            text=format_duration(total),
            anchor="e",
            fill=_TEXT,
            font=("Segoe UI Semibold", 9),
        )
        bar_top, bar_bottom = 43, 73
        canvas.create_rectangle(left, bar_top, right, bar_bottom, fill="#393c40", outline="")
        if total:
            x = left
            for (_, key), color in zip(_CATEGORIES, _CATEGORY_COLORS):
                segment_width = (right - left) * int(self.stats.get(key, 0)) / total
                if segment_width > 0:
                    canvas.create_rectangle(
                        x,
                        bar_top,
                        x + segment_width,
                        bar_bottom,
                        fill=color,
                        outline="",
                    )
                    x += segment_width

        row_top = 98
        row_gap = max(25, (height - row_top - 10) // 3)
        for index, ((name, key), color) in enumerate(zip(_CATEGORIES, _CATEGORY_COLORS)):
            y = row_top + index * row_gap
            canvas.create_oval(left, y - 4, left + 8, y + 4, fill=color, outline="")
            canvas.create_text(
                left + 17,
                y,
                text=name,
                anchor="w",
                fill=_TEXT,
                font=("Segoe UI", 9),
            )
            canvas.create_text(
                right,
                y,
                text=format_duration(int(self.stats.get(key, 0))),
                anchor="e",
                fill=_TEXT,
                font=("Segoe UI Semibold", 9),
            )

    def _draw_donut(self) -> None:
        if not hasattr(self, "donut"):
            return
        canvas = self.donut
        canvas.delete("all")
        width = max(canvas.winfo_width(), 180)
        height = max(canvas.winfo_height(), 150)
        diameter = min(width - 20, height - 12, 166)
        x0 = (width - diameter) / 2
        y0 = (height - diameter) / 2
        x1, y1 = x0 + diameter, y0 + diameter
        total = sum(int(self.stats.get(key, 0)) for _, key in _CATEGORIES)
        canvas.create_oval(x0, y0, x1, y1, outline="#3a3d42", width=15)
        if total:
            angle = 90
            for (_, key), color in zip(_CATEGORIES, _CATEGORY_COLORS):
                extent = 360 * int(self.stats.get(key, 0)) / total
                if extent > 0:
                    canvas.create_arc(
                        x0,
                        y0,
                        x1,
                        y1,
                        start=angle,
                        extent=-extent,
                        style="arc",
                        outline=color,
                        width=15,
                    )
                    angle -= extent
        canvas.create_text(
            width / 2,
            height / 2 - 5,
            text=format_duration(total),
            fill=_TEXT,
            font=("Segoe UI Semibold", 13),
        )
        canvas.create_text(
            width / 2,
            height / 2 + 16,
            text="tracked",
            fill=_MUTED,
            font=("Segoe UI", 8),
        )

    def _update_heading(self) -> None:
        if not hasattr(self, "date_heading"):
            return
        if self.period == "week":
            week_start = self.selected_date - timedelta(days=self.selected_date.weekday())
            week_end = week_start + timedelta(days=6)
            self.date_heading.configure(
                text=f"{week_start.strftime('%d %b')} – {week_end.strftime('%d %b %Y')}"
            )
            if hasattr(self, "summary_title"):
                self.summary_title.configure(text="Weekly Summary")
            if hasattr(self, "summary_period"):
                self.summary_period.configure(text="Selected week")
        else:
            self.date_heading.configure(text=self.selected_date.strftime("%A, %d %B %Y"))
            if hasattr(self, "summary_title"):
                self.summary_title.configure(text="Daily Summary")
            if hasattr(self, "summary_period"):
                self.summary_period.configure(
                    text="Today"
                    if self.selected_date == datetime.now(timezone.utc).date()
                    else self.selected_date.strftime("%A")
                )

    def _period_target(self) -> int:
        return self.target_seconds * (5 if self.period == "week" else 1)

    def _update_period_buttons(self) -> None:
        for name, button in self.period_buttons.items():
            active = name.lower() == self.period
            button.configure(
                bg="#f2f4f5" if active else "#303236",
                fg="#202225" if active else _TEXT,
                activebackground="#f2f4f5" if active else "#303236",
                activeforeground="#202225" if active else _TEXT,
            )

    def _change_period(self, period: str) -> None:
        if period not in ("day", "week"):
            return
        self.period = period
        self._update_period_buttons()
        self._update_heading()
        self.refresh()

    def _move_date(self, direction: int) -> None:
        self.selected_date += timedelta(days=direction * (7 if self.period == "week" else 1))
        self._update_heading()
        self.refresh()

    def _go_today(self) -> None:
        self.selected_date = datetime.now(timezone.utc).date()
        self._update_heading()
        self.refresh()

    def _toggle_focus(self) -> None:
        if self.tracking_service.session_id is not None:
            self.focus_button.configure(text="Ending...", state="disabled")
            threading.Thread(
                target=self._end_session,
                name="dashboard-end-session",
                daemon=True,
            ).start()
            self._poll_session_result()
            return

        category = self.selected_category.get().lower()
        accepted = messagebox.askyesno(
            "Start focus session",
            "Start screen tracking?\n\n"
            f"The app will capture and upload a screenshot immediately, then every "
            f"{int(CAPTURE_INTERVAL_SECONDS)} seconds, "
            f"labeled as {category}. Change the category by ending this session "
            "and starting another. You can stop tracking at any time.",
            parent=self.winfo_toplevel(),
        )
        if not accepted:
            return
        try:
            self.tracking_service.grant_tracking_consent()
        except Exception as exc:
            self.notice.configure(text=f"Could not save tracking consent: {exc}", fg="#f08c8c")
            return
        self.focus_button.configure(text="Starting...", state="disabled")
        self.category_menu.configure(state="disabled")
        threading.Thread(
            target=self._start_session,
            args=(category,),
            name="dashboard-start-session",
            daemon=True,
        ).start()
        self._poll_session_result()

    def _start_session(self, category: str) -> None:
        with self._session_lock:
            try:
                self.tracking_service.start(device_name="Desktop")
                # This legacy Tk UI labels samples with the user's selected category;
                # automatic model prediction is handled by the Electron app.
                classifier = ActivityClassifier(
                    lambda _features: ActivityClassification(category, 1.0)
                )
                worker = TrackingWorker(
                    self.tracking_service,
                    ScreenshotService(),
                    classifier,
                    interval_seconds=CAPTURE_INTERVAL_SECONDS,
                    on_activity=lambda classification, _activity: self._tracking_updates.put(
                        classification.label
                    ),
                )
                self.tracking_worker = worker
                worker.start()
            except Exception as exc:
                if self.tracking_service.session_id is not None:
                    try:
                        self.tracking_service.stop()
                    except Exception as stop_error:
                        exc.add_note(f"Could not clean up the remote session: {stop_error}")
                self.tracking_worker = None
                self._session_results.put((f"Could not start focus session: {exc}", "error"))
            else:
                self.active_category = category
                self._session_results.put(("Focus session started.", "started"))

    def _end_session(self) -> None:
        try:
            self.stop_tracking()
        except Exception as exc:
            self._session_results.put((f"Could not end focus session: {exc}", "error"))
        else:
            self._session_results.put(("Focus session ended.", "ended"))

    def stop_tracking(self) -> None:
        with self._session_lock:
            if self.tracking_worker is not None:
                worker = self.tracking_worker
                try:
                    worker.stop()
                finally:
                    if not worker.is_running:
                        self.tracking_worker = None
                        self.active_category = None
            else:
                self.tracking_service.stop()
            self.active_category = None

    def _poll_session_result(self) -> None:
        try:
            message, result_type = self._session_results.get_nowait()
        except Empty:
            # Poll from Tk's event loop rather than touching widgets in the worker thread.
            self._session_poll_after = self.after(60, self._poll_session_result)
            return
        self.focus_button.configure(state="normal")
        self.notice.configure(
            text=message,
            fg="#f08c8c" if result_type == "error" else _MUTED,
        )
        if result_type == "error":
            self.focus_button.configure(text="End Focus" if self.tracking_service.session_id else "Start Focus  ⌄")
            if self.tracking_service.session_id is None:
                self.focus_started_at = None
                self.refresh()
        elif result_type == "started":
            self.focus_started_at = datetime.now()
            self.focus_button.configure(text="End Focus")
        elif result_type == "ended":
            self.focus_started_at = None
            self.focus_button.configure(text="Start Focus  ⌄")
            self.refresh()
        self.category_menu.configure(
            state="disabled" if self.tracking_service.session_id is not None else "normal"
        )
        self._render_bottom_cards()
        self._update_focus_bar()

    def _update_focus_bar(self) -> None:
        if not hasattr(self, "focus_indicator"):
            return
        try:
            captured_category = self._tracking_updates.get_nowait()
        except Empty:
            captured_category = None
        if captured_category is not None:
            self.notice.configure(
                text=f"Screenshot captured and uploaded ({captured_category}).",
                fg=_MUTED,
            )
            self.refresh()

        if (
            self.tracking_worker is not None
            and not self.tracking_worker.is_running
            and self.tracking_worker.error is not None
        ):
            error = self.tracking_worker.error
            self.tracking_worker = None
            self.active_category = None
            self.focus_started_at = None
            self.notice.configure(text=f"Tracking stopped: {error}", fg="#f08c8c")
            self.category_menu.configure(state="normal")
            self._render_bottom_cards()
            self.refresh()

        self.focus_indicator.delete("all")
        active = self.tracking_service.session_id is not None
        color = _CYAN if active else "#68727b"
        self.focus_indicator.create_oval(2, 2, 21, 21, outline=color, width=2)
        if active:
            self.focus_indicator.create_arc(
                2,
                2,
                21,
                21,
                start=90,
                extent=-275,
                style="arc",
                outline=color,
                width=2,
            )
        self.focus_status.configure(
            text=self._focus_time_text() if active else "Focus time",
            fg=_TEXT if active else _MUTED,
        )
        if self.focus_button.cget("state") != "disabled":
            self.focus_button.configure(text="End Focus" if active else "Start Focus  ⌄")
        self.after(1000, self._update_focus_bar)

    def _focus_time_text(self) -> str:
        if self.focus_started_at is None:
            return "Focus session active"
        elapsed = int((datetime.now() - self.focus_started_at).total_seconds())
        remaining = max(0, self.target_seconds - elapsed)
        minutes, seconds = divmod(remaining, 60)
        return f"{minutes:02d}:{seconds:02d}  Focus Time Remaining"

    def _navigate(self, section: str) -> None:
        if section == "Screenshots":
            if self.history_page is not None:
                return
            self.sidebar.pack_forget()
            self.content.pack_forget()
            self.history_page = ScreenshotHistoryPage(
                self,
                self.api_client,
                on_back=self._show_dashboard,
                on_logout=self.on_logout,
            )
            self.history_page.pack(fill="both", expand=True)
        elif section == "Overview":
            self._show_dashboard()
        elif section == "Settings":
            if self.settings_page is not None:
                return
            self.sidebar.pack_forget()
            self.content.pack_forget()
            self.settings_page = SettingsPage(
                self,
                self.user,
                self.storage,
                self.tracking_service,
                self.target_seconds / 3600,
                on_back=self._show_dashboard,
                on_target_changed=self._update_daily_target,
                on_logout=self.on_logout,
            )
            self.settings_page.pack(fill="both", expand=True)
        else:
            self.notice.configure(
                text=f"{section} view is not available yet.",
                fg=_MUTED,
            )

    def _show_dashboard(self) -> None:
        if self.history_page is not None:
            self.history_page.destroy()
            self.history_page = None
        if self.settings_page is not None:
            self.settings_page.destroy()
            self.settings_page = None
        self.sidebar.pack(side="left", fill="y")
        self.content.pack(side="left", fill="both", expand=True)

    def _update_daily_target(self, hours: float) -> None:
        self.target_seconds = int(hours * 3600)
        self._render_stats()
