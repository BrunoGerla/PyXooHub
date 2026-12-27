"""Cached system telemetry; macOS GPU and pressure queries stay off the render loop."""

from dataclasses import dataclass
import math
import plistlib
import queue
import subprocess
import sys
import threading
import time


@dataclass(frozen=True)
class SystemSample:
    cpu: float | None = None
    ram: float | None = None
    gpu: float | None = None
    pressure: int | None = None


def percentage(value):
    number = float(value)
    if not math.isfinite(number) or not 0 <= number <= 100:
        raise ValueError('Invalid utilization')
    return number / 100


def gpu_usage(payload: bytes) -> float | None:
    """Use overall device utilization, not per-unit or current-frequency counters."""
    values = []
    for entry in plistlib.loads(payload):
        value = entry.get('PerformanceStatistics', {}).get('Device Utilization %')
        if value is not None:
            values.append(percentage(value))
    return max(values) if values else None


def _command(*args):
    return subprocess.run(args, capture_output=True, check=True, timeout=1).stdout


def collect_sample(psutil) -> SystemSample:
    cpu = ram = gpu = pressure = None
    try:
        cpu = percentage(psutil.cpu_percent(interval=None))
    except Exception:
        pass
    try:
        ram = percentage(psutil.virtual_memory().percent)
    except Exception:
        pass
    if sys.platform == 'darwin':
        try:
            level = int(_command('/usr/sbin/sysctl', '-n', 'kern.memorystatus_vm_pressure_level'))
            pressure = {1: 0, 2: 1, 4: 2}.get(level)
        except Exception:
            pass
        try:
            gpu = gpu_usage(_command('/usr/sbin/ioreg', '-a', '-r', '-c', 'IOAccelerator', '-d', '1'))
        except Exception:
            pass
    return SystemSample(cpu, ram, gpu, pressure)


class LoadState:
    """Ten-second dwell with utilization hysteresis; missing data is never green."""

    def __init__(self):
        self.level = None
        self._candidate = None
        self._since = 0

    def update(self, value, now, pressure=False):
        if value is None:
            self.level = self._candidate = None
            return
        if pressure:
            target = value
        elif value >= .95 or (self.level == 2 and value >= .90):
            target = 2
        elif value >= .80 or (self.level in (1, 2) and value >= .75):
            target = 1
        else:
            target = 0
        if self.level is None:
            self.level = 0
        if target != self._candidate:
            self._candidate, self._since = target, now
        if target == self.level or now - self._since >= 10:
            self.level = target


class SystemMonitorProvider:
    def __init__(self):
        self.sample = SystemSample()
        self.states = {key: LoadState() for key in ('cpu', 'ram', 'gpu')}
        self._results = queue.Queue(maxsize=1)
        self._stop = threading.Event()
        self._thread = None
        self._closed = False
        self._received = False
        self._last_sample = 0

    @property
    def status(self):
        if not self._received:
            return 'SYS.WAIT'
        levels = [state.level for state in self.states.values()]
        if 2 in levels:
            return 'SYS.HIGH'
        if None in levels:
            return 'SYS.PART'
        return 'SYS.BUSY' if 1 in levels else 'SYS.OK'

    def _run(self):
        try:
            import psutil
            psutil.cpu_percent(interval=None)  # Prime this thread's interval baseline.
        except Exception:
            psutil = None
        if self._stop.wait(2):
            return
        while not self._stop.is_set():
            started = time.monotonic()
            sample = collect_sample(psutil) if psutil else SystemSample()
            if self._stop.is_set():
                return
            try:
                self._results.get_nowait()
            except queue.Empty:
                pass
            self._results.put_nowait((time.monotonic(), sample))
            self._stop.wait(max(0, 2 - (time.monotonic() - started)))

    def update(self, dt):
        if self._closed:
            return False
        if self._thread is None:
            self._thread = threading.Thread(target=self._run, name='SystemMonitor', daemon=True)
            self._thread.start()
        previous = (self.sample, self.status, tuple(s.level for s in self.states.values()))
        try:
            timestamp, sample = self._results.get_nowait()
        except queue.Empty:
            if not self._received or time.monotonic() - self._last_sample < 6:
                return False
            timestamp, sample = time.monotonic(), SystemSample()
        if time.monotonic() - timestamp >= 6:
            timestamp, sample = time.monotonic(), SystemSample()
        self._received = True
        self._last_sample = timestamp
        self.sample = sample
        self.states['cpu'].update(sample.cpu, timestamp)
        self.states['gpu'].update(sample.gpu, timestamp)
        self.states['ram'].update(sample.pressure if sample.ram is not None else None,
                                  timestamp, pressure=True)
        return previous != (self.sample, self.status, tuple(s.level for s in self.states.values()))

    def close(self):
        self._closed = True
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=3)
