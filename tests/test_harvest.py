from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import requests

from engine.color import Color, Colors
from default_dashboards import CyberpunkDashboard
from providers.harvest import HarvestClient, HarvestTimer, HarvestTimerProvider, TimerStatus
from widgets.harvest_timer import HarvestTimerWidget


class HarvestClientTests(unittest.TestCase):
    @patch("providers.harvest.requests.get")
    def test_running_query_is_scoped_to_current_user_and_includes_earlier_dates(self, get):
        user = Mock(status_code=200)
        user.json.return_value = {"id": 42}
        running = Mock(status_code=200)
        running.json.return_value = {"time_entries": [{
            "id": 123, "is_running": True, "timer_started_at": "2026-12-27T23:15:00Z",
        }]}
        stopped = Mock(status_code=200)
        stopped.json.return_value = {"time_entries": []}
        get.side_effect = [user, running, stopped]
        client = HarvestClient("account", "token")

        timer = client.get_running_timer()
        self.assertEqual(timer.entry_id, 123)
        self.assertEqual(timer.started_at.isoformat(), "2026-12-27T23:15:00+00:00")
        self.assertIsNone(client.get_running_timer())
        self.assertEqual(get.call_count, 3)
        self.assertTrue(get.call_args_list[0].args[0].endswith("/users/me"))
        for call in get.call_args_list[1:]:
            self.assertTrue(call.args[0].endswith("/time_entries"))
            self.assertEqual(call.kwargs["params"], {
                "user_id": 42, "is_running": "true", "per_page": 1,
            })
            self.assertEqual(call.kwargs["headers"]["Harvest-Account-Id"], "account")


class HarvestTimerProviderTests(unittest.TestCase):
    def test_polling_handles_rate_limit_and_recovers(self):
        response = requests.Response()
        response.status_code = 429
        response.headers["Retry-After"] = "45"
        client = Mock()
        client.get_running_timer.side_effect = [
            HarvestTimer(1, None), requests.HTTPError(response=response), None,
        ]
        provider = HarvestTimerProvider(client)
        with patch("providers.harvest.Thread") as thread, patch(
            "providers.harvest.time.monotonic", return_value=100,
        ) as clock:
            thread.side_effect = lambda *, target, **kwargs: SimpleNamespace(start=target)
            self.assertFalse(provider.update(0))
            self.assertTrue(provider.update(0))
            self.assertIs(provider.status, TimerStatus.RUNNING)

            clock.return_value = 110
            self.assertEqual(provider.running_seconds, 10)
            provider.update(0)
            self.assertTrue(provider.update(0))
            self.assertIs(provider.status, TimerStatus.UNAVAILABLE)

            clock.return_value = 154
            provider.update(0)
            self.assertEqual(client.get_running_timer.call_count, 2)
            clock.return_value = 155
            provider.update(0)
            self.assertTrue(provider.update(0))
            self.assertIs(provider.status, TimerStatus.STOPPED)
            provider.close()
            clock.return_value = 200
            self.assertFalse(provider.update(0))
            self.assertEqual(client.get_running_timer.call_count, 3)


class HarvestTimerWidgetTests(unittest.TestCase):
    def test_cyberpunk_displays_and_clears_the_timer(self):
        provider = Mock(status=TimerStatus.WAITING, running_seconds=0)
        with patch("config.HARVEST_ACCOUNT_ID", "account"), patch(
            "config.HARVEST_ACCESS_TOKEN", "token",
        ), patch("config.HARVEST_BLINK_AFTER_MINUTES", 0), patch(
            "default_dashboards.HarvestTimerProvider", return_value=provider,
        ), patch("default_dashboards.LocationProvider"), patch(
            "default_dashboards.WeatherProvider",
            return_value=SimpleNamespace(temperature=15, update=lambda dt: False),
        ), patch("providers.mouse_battery.razer_hid.RazerHidProvider") as mouse, patch(
            "providers.system_monitor.SystemMonitorProvider",
        ) as system:
            mouse.return_value.is_available = False
            system.return_value.status = "SYS.WAIT"
            for metric in ("cpu", "ram", "gpu"):
                setattr(system.return_value.sample, metric, None)
                system.return_value.states[metric].level = None
            dashboard = CyberpunkDashboard()
            try:
                provider.update.side_effect = lambda dt: setattr(provider, "status", TimerStatus.RUNNING)
                dashboard.update(0)
                driver = Mock()
                dashboard.draw(driver)
                driver.set_pixel.assert_any_call(59, 3, Color.from_hex("#e58484"))

                provider.update.side_effect = lambda dt: setattr(provider, "status", TimerStatus.STOPPED)
                dashboard.update(0)
                self.assertTrue(dashboard.is_dirty)
                driver.reset_mock()
                dashboard.draw(driver)
                self.assertFalse(any(call.args[:2] == (59, 3) for call in driver.set_pixel.call_args_list))
            finally:
                dashboard.close()
            provider.close.assert_called_once()

    def test_blink_delay_and_unavailable_indicator(self):
        provider = Mock(status=TimerStatus.WAITING, running_seconds=0)
        widget = HarvestTimerWidget(provider, blink_after_seconds=60)
        driver = Mock()
        widget.draw(driver)
        driver.set_pixel.assert_not_called()

        provider.status = TimerStatus.RUNNING
        self.assertTrue(widget.update(0))
        self.assertEqual(widget.current_color, Color.from_hex("#e58484"))
        self.assertFalse(widget.update(1))
        self.assertTrue(widget.is_on)
        provider.running_seconds = 60
        self.assertTrue(widget.update(0))
        self.assertFalse(widget.update(0.25))
        self.assertTrue(widget.is_on)
        self.assertTrue(widget.update(0.25))
        self.assertFalse(widget.is_on)
        self.assertTrue(widget.update(0.5))
        self.assertTrue(widget.is_on)

        provider.status = TimerStatus.UNAVAILABLE
        self.assertTrue(widget.update(0))
        self.assertEqual(widget.current_color, Colors.AMBER)
        self.assertTrue(widget.is_on)
        self.assertFalse(widget.update(1))

        provider.status = TimerStatus.STOPPED
        self.assertTrue(widget.update(0))
        widget.draw(driver)
        driver.set_pixel.assert_not_called()
