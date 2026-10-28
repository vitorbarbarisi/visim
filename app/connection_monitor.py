"""Background watcher that keeps the word-api connection state current.

Pings on a daemon thread every few seconds and reports only *changes* of
state, so the UI repaints the status dot when something actually happened.
The callback runs on the monitor thread — the caller is expected to hand it
over to the Tk thread (TaskRunner.post does exactly that).
"""
import threading
from typing import Callable, Optional

CONNECTING = "connecting"
CONNECTED = "connected"
DISCONNECTED = "disconnected"

PING_INTERVAL = 3.0


class ConnectionMonitor:
    def __init__(self, ping: Callable[[], bool],
                 on_change: Callable[[str], None],
                 interval: float = PING_INTERVAL):
        self._ping = ping
        self._on_change = on_change
        self._interval = interval
        self._state: Optional[str] = None
        # Bumped on every restart(): a ping that started against the old host
        # must not report its result as the new host's state.
        self._generation = 0
        self._lock = threading.Lock()
        self._wake = threading.Event()
        self._thread: Optional[threading.Thread] = None

    @property
    def state(self) -> Optional[str]:
        return self._state

    def start(self) -> None:
        if self._thread is None:
            self._thread = threading.Thread(target=self._loop, daemon=True)
            self._thread.start()

    def restart(self) -> None:
        """The target changed: show "connecting" and ping right away."""
        with self._lock:
            self._generation += 1
        self._report(CONNECTING, self._generation)
        self._wake.set()

    def _loop(self) -> None:
        while True:
            generation = self._generation
            try:
                ok = bool(self._ping())
            except Exception:  # noqa: BLE001 — any failure means unreachable
                ok = False
            self._report(CONNECTED if ok else DISCONNECTED, generation)
            self._wake.wait(self._interval)
            self._wake.clear()

    def _report(self, state: str, generation: int) -> None:
        with self._lock:
            if generation != self._generation or state == self._state:
                return
            self._state = state
        try:
            self._on_change(state)
        except Exception as e:  # noqa: BLE001
            print(f"ConnectionMonitor callback error: {e}")
