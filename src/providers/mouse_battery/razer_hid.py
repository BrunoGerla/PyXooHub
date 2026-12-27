"""Battery-only V2 Pro HID support. Protocol references: OpenRazer and RazeCLI.

Run with PYTHONPATH=src python -m providers.mouse_battery.razer_hid.
"""
import argparse
import json
import multiprocessing as mp
import time

from providers.mouse_battery.base import MouseProvider


VID, PID = 0x1532, 0x007D


def interfaces():
    try:
        import hid
    except ImportError as exc:
        raise RuntimeError('Install HID support with: uv sync --extra razer') from exc
    return hid, sorted(hid.enumerate(VID, PID),
                       key=lambda item: item.get('interface_number') != 0)


def request(command, transaction):
    packet = bytearray(90)
    packet[1] = transaction
    packet[5:8] = bytes((2, 7, command))
    for value in packet[2:88]:
        packet[88] ^= value
    return bytes(packet)


def decode(raw, command, transaction):
    packet = bytes(raw)
    if len(packet) == 91:
        packet = packet[1:]
    if len(packet) != 90:
        raise ValueError('Invalid HID response length')
    checksum = 0
    for value in packet[2:88]:
        checksum ^= value
    if checksum != packet[88] or packet[1] != transaction or packet[6:8] != bytes((7, command)):
        raise ValueError('Invalid HID response checksum or command/transaction')
    if packet[0] == 1:
        raise BlockingIOError('Mouse busy')
    if packet[0] != 2 or packet[5] < 2:
        raise ValueError('Mouse rejected query or is unreachable')
    return packet[9]


def query(device, command, transaction):
    for attempt in range(4):
        device.send_feature_report(b'\0' + request(command, transaction))
        time.sleep(.006)
        try:
            return decode(device.get_feature_report(0, 91), command, transaction)
        except BlockingIOError:
            if attempt == 3:
                raise
            time.sleep(.02)


def read_battery():
    hid, entries = interfaces()
    error = 'V2 Pro dongle not found'
    for entry in entries:
        device = hid.device()
        try:
            device.open_path(entry['path'])
            for transaction in (0x3F, 0x1F, 0xFF):
                try:
                    battery = query(device, 0x80, transaction) / 255
                except (OSError, ValueError) as exc:
                    error = str(exc)
                    continue
                charging = None
                try:
                    value = query(device, 0x84, transaction)
                    if value in (0, 1):
                        charging = bool(value)
                except (OSError, ValueError):
                    pass
                return {'battery': battery, 'charging': charging, 'error': None}
        except OSError as exc:
            error = str(exc)
        finally:
            device.close()
    raise RuntimeError(error)


def _worker(connection):
    try:
        connection.send(read_battery())
    except Exception as exc:
        connection.send({'error': str(exc)})
    finally:
        connection.close()


class RazerHidProvider(MouseProvider):
    def __init__(self, update_interval_seconds=30):
        self.interval = update_interval_seconds
        self.battery_percentage = 0.0
        self.is_charging = False
        self.is_available = False
        self.charging_available = False
        self.last_error = None
        self._process = None
        self._connection = None
        self._next_poll = 0
        self._closed = False

    @property
    def battery_percentage(self):
        return self._battery

    @battery_percentage.setter
    def battery_percentage(self, value):
        self._battery = value

    @property
    def is_charging(self):
        return self._charging

    @is_charging.setter
    def is_charging(self, value):
        self._charging = value

    def _cleanup(self):
        if self._process is not None:
            if self._process.is_alive():
                self._process.terminate()
            self._process.join(timeout=.1)
            if self._process.is_alive():
                self._process.kill()
                self._process.join()
            self._process.close()
            self._connection.close()
            self._process = None

    def update(self, dt):
        if self._closed:
            return False
        now = time.monotonic()
        if self._process is not None:
            result = None
            if self._connection.poll():
                try:
                    result = self._connection.recv()
                except EOFError:
                    result = {'error': 'HID worker exited without a result'}
            elif now - self._started >= 5 or not self._process.is_alive():
                result = {'error': 'HID query timed out or worker exited'}
            if result is None:
                return False
            self._cleanup()
            previous = (self._battery, self._charging, self.is_available, self.charging_available)
            self.last_error = result.get('error')
            self.is_available = self.last_error is None
            self._battery = result.get('battery', 0.0)
            self.charging_available = self.is_available and result.get('charging') is not None
            self._charging = bool(result.get('charging', False))
            self._next_poll = now + self.interval
            return previous != (self._battery, self._charging, self.is_available, self.charging_available)
        if now >= self._next_poll:
            context = mp.get_context('spawn')
            self._connection, sender = context.Pipe(duplex=False)
            self._process = context.Process(target=_worker, args=(sender,), daemon=True)
            self._started = now
            self._process.start()
            sender.close()
        return False

    def close(self):
        self._closed = True
        self._cleanup()

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--list', action='store_true')
    parser.add_argument('--json', action='store_true')
    args = parser.parse_args()
    try:
        if args.list:
            _, entries = interfaces()
            result = {'devices': [{k: str(v) if isinstance(v, bytes) else v for k, v in e.items()} for e in entries]}
            ok = bool(entries)
        else:
            with RazerHidProvider() as provider:
                provider.update(0)
                while provider._process is not None:
                    time.sleep(.02)
                    provider.update(0)
                ok = provider.is_available
                result = {'battery_percentage': round(provider.battery_percentage * 100) if ok else None,
                          'charging': provider.is_charging if provider.charging_available else None,
                          'error': provider.last_error}
    except Exception as exc:
        result, ok = {'error': str(exc)}, False
    print(json.dumps(result) if args.json else '\n'.join(f'{k}: {v}' for k, v in result.items()))
    return 0 if ok else 1


if __name__ == '__main__':
    raise SystemExit(main())
