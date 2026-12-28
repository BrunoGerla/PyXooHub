import plistlib
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

from providers.system_monitor import (
    LoadState, SystemMonitorProvider, SystemSample, collect_sample, gpu_usage,
)


class SystemMonitorTests(unittest.TestCase):
    def test_overall_gpu_counter_only(self):
        data = plistlib.dumps([{'PerformanceStatistics': {
            'Device Utilization %': 86, 'Device Unit 0 Utilization %': 99,
            'Device Utilization % at cur p-state': 91,
        }}])
        self.assertEqual(gpu_usage(data), .86)
        self.assertIsNone(gpu_usage(plistlib.dumps([{}])))
        with self.assertRaises(ValueError):
            gpu_usage(plistlib.dumps([{'PerformanceStatistics': {'Device Utilization %': 101}}]))

    def test_sustained_load_and_recovery(self):
        state = LoadState()
        state.update(.99, 0)
        state.update(.99, 8)
        self.assertEqual(state.level, 0)
        state.update(.99, 10)
        self.assertEqual(state.level, 2)
        state.update(.92, 12)
        self.assertEqual(state.level, 2)
        state.update(.70, 14)
        state.update(.70, 24)
        self.assertEqual(state.level, 0)
        state.update(None, 26)
        self.assertIsNone(state.level)

    def test_pressure_not_ram_occupancy(self):
        provider = SystemMonitorProvider()
        provider._thread = Mock()  # Inject samples without starting hardware polling.
        def publish(sample, now):
            provider._results.put_nowait((now, sample))
            with patch('providers.system_monitor.time.monotonic', return_value=now):
                return provider.update(2)
        self.assertEqual(provider.status, 'SYS.WAIT')
        self.assertTrue(publish(SystemSample(.1, .99, .1, 0), 0))
        self.assertEqual(provider.status, 'SYS.OK')
        publish(SystemSample(.1, .99, .1, 2), 2)
        publish(SystemSample(.1, .99, .1, 2), 12)
        self.assertEqual(provider.status, 'SYS.HIGH')
        publish(SystemSample(.1, .99, None, 2), 14)
        self.assertEqual(provider.status, 'SYS.HIGH')
        publish(SystemSample(.1, .5, None, None), 16)
        self.assertEqual(provider.status, 'SYS.PART')
        provider.close()
        provider.close()
        self.assertFalse(provider.update(2))

    def test_amber_and_no_flicker_on_brief_spike(self):
        state = LoadState()
        state.update(.85, 0)
        state.update(.4, 2)
        self.assertEqual(state.level, 0)
        state.update(.85, 4)
        state.update(.85, 14)
        self.assertEqual(state.level, 1)
        state.update(.77, 16)
        self.assertEqual(state.level, 1)

    def test_stale_data_becomes_unknown(self):
        provider = SystemMonitorProvider()
        provider._thread = Mock()
        provider._results.put_nowait((0, SystemSample(.2, .3, .4, 0)))
        with patch('providers.system_monitor.time.monotonic', return_value=10):
            provider.update(2)
        self.assertEqual(provider.status, 'SYS.PART')
        self.assertIsNone(provider.sample.gpu)

    def test_mac_command_failures_preserve_cpu_and_ram(self):
        psutil = SimpleNamespace(cpu_percent=lambda interval: 25,
                                 virtual_memory=lambda: SimpleNamespace(percent=70))
        with patch('providers.system_monitor.sys.platform', 'darwin'), patch(
            'providers.system_monitor._command', side_effect=OSError('unavailable')
        ):
            self.assertEqual(collect_sample(psutil), SystemSample(.25, .7, None, None))


class CyberpunkLayoutTests(unittest.TestCase):
    def test_footer_layout_states_and_cleanup(self):
        with patch('config.HARVEST_ACCOUNT_ID', ''), patch(
            'default_dashboards.LocationProvider',
        ), patch(
            'default_dashboards.WeatherProvider',
            return_value=SimpleNamespace(temperature=-12, update=lambda dt: False)
        ), patch('providers.mouse_battery.razer_hid.RazerHidProvider') as factory:
            mouse = factory.return_value
            mouse.update.return_value = False
            mouse.is_available = True
            mouse.battery_percentage = 1
            from default_dashboards import CyberpunkDashboard
            dashboard = CyberpunkDashboard()
            dashboard.system._thread = Mock()
            now = 100
            dashboard.system._results.put_nowait((now, SystemSample(.25, .70, .5, 0)))
            with patch('providers.system_monitor.time.monotonic', return_value=now):
                dashboard.update(2)
            self.assertEqual(dashboard.system_header.text, 'SYS.OK')
            self.assertEqual(dashboard.system_bars['ram'].percentage, .7)
            widgets = dashboard.widgets + dashboard.clock_box.children
            for widget in widgets:
                self.assertGreaterEqual(widget.x, 0)
                self.assertGreaterEqual(widget.y, 0)
                self.assertLessEqual(widget.x + widget.width, 64)
                self.assertLessEqual(widget.y + widget.height, 64)
            footer = [w for w in dashboard.widgets if w.y >= 46]
            for i, a in enumerate(footer):
                for b in footer[i + 1:]:
                    overlap = (a.x < b.x + b.width and b.x < a.x + a.width
                               and a.y < b.y + b.height and b.y < a.y + a.height)
                    self.assertFalse(overlap, (a.name, b.name))
            dashboard.close()
            mouse.close.assert_called_once()
            self.assertTrue(dashboard.system._closed)


if __name__ == '__main__':
    unittest.main()
