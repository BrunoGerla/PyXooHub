from contextlib import ExitStack
from dataclasses import replace
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from engine.color import Color
from engine.dashboard import Dashboard
from engine.theme import CATPPUCCIN, DEFAULT_THEME, PHOSPHOR
from providers.system_monitor import SystemSample


class ThemeTests(unittest.TestCase):
    def setUp(self):
        stack = ExitStack()
        self.addCleanup(stack.close)
        stack.enter_context(patch('config.HARVEST_ACCOUNT_ID', ''))
        stack.enter_context(patch('default_dashboards.LocationProvider'))
        stack.enter_context(patch(
            'default_dashboards.WeatherProvider',
            return_value=SimpleNamespace(temperature=20, update=lambda dt: False),
        ))
        mouse = stack.enter_context(patch('providers.mouse_battery.razer_hid.RazerHidProvider'))
        mouse.return_value.update.return_value = False
        mouse.return_value.battery_percentage = .86
        mouse.return_value.is_available = True

    def test_base_defaults_and_background_override(self):
        self.assertIs(Dashboard().theme, DEFAULT_THEME)
        self.assertEqual(Dashboard().background_color, Color(0, 0, 0))
        self.assertEqual(Dashboard(theme=CATPPUCCIN).background_color, CATPPUCCIN.background)
        dashboard = Dashboard([], '#123456', theme=CATPPUCCIN)
        self.assertIs(dashboard.theme, CATPPUCCIN)
        self.assertEqual(dashboard.background_color, Color(18, 52, 86))

    def test_explicit_phosphor_palette(self):
        from default_dashboards import build_cyberpunk_dashboard

        dashboard = build_cyberpunk_dashboard(theme=PHOSPHOR)
        self.addCleanup(dashboard.close)
        self.assertIs(dashboard.theme, PHOSPHOR)
        self.assertEqual(dashboard.clock_box.children[0].current_color, Color(190, 255, 195))
        self.assertEqual(dashboard.temperature_bar.current_color, Color(70, 200, 105))
        self.assertEqual(dashboard.clock_date.current_color, Color(65, 120, 78))

    def test_custom_theme_static_and_dynamic_roles(self):
        from default_dashboards import build_cyberpunk_dashboard

        custom = replace(CATPPUCCIN, accent=Color(1, 200, 210))
        dashboard = build_cyberpunk_dashboard(theme=custom)
        self.addCleanup(dashboard.close)
        self.assertIs(dashboard.theme, custom)
        self.assertEqual(dashboard.background_color, custom.background)
        self.assertEqual(dashboard.clock_box.children[0].current_color, custom.primary)
        self.assertEqual(dashboard.clock_box.children[1].current_color, custom.secondary)
        self.assertEqual(dashboard.clock_date.current_color, custom.secondary)
        self.assertEqual(dashboard.temperature_bar.current_color, custom.accent)
        self.assertEqual(dashboard.battery_bar.outline_color, custom.outline)
        divider = next(w for w in dashboard.widgets if w.name == 'SystemDivider')
        self.assertEqual(divider.current_color, custom.divider)
        self.assertEqual(dashboard.system_labels['cpu'].current_color, custom.secondary)
        dashboard.system.sample = SystemSample(.99, .70, None, 1)
        dashboard.system._received = True
        for key, level in [('cpu', 2), ('ram', 1), ('gpu', None)]:
            dashboard.system.states[key].level = level
        with patch.object(dashboard.system, 'update', return_value=False):
            dashboard.update(3)
        self.assertEqual(dashboard.system_header.current_color, custom.critical)
        self.assertEqual(dashboard.system_bars['cpu'].current_color, custom.critical)
        self.assertEqual(dashboard.system_bars['ram'].current_color, custom.warning)
        self.assertEqual(dashboard.system_labels['gpu'].current_color, custom.secondary)
        other = build_cyberpunk_dashboard(theme=PHOSPHOR)
        self.addCleanup(other.close)
        self.assertEqual(other.system_colors[0], PHOSPHOR.accent)
        self.assertNotEqual(other.system_colors[0], custom.accent)

    def test_other_builtins_preserve_defaults_and_accept_theme(self):
        from default_dashboards import DailyGlanceDashboard, TutorialDashboard

        daily = DailyGlanceDashboard()
        self.assertEqual(daily.background_color, daily.BACKGROUND)
        self.assertEqual(daily.widgets[0].current_color, daily.TIME_COLOR)
        themed = DailyGlanceDashboard(theme=CATPPUCCIN)
        self.assertEqual(themed.background_color, CATPPUCCIN.background)
        self.assertEqual(themed.widgets[0].current_color, CATPPUCCIN.primary)
        self.assertEqual(themed.widgets[2].current_color, CATPPUCCIN.accent)
        tutorial = TutorialDashboard()
        self.assertEqual(tutorial.clock.current_color, tutorial.CLOCK_COLOR)
        themed = TutorialDashboard(theme=PHOSPHOR)
        self.assertEqual(themed.background_color, PHOSPHOR.background)
        self.assertEqual(themed.clock.current_color, PHOSPHOR.primary)
        self.assertEqual(themed.sys_bar.outline_color, PHOSPHOR.outline)


if __name__ == '__main__':
    unittest.main()
