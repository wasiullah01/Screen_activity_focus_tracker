from __future__ import annotations

from datetime import datetime
from io import BytesIO
from queue import Empty, Queue
import threading
import tkinter as tk
from tkinter import messagebox
from typing import Any, Callable

from PIL import Image, ImageTk

from desktop.services.api_client import ApiClient, ApiError


_BACKGROUND = "#222427"
_CARD = "#27292d"
_TEXT = "#f0f3f5"
_MUTED = "#a7b0b8"
_ACCENT = "#7772f2"
_CATEGORY_COLORS = {
    "productive": "#68dfee",
    "media": "#3f80f4",
    "gaming": "#37e9c2",
}


class ScreenshotHistoryPage(tk.Frame):
    def __init__(
        self,
        master: tk.Misc,
        api_client: ApiClient,
        on_back: Callable[[], None],
        on_logout: Callable[[], None],
    ):
        super().__init__(master, bg=_BACKGROUND)
        self.api_client = api_client
        self.on_back = on_back
        self.on_logout = on_logout
        self.filter_label: str | None = None
        self.filter_date: str | None = None
        self.page_size = 12
        self.page = 0
        self.total = 0
        self.items: list[dict[str, Any]] = []
        self._has_loaded = False
        self._request_number = 0
        self._results: Queue[
            tuple[int, int, dict[str, Any] | None, dict[str, bytes], str | None, int]
        ] = Queue()
        self._poll_after: str | None = None
        self._photos: list[ImageTk.PhotoImage] = []
        self._build()
        self.load(reset=True)

    def _build(self) -> None:
        self.grid_columnconfigure(0, weight=1)
        self.grid_rowconfigure(3, weight=1)

        top = tk.Frame(self, bg=_BACKGROUND)
        top.grid(row=0, column=0, sticky="ew", padx=22, pady=(18, 8))
        tk.Button(
            top,
            text="‹  Back",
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
        heading.grid(row=1, column=0, sticky="ew", padx=22, pady=(4, 16))
        tk.Label(
            heading,
            text="Screenshot History",
            bg=_BACKGROUND,
            fg=_TEXT,
            font=("Segoe UI Semibold", 22),
            anchor="w",
        ).pack(fill="x")
        tk.Label(
            heading,
            text="Browse captured screenshots by activity category and date.",
            bg=_BACKGROUND,
            fg=_MUTED,
            font=("Segoe UI", 10),
            anchor="w",
        ).pack(fill="x", pady=(4, 0))

        filters = tk.Frame(self, bg="#2b2d31", padx=8, pady=7)
        filters.grid(row=2, column=0, sticky="ew", padx=22, pady=(0, 10))
        self.filter_buttons: dict[str, tk.Button] = {}
        for label, value in (
            ("All", None),
            ("Productive", "productive"),
            ("Media", "media"),
            ("Gaming", "gaming"),
        ):
            button = tk.Button(
                filters,
                text=label,
                command=lambda selected=value: self._set_category(selected),
                relief="flat",
                borderwidth=0,
                cursor="hand2",
                font=("Segoe UI", 9),
                padx=11,
                pady=6,
            )
            button.pack(side="left", padx=2)
            self.filter_buttons[label] = button

        self.date_entry = tk.Entry(
            filters,
            width=13,
            bg="#202226",
            fg=_MUTED,
            insertbackground=_TEXT,
            relief="flat",
            font=("Segoe UI", 9),
        )
        self.date_entry.pack(side="right", padx=(8, 3), ipady=6)
        self.date_entry.insert(0, "YYYY-MM-DD")
        self.date_entry.bind("<FocusIn>", self._clear_date_placeholder)
        self.date_entry.bind("<FocusOut>", self._restore_date_placeholder)
        tk.Button(
            filters,
            text="Filter date",
            command=self._apply_date_filter,
            bg="#383a40",
            fg=_TEXT,
            activebackground="#464950",
            activeforeground=_TEXT,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 9),
            padx=10,
            pady=5,
        ).pack(side="right", padx=(3, 0))
        self._update_filter_buttons()

        list_area = tk.Frame(self, bg=_BACKGROUND)
        list_area.grid(row=3, column=0, sticky="nsew", padx=22)
        list_area.grid_columnconfigure(0, weight=1)
        list_area.grid_rowconfigure(1, weight=1)

        self.status = tk.Label(
            list_area,
            text="Loading screenshots...",
            bg=_BACKGROUND,
            fg=_MUTED,
            anchor="w",
            font=("Segoe UI", 9),
        )
        self.status.grid(row=0, column=0, sticky="ew", pady=(0, 8))

        scrolling = tk.Frame(list_area, bg=_BACKGROUND)
        scrolling.grid(row=1, column=0, sticky="nsew")
        scrolling.grid_columnconfigure(0, weight=1)
        scrolling.grid_rowconfigure(0, weight=1)

        self.canvas = tk.Canvas(scrolling, bg=_BACKGROUND, highlightthickness=0)
        self.canvas.grid(row=0, column=0, sticky="nsew")
        scrollbar = tk.Scrollbar(scrolling, orient="vertical", command=self.canvas.yview)
        scrollbar.grid(row=0, column=1, sticky="ns")
        self.canvas.configure(yscrollcommand=scrollbar.set)
        self.rows = tk.Frame(self.canvas, bg=_BACKGROUND)
        self.rows_window = self.canvas.create_window((0, 0), window=self.rows, anchor="nw")
        self.rows.bind("<Configure>", self._update_scroll_region)
        self.canvas.bind("<Configure>", self._resize_rows)

        self.load_more_button = tk.Button(
            list_area,
            text="Load more",
            command=self._load_more,
            bg="#35383c",
            fg=_TEXT,
            activebackground="#41454a",
            activeforeground=_TEXT,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 9),
            padx=16,
            pady=7,
        )

    def load(self, reset: bool = False) -> None:
        if reset:
            self.page = 0
            self.items = []
            self._has_loaded = False
            self._render_items()
        self._request_number += 1
        request_number = self._request_number
        requested_page = self.page + 1
        selected_label = self.filter_label
        selected_date = self.filter_date
        self.status.configure(text="Loading screenshots...", fg=_MUTED)
        self.load_more_button.grid_remove()

        def fetch() -> None:
            try:
                result = self.api_client.screenshot_history(
                    page=requested_page,
                    page_size=self.page_size,
                    label=selected_label,
                    date=selected_date,
                )
                thumbnails: dict[str, bytes] = {}
                thumbnail_errors = 0
                for item in result["items"]:
                    try:
                        thumbnails[item["id"]] = self.api_client.screenshot_image(
                            item["id"],
                            thumbnail=True,
                        )
                    except ApiError:
                        thumbnail_errors += 1
                self._results.put(
                    (request_number, requested_page, result, thumbnails, None, thumbnail_errors)
                )
            except (ApiError, KeyError, TypeError, ValueError) as exc:
                self._results.put((request_number, requested_page, None, {}, str(exc), 0))

        threading.Thread(target=fetch, name="screenshot-history", daemon=True).start()
        if self._poll_after is None:
            self._poll_after = self.after(60, self._poll_results)

    def _poll_results(self) -> None:
        self._poll_after = None
        latest = None
        results = []
        while True:
            try:
                results.append(self._results.get_nowait())
            except Empty:
                break
        if results:
            latest = max(results, key=lambda result: result[0])
        if latest is not None:
            request_number, requested_page, result, thumbnails, error, thumbnail_errors = latest
            # Filter changes can leave older requests in flight; only render the newest one.
            if request_number == self._request_number:
                if error is not None:
                    self.status.configure(text=f"Could not load screenshots: {error}", fg="#f08c8c")
                elif result is not None:
                    if requested_page == 1:
                        self.items = []
                    self.items.extend(result["items"])
                    self._has_loaded = True
                    self.page = requested_page
                    self.total = int(result["total"])
                    self._render_items(thumbnails)
                    shown = len(self.items)
                    preview_note = (
                        f" · {thumbnail_errors} previews unavailable"
                        if thumbnail_errors
                        else ""
                    )
                    self.status.configure(
                        text=f"{shown} of {self.total} screenshots{preview_note}",
                        fg=_MUTED,
                    )
                    if shown < self.total:
                        self.load_more_button.grid(row=2, column=0, pady=10)
        if self.winfo_exists() and self._request_number and (
            not results or self._results.qsize() > 0
        ):
            self._poll_after = self.after(60, self._poll_results)

    def _render_items(self, thumbnails: dict[str, bytes] | None = None) -> None:
        for child in self.rows.winfo_children():
            child.destroy()
        self._photos = []
        for item in self.items:
            self._render_item(item, (thumbnails or {}).get(item["id"]))
        if not self.items and self._has_loaded:
            tk.Label(
                self.rows,
                text="No screenshots found. Start a focus session to capture screenshots.",
                bg=_BACKGROUND,
                fg=_MUTED,
                font=("Segoe UI", 10),
                pady=40,
            ).pack(fill="x")

    def _render_item(self, item: dict[str, Any], image_bytes: bytes | None) -> None:
        card = tk.Frame(self.rows, bg=_CARD, padx=11, pady=9)
        card.pack(fill="x", pady=(0, 8))
        preview = tk.Label(
            card,
            text="Preview unavailable",
            bg="#1d1f22",
            fg=_MUTED,
            width=25,
            height=5,
            font=("Segoe UI", 8),
        )
        if image_bytes:
            try:
                with Image.open(BytesIO(image_bytes)) as image:
                    image.thumbnail((190, 96))
                    photo = ImageTk.PhotoImage(image.copy(), master=self)
                self._photos.append(photo)
                preview.configure(image=photo, text="", width=190, height=96)
            except (OSError, ValueError):
                pass
        preview.pack(side="left", padx=(0, 13))

        details = tk.Frame(card, bg=_CARD)
        details.pack(side="left", fill="both", expand=True)
        label = str(item["label"]).lower()
        color = _CATEGORY_COLORS.get(label, _MUTED)
        tk.Label(
            details,
            text=label.title(),
            bg=_CARD,
            fg=color,
            font=("Segoe UI Semibold", 12),
            anchor="w",
        ).pack(fill="x", pady=(5, 4))
        try:
            captured = datetime.fromisoformat(item["captured_at"].replace("Z", "+00:00"))
            displayed_time = captured.astimezone().strftime("%b %d, %Y  ·  %I:%M %p")
        except (ValueError, TypeError):
            displayed_time = str(item["captured_at"])
        tk.Label(
            details,
            text=displayed_time,
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 9),
            anchor="w",
        ).pack(fill="x")
        confidence = round(float(item["confidence"]) * 100)
        file_size = self._format_file_size(int(item["file_size"]))
        tk.Label(
            details,
            text=f"Confidence {confidence}%    ·    {file_size}",
            bg=_CARD,
            fg="#858e96",
            font=("Segoe UI", 8),
            anchor="w",
        ).pack(fill="x", pady=(5, 0))

    def _set_category(self, label: str | None) -> None:
        self.filter_label = label
        self._update_filter_buttons()
        self.load(reset=True)

    def _update_filter_buttons(self) -> None:
        for label, button in self.filter_buttons.items():
            value = None if label == "All" else label.lower()
            active = value == self.filter_label
            button.configure(
                bg="#eceef1" if active else "#2b2d31",
                fg="#202226" if active else _TEXT,
                activebackground="#eceef1" if active else "#2b2d31",
                activeforeground="#202226" if active else _TEXT,
            )

    def _clear_date_placeholder(self, _event: tk.Event) -> None:
        if self.date_entry.get() == "YYYY-MM-DD":
            self.date_entry.delete(0, "end")
            self.date_entry.configure(fg=_TEXT)

    def _restore_date_placeholder(self, _event: tk.Event) -> None:
        if not self.date_entry.get():
            self.date_entry.insert(0, "YYYY-MM-DD")
            self.date_entry.configure(fg=_MUTED)

    def _apply_date_filter(self) -> None:
        value = self.date_entry.get().strip()
        if value == "YYYY-MM-DD":
            self.filter_date = None
        else:
            try:
                self.filter_date = datetime.strptime(value, "%Y-%m-%d").date().isoformat()
            except ValueError:
                messagebox.showerror("Invalid date", "Enter a date as YYYY-MM-DD.", parent=self)
                return
        self.load(reset=True)

    def _load_more(self) -> None:
        self.load()

    def _update_scroll_region(self, _event: tk.Event) -> None:
        self.canvas.configure(scrollregion=self.canvas.bbox("all"))

    def _resize_rows(self, event: tk.Event) -> None:
        self.canvas.itemconfigure(self.rows_window, width=event.width)

    @staticmethod
    def _format_file_size(size: int) -> str:
        if size >= 1024 * 1024:
            return f"{size / (1024 * 1024):.1f} MB"
        return f"{max(1, size // 1024)} KB"
