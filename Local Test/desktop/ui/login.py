from __future__ import annotations

import logging
from queue import Empty, Queue
import re
import threading
import tkinter as tk
from tkinter import messagebox
from typing import Callable

from desktop.services.api_client import ApiError
from desktop.services.auth_service import AuthService


_BACKGROUND = "#111a22"
_CARD = "#1b252e"
_FIELD = "#26323c"
_TEXT = "#e5edf3"
_MUTED = "#9aa8b3"
_ACCENT = "#3298d0"


class LoginPage:
    def __init__(
        self,
        root: tk.Tk,
        auth_service: AuthService,
        on_login: Callable[[dict], None] | None = None,
    ):
        self.root = root
        self.auth_service = auth_service
        self.on_login = on_login
        self._email_placeholder = "Enter your email"
        self._name_placeholder = "Enter your name"
        self._password_placeholder = "Enter your password"
        self._mode = "login"
        self._closed = False
        self._login_results: Queue[tuple[dict | None, str | None]] = Queue()

        root.title("Screen Activity Tracker | Sign in")
        root.geometry("1032x680")
        root.minsize(720, 560)
        root.configure(bg=_BACKGROUND)
        root.protocol("WM_DELETE_WINDOW", self._close)
        root.bind("<Return>", self._submit)

        self._build_background()
        self._build_card()

    def _build_background(self) -> None:
        self.background = tk.Canvas(self.root, bg=_BACKGROUND, highlightthickness=0)
        self.background.place(relwidth=1, relheight=1)
        self.background.create_oval(
            -250,
            -420,
            650,
            580,
            fill="#14222d",
            outline="",
        )
        self.background.create_oval(
            520,
            160,
            1420,
            1060,
            fill="#131e27",
            outline="",
        )

    def _build_card(self) -> None:
        self.border = tk.Frame(
            self.root,
            bg="#34414b",
            padx=1,
            pady=1,
            highlightthickness=0,
        )
        self.border.place(relx=0.5, rely=0.5, anchor="center", width=356, height=454)

        self.card = tk.Frame(self.border, bg=_CARD, padx=25, pady=25)
        self.card.pack(fill="both", expand=True)

        self._build_logo(self.card)

        self.title_label = tk.Label(
            self.card,
            text="Sign in to continue",
            bg=_CARD,
            fg="#79b8db",
            font=("Georgia", 22),
            anchor="w",
        )
        self.title_label.pack(fill="x", pady=(17, 4))
        self.description_label = tk.Label(
            self.card,
            text="Sign in to your Screen Activity Tracker account.",
            bg=_CARD,
            fg=_MUTED,
            font=("Segoe UI", 9),
            anchor="w",
            wraplength=290,
            justify="left",
        )
        self.description_label.pack(fill="x", pady=(0, 19))

        self.email_label = self._make_label("Email")
        self.email_label.pack(fill="x", pady=(0, 5))
        self.email_entry = self._make_entry(
            self._email_placeholder,
            self._focus_email,
            self._blur_email,
        )
        self.email_entry.pack(fill="x", ipady=8, pady=(0, 15))

        self.name_label = self._make_label("Name")
        self.name_label.pack(fill="x", before=self.email_label, pady=(0, 5))
        self.name_entry = self._make_entry(
            self._name_placeholder,
            self._focus_name,
            self._blur_name,
        )
        self.name_entry.pack(
            fill="x",
            before=self.email_label,
            ipady=8,
            pady=(0, 15),
        )
        self.name_label.pack_forget()
        self.name_entry.pack_forget()

        self.password_label = self._make_label("Password")
        self.password_label.pack(fill="x", pady=(0, 5))
        password_row = tk.Frame(
            self.card,
            bg=_FIELD,
            highlightthickness=1,
            highlightbackground="#303d47",
            highlightcolor=_ACCENT,
        )
        password_row.pack(fill="x", ipady=2, pady=(0, 16))
        self.password_entry = tk.Entry(
            password_row,
            bg=_FIELD,
            fg=_MUTED,
            insertbackground=_TEXT,
            relief="flat",
            borderwidth=0,
            font=("Segoe UI", 10),
        )
        self.password_entry.insert(0, self._password_placeholder)
        self.password_entry.pack(side="left", fill="x", expand=True, padx=(10, 3), ipady=7)
        self.password_entry.bind("<FocusIn>", self._focus_password)
        self.password_entry.bind("<FocusOut>", self._blur_password)

        self._password_visible = False
        self.visibility_button = tk.Button(
            password_row,
            text="Show",
            command=self._toggle_password,
            bg=_FIELD,
            fg=_MUTED,
            activebackground=_FIELD,
            activeforeground=_TEXT,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 8),
            padx=8,
        )
        self.visibility_button.pack(side="right")

        self.status_label = tk.Label(
            self.card,
            text="",
            bg=_CARD,
            fg="#f08c8c",
            font=("Segoe UI", 9),
            anchor="w",
            justify="left",
            wraplength=290,
        )
        self.status_label.pack(fill="x", pady=(0, 5))

        self.login_button = tk.Button(
            self.card,
            text="Login",
            command=self._submit,
            bg=_ACCENT,
            fg="white",
            activebackground="#2585bd",
            activeforeground="white",
            disabledforeground="#d5e1e8",
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI Semibold", 10),
            pady=8,
        )
        self.login_button.pack(fill="x", pady=(2, 10))
        self.login_button.bind("<Enter>", self._button_enter)
        self.login_button.bind("<Leave>", self._button_leave)

        self.mode_button = tk.Button(
            self.card,
            text="Don't have an account? Create one",
            command=self._toggle_mode,
            bg=_CARD,
            fg="#79b8db",
            activebackground=_CARD,
            activeforeground=_TEXT,
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 9),
        )
        self.mode_button.pack(pady=(0, 3))
        self.forgot_button = tk.Button(
            self.card,
            text="Forgot password?",
            command=self._forgot_password,
            bg=_CARD,
            fg=_MUTED,
            activebackground=_CARD,
            activeforeground="#c6d6e0",
            relief="flat",
            borderwidth=0,
            cursor="hand2",
            font=("Segoe UI", 9),
        )
        self.forgot_button.pack()

    def _build_logo(self, parent: tk.Widget) -> None:
        logo = tk.Canvas(parent, width=40, height=40, bg=_CARD, highlightthickness=0)
        logo.pack(anchor="w")
        hexagon = [(20, 2), (36, 11), (36, 29), (20, 38), (4, 29), (4, 11)]
        logo.create_polygon(
            hexagon,
            fill="#173e55",
            outline="#56b8e8",
            width=2,
        )
        logo.create_polygon(
            [(8, 24), (16, 17), (21, 21), (26, 16), (33, 23), (33, 28), (8, 28)],
            fill="#55b8df",
            outline="#a5e8f4",
            width=1,
        )
        logo.create_line(8, 30, 17, 24, 22, 27, 28, 22, 33, 26, fill="#d2f0f4", width=1)

    def _make_label(self, text: str) -> tk.Label:
        return tk.Label(
            self.card,
            text=text,
            bg=_CARD,
            fg=_TEXT,
            font=("Segoe UI Semibold", 9),
            anchor="w",
        )

    def _make_entry(
        self,
        placeholder: str,
        on_focus: Callable[[tk.Event], None],
        on_blur: Callable[[tk.Event], None],
    ) -> tk.Entry:
        entry = tk.Entry(
            self.card,
            bg=_FIELD,
            fg=_MUTED,
            insertbackground=_TEXT,
            relief="flat",
            borderwidth=0,
            highlightthickness=1,
            highlightbackground="#303d47",
            highlightcolor=_ACCENT,
            font=("Segoe UI", 10),
        )
        entry.insert(0, placeholder)
        entry.bind("<FocusIn>", on_focus)
        entry.bind("<FocusOut>", on_blur)
        return entry

    def _focus_email(self, _event: tk.Event) -> None:
        if self.email_entry.get() == self._email_placeholder:
            self.email_entry.delete(0, "end")
            self.email_entry.configure(fg=_TEXT)

    def _blur_email(self, _event: tk.Event) -> None:
        if not self.email_entry.get():
            self.email_entry.insert(0, self._email_placeholder)
            self.email_entry.configure(fg=_MUTED)

    def _focus_name(self, _event: tk.Event) -> None:
        if self.name_entry.get() == self._name_placeholder:
            self.name_entry.delete(0, "end")
            self.name_entry.configure(fg=_TEXT)

    def _blur_name(self, _event: tk.Event) -> None:
        if not self.name_entry.get():
            self.name_entry.insert(0, self._name_placeholder)
            self.name_entry.configure(fg=_MUTED)

    def _focus_password(self, _event: tk.Event) -> None:
        if self.password_entry.get() == self._password_placeholder:
            self.password_entry.delete(0, "end")
            self.password_entry.configure(fg=_TEXT, show="*" if not self._password_visible else "")

    def _blur_password(self, _event: tk.Event) -> None:
        if not self.password_entry.get():
            self.password_entry.configure(show="", fg=_MUTED)
            self.password_entry.insert(0, self._password_placeholder)

    def _toggle_password(self) -> None:
        self._password_visible = not self._password_visible
        self.visibility_button.configure(text="Hide" if self._password_visible else "Show")
        if self.password_entry.get() != self._password_placeholder:
            self.password_entry.configure(show="" if self._password_visible else "*")

    def _button_enter(self, _event: tk.Event) -> None:
        if str(self.login_button["state"]) != "disabled":
            self.login_button.configure(bg="#2585bd")

    def _button_leave(self, _event: tk.Event) -> None:
        if str(self.login_button["state"]) != "disabled":
            self.login_button.configure(bg=_ACCENT)

    def _forgot_password(self) -> None:
        messagebox.showinfo(
            "Password recovery",
            "Password recovery is not available yet. Please contact your administrator.",
            parent=self.root,
        )

    def _toggle_mode(self) -> None:
        self._mode = "register" if self._mode == "login" else "login"
        registering = self._mode == "register"
        self.root.title(
            "Screen Activity Tracker | Create account"
            if registering
            else "Screen Activity Tracker | Sign in"
        )
        self.title_label.configure(
            text="Create your account" if registering else "Sign in to continue"
        )
        self.description_label.configure(
            text=(
                "Create an account to start tracking your screen activity."
                if registering
                else "Sign in to your Screen Activity Tracker account."
            )
        )
        self.password_label.configure(
            text="Password (at least 8 characters)" if registering else "Password"
        )
        if registering:
            self.name_label.pack(fill="x", before=self.email_label, pady=(0, 5))
            self.name_entry.pack(fill="x", before=self.email_label, ipady=8, pady=(0, 15))
            self.forgot_button.pack_forget()
            self.mode_button.configure(text="Already have an account? Sign in")
            self.login_button.configure(text="Create account")
            self.border.configure(height=540)
        else:
            self.name_label.pack_forget()
            self.name_entry.pack_forget()
            self.forgot_button.pack()
            self.mode_button.configure(text="Don't have an account? Create one")
            self.login_button.configure(text="Login")
            self.border.configure(height=454)
        self.status_label.configure(text="")

    def _submit(self, _event: tk.Event | None = None) -> str:
        email = self.email_entry.get().strip()
        password = self.password_entry.get()
        name = self.name_entry.get().strip()
        if self._mode == "register":
            if name == self._name_placeholder or not name:
                self._show_error("Enter your name.")
                self.name_entry.focus_set()
                return "break"
            if len(name) > 120:
                self._show_error("Your name must be 120 characters or fewer.")
                self.name_entry.focus_set()
                return "break"
        if email == self._email_placeholder or not email:
            self._show_error("Enter your email address.")
            self.email_entry.focus_set()
            return "break"
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", email):
            self._show_error("Enter a valid email address.")
            self.email_entry.focus_set()
            return "break"
        if password == self._password_placeholder or not password:
            self._show_error("Enter your password.")
            self.password_entry.focus_set()
            return "break"
        if self._mode == "register" and len(password) < 8:
            self._show_error("Use at least 8 characters for your password.")
            self.password_entry.focus_set()
            return "break"
        if self._mode == "register" and len(password) > 128:
            self._show_error("Your password must be 128 characters or fewer.")
            self.password_entry.focus_set()
            return "break"

        self.status_label.configure(text="", fg="#f08c8c")
        operation = "Creating account..." if self._mode == "register" else "Signing in..."
        self.login_button.configure(text=operation, state="disabled", bg="#287da9")
        self.mode_button.configure(state="disabled")
        threading.Thread(
            target=self._login_in_background,
            args=(email, password, name, self._mode),
            name="screen-tracker-login",
            daemon=True,
        ).start()
        # Poll the result on Tk's main thread; Tk widgets are not thread-safe.
        self.root.after(50, self._poll_login_result)
        return "break"

    def _login_in_background(
        self,
        email: str,
        password: str,
        name: str,
        mode: str,
    ) -> None:
        try:
            if mode == "register":
                user = self.auth_service.register(email, password, name)
            else:
                user = self.auth_service.login(email, password)
        except ApiError as exc:
            self._login_results.put((None, str(exc)))
        except Exception as exc:
            logging.exception("Desktop login failed unexpectedly")
            self._login_results.put((None, f"Unable to sign in: {exc}"))
        else:
            self._login_results.put((user, None))

    def _poll_login_result(self) -> None:
        if self._closed:
            return
        try:
            user, error = self._login_results.get_nowait()
        except Empty:
            self.root.after(50, self._poll_login_result)
            return
        self._finish_login(user, error)

    def _finish_login(self, user: dict | None, error: str | None) -> None:
        if self._closed:
            return
        self.login_button.configure(
            text="Create account" if self._mode == "register" else "Login",
            state="normal",
            bg=_ACCENT,
        )
        self.mode_button.configure(state="normal")
        if error:
            self._show_error(error)
            if self.password_entry.get() != self._password_placeholder:
                self.password_entry.delete(0, "end")
                self.password_entry.configure(show="*" if not self._password_visible else "")
                self.password_entry.focus_set()
            return
        message = "Account created successfully." if self._mode == "register" else "Signed in successfully."
        self.status_label.configure(text=message, fg="#8ed5aa")
        if user is not None and self.on_login is not None:
            self.on_login(user)

    def _show_error(self, message: str) -> None:
        self.status_label.configure(text=message, fg="#f08c8c")

    def _close(self) -> None:
        self.destroy()
        self.root.destroy()

    def destroy(self) -> None:
        self._closed = True
        self.root.unbind("<Return>")
        self.background.destroy()
        self.border.destroy()
