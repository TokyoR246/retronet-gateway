from __future__ import annotations

import queue
import threading
import time
from collections.abc import Callable
from concurrent.futures import Future
from concurrent.futures import TimeoutError as FuturesTimeoutError
from datetime import datetime
from typing import TypeVar

from typing_extensions import ParamSpec

# 20 requests per minute is 1 request every 3 seconds.

P = ParamSpec("P")
R = TypeVar("R")


class Job:
    def __init__(
        self,
        func: Callable[P, R],
        *args: P.args,
        **kwargs: P.kwargs,
    ) -> None:
        self.func = func
        self.created = datetime.now()
        self.args = args
        self.kwargs = kwargs

    def invoke(self) -> R:
        return self.func(*self.args, **self.kwargs)


class Ticket:
    def __init__(self, job: Job) -> None:
        self.job = job
        self.started = threading.Event()
        self.future: Future = Future()


class RecurringTimer(threading.Thread):
    def __init__(self, name: str, interval: float) -> None:
        super().__init__(daemon=True)
        self.name = name
        self.interval = interval
        self._queue: queue.Queue[Ticket] = queue.Queue()
        self._stop_event = threading.Event()
        self._last_sent: float | None = None

    def submit(
        self,
        func: Callable[P, R],
        *args: P.args,
        timeout: float,
        **kwargs: P.kwargs,
    ) -> R | None:
        ticket = Ticket(Job(func, *args, **kwargs))
        self._queue.put(ticket)
        while not ticket.started.wait(0.5):
            if not self.is_alive() or self._stop_event.is_set():
                print("The request timed out.")
                return None

        try:
            return ticket.future.result(timeout=timeout)
        except (FuturesTimeoutError, TimeoutError):
            print("The request timed out.")
            return None

    def run(self) -> None:
        while not self._stop_event.is_set():
            try:
                ticket = self._queue.get(timeout=0.5)
            except queue.Empty:
                continue

            try:
                self._wait_for_turn()
                if self._stop_event.is_set():
                    ticket.future.set_exception(TimeoutError("The request timed out."))
                    ticket.started.set()
                    continue

                # Pace from the start of the send. The caller's timeout covers
                # the request itself, after this wait.
                now = time.monotonic()
                self._record_send(ticket, now)
                self._last_sent = now
                ticket.started.set()
                try:
                    ticket.future.set_result(ticket.job.invoke())
                except Exception as err:
                    ticket.future.set_exception(err)
            finally:
                self._queue.task_done()

    def stop(self) -> None:
        self._stop_event.set()

    def _wait_for_turn(self) -> None:
        if self._last_sent is None or self.interval <= 0:
            return

        remaining = self.interval - (time.monotonic() - self._last_sent)
        if remaining > 0:
            self._stop_event.wait(remaining)

    def _record_send(self, ticket: Ticket, now: float) -> None:
        if self._last_sent is None:
            gap = "first"
        else:
            gap = f"+{now - self._last_sent:.1f}s"
        target = ticket.job.args[0] if ticket.job.args else ""
        waiting = self._queue.qsize()
        stamp = datetime.now().strftime("%H:%M:%S")
        print(f"{stamp} {self.name} send {gap} waiting {waiting} {target}")
