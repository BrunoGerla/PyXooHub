"""Read-only Harvest timer polling for dashboards."""

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from queue import Empty, SimpleQueue
from threading import Thread
import time

import requests


@dataclass(frozen=True)
class HarvestTimer:
    entry_id: int
    started_at: datetime | None


class HarvestClient:
    def __init__(self, account_id: str, access_token: str):
        self._headers = {
            "Authorization": f"Bearer {access_token}",
            "Harvest-Account-Id": account_id,
            "User-Agent": "PyXooHub (https://github.com/BrunoGerla/PyXooHub)",
        }
        self._user_id = None

    def _get(self, endpoint: str, **params):
        response = requests.get(
            f"https://api.harvestapp.com/v2/{endpoint}",
            headers=self._headers, params=params, timeout=(3, 5), allow_redirects=False,
        )
        response.raise_for_status()
        if response.status_code != 200:
            raise ValueError("Unexpected Harvest response status")
        return response.json()

    def get_running_timer(self) -> HarvestTimer | None:
        if self._user_id is None:
            user_id = self._get("users/me")["id"]
            if type(user_id) is not int:
                raise ValueError("Invalid Harvest user ID")
            self._user_id = user_id

        entries = self._get(
            "time_entries", user_id=self._user_id, is_running="true", per_page=1,
        )["time_entries"]
        if not isinstance(entries, list):
            raise ValueError("Invalid Harvest time entries")
        if not entries:
            return None

        entry = entries[0]
        if entry["is_running"] is not True or type(entry["id"]) is not int:
            raise ValueError("Invalid Harvest running timer")
        timestamp = entry.get("timer_started_at")
        started_at = datetime.fromisoformat(timestamp) if timestamp else None
        if started_at is not None and started_at.utcoffset() is None:
            raise ValueError("Harvest timer timestamp is missing a timezone")
        return HarvestTimer(entry["id"], started_at)


class TimerStatus(Enum):
    WAITING = "waiting"
    STOPPED = "stopped"
    RUNNING = "running"
    UNAVAILABLE = "unavailable"


@dataclass(frozen=True)
class TimerPoll:
    timer: HarvestTimer | None = None
    failed: bool = False
    retry_after: int = 0


class HarvestTimerProvider:
    def __init__(self, client: HarvestClient):
        self.client = client
        self.status = TimerStatus.WAITING
        self.timer: HarvestTimer | None = None
        self._observed_at = 0.0
        self._next_poll = 0.0
        self._last_success: float | None = None
        self._backoff = 10
        self._results: SimpleQueue[TimerPoll] = SimpleQueue()
        self._polling = False
        self._closed = False

    @property
    def running_seconds(self) -> float:
        if self.status is not TimerStatus.RUNNING or self.timer is None:
            return 0
        if self.timer.started_at is not None:
            return max(0, time.time() - self.timer.started_at.timestamp())
        return max(0, time.monotonic() - self._observed_at)

    def _poll(self):
        try:
            result = TimerPoll(timer=self.client.get_running_timer())
        except requests.HTTPError as exc:
            response = exc.response
            retry_after = response.headers.get("Retry-After", "") if response is not None else ""
            result = TimerPoll(failed=True, retry_after=int(retry_after) if retry_after.isdecimal() else 0)
        except (requests.RequestException, ValueError, TypeError, KeyError, AttributeError):
            result = TimerPoll(failed=True)
        self._results.put(result)

    def update(self, dt: float) -> bool:
        if self._closed:
            return False
        now = time.monotonic()
        previous = (self.status, self.timer)
        try:
            result = self._results.get_nowait()
        except Empty:
            if self._last_success is not None and now - self._last_success >= 30:
                self.status = TimerStatus.UNAVAILABLE
        else:
            self._polling = False
            if result.failed:
                self.status = TimerStatus.UNAVAILABLE
                self._backoff = min(self._backoff * 2, 60)
                self._next_poll = now + max(self._backoff, result.retry_after)
            else:
                if self.timer is None or (
                    result.timer is not None and self.timer.entry_id != result.timer.entry_id
                ):
                    self._observed_at = now
                self.timer = result.timer
                self.status = TimerStatus.RUNNING if self.timer else TimerStatus.STOPPED
                self._last_success = now
                self._backoff = 10
                self._next_poll = now + 10

        if not self._polling and now >= self._next_poll:
            self._polling = True
            Thread(target=self._poll, name="HarvestTimer", daemon=True).start()
        return previous != (self.status, self.timer)

    def close(self):
        self._closed = True
