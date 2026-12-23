from __future__ import annotations

from queue import Queue
from threading import Event, Thread
from typing import Callable, Generic, TypeVar


T = TypeVar("T")


class UploadWorker(Generic[T]):
    """Background queue for network uploads supplied by the caller."""

    def __init__(self, upload: Callable[[T], None]):
        self._upload = upload
        self._queue: Queue[T | None] = Queue()
        self._stop_event = Event()
        self._thread: Thread | None = None
        self.error: Exception | None = None

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            raise RuntimeError("Upload worker is already running.")
        self._queue = Queue()
        self._stop_event.clear()
        self.error = None
        self._thread = Thread(target=self._run, name="screen-tracker-upload", daemon=True)
        self._thread.start()

    def submit(self, item: T) -> None:
        if self._thread is None or not self._thread.is_alive():
            raise RuntimeError("Start the upload worker before submitting work.")
        if self.error is not None:
            raise RuntimeError("Upload worker failed.") from self.error
        self._queue.put(item)

    def stop(self, timeout: float | None = None) -> None:
        if self._thread is not None:
            self._stop_event.set()
            # FIFO ordering lets queued uploads finish before the sentinel exits the worker.
            self._queue.put(None)
            self._thread.join(timeout)
            if self._thread.is_alive():
                raise TimeoutError("Upload worker did not stop before the timeout.")
            self._thread = None
        if self.error is not None:
            raise RuntimeError("Upload worker failed.") from self.error

    def _run(self) -> None:
        while True:
            item = self._queue.get()
            try:
                if item is not None:
                    self._upload(item)
                else:
                    return
            except Exception as exc:
                self.error = exc
                return
            finally:
                self._queue.task_done()
