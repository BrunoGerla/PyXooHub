from datetime import datetime

import config
from engine.dashboard import Dashboard
from engine.color import Colors, Color
from engine.theme import CATPPUCCIN, PHOSPHOR, Theme
import resources

# Widgets
from widgets.container import VerticalContainer, HorizontalContainer
from widgets.text import TextWidget
from widgets.datetime import DateTimeWidget
from widgets.bar import BarWidget
from widgets.spacer import Spacer
from widgets.gap import Gap
from widgets.harvest_timer import HarvestTimerWidget

from utils.geo import LocationProvider
from providers.harvest import HarvestClient, HarvestTimerProvider
from providers.weather.weather_provider import WeatherProvider

class CyberpunkDashboard(Dashboard):
    """Clock, compact peripheral gauges, and CPU/RAM/GPU system status."""

    def __init__(self, theme: Theme = PHOSPHOR):
        from providers.mouse_battery.razer_hid import RazerHidProvider
        from providers.system_monitor import SystemMonitorProvider

        super().__init__(theme=theme)
        self.system_colors = {
            None: self.theme.secondary,
            0: self.theme.accent,
            1: self.theme.warning,
            2: self.theme.critical,
        }
        self.location = LocationProvider()
        self.weather = WeatherProvider(self.location)
        self.mouse = RazerHidProvider()
        self.system = SystemMonitorProvider()
        self.system_header = TextWidget(
            data_source=lambda: self.system.status, x=2, y=2,
            font=resources.small_font, color=self.theme.secondary, name="SystemStatus",
        )
        self.add_widget(self.system_header)
        self.harvest = None
        if config.HARVEST_ACCOUNT_ID and config.HARVEST_ACCESS_TOKEN:
            client = HarvestClient(config.HARVEST_ACCOUNT_ID, config.HARVEST_ACCESS_TOKEN)
            self.harvest = HarvestTimerProvider(client)
            self.add_widget(HarvestTimerWidget(
                self.harvest, blink_after_seconds=config.HARVEST_BLINK_AFTER_MINUTES * 60,
            ))
        self.add_widget(BarWidget(x=0, y=9, width=64, height=1,
                                 percentage=1, color=self.theme.divider, outline=False))
        self.clock_box = HorizontalContainer(
            y=20, spacing=1, align="bottom", name="ClockBox",
            children=[
                DateTimeWidget(font=resources.medium_01, color=self.theme.primary,
                               format="%H:%M", name="ClockTime"),
                DateTimeWidget(font=resources.small_font, color=self.theme.secondary,
                               format=":%S", name="ClockSeconds"),
            ],
        )
        self.clock_date = TextWidget(
            font=resources.small_font, color=self.theme.secondary,
            data_source=lambda: datetime.now().strftime("%d %b").upper(),
            name="ClockDate",
        )
        self._position_clock()
        self.add_widget(self.clock_box)
        self.add_widget(self.clock_date)
        self.temperature_bar = BarWidget(
            x=2, y=15, width=5, height=29, color=self.theme.accent,
            outline=True, outline_color=self.theme.outline,
            data_source=lambda: self.weather.temperature / 40,
            name="TemperatureBar",
        )
        self.battery_bar = BarWidget(
            x=57, y=15, width=5, height=29, color=self.theme.accent,
            outline=True, outline_color=self.theme.outline,
            data_source=lambda: self.mouse.battery_percentage if self.mouse.is_available else 0,
            name="BatteryBar",
        )
        self.add_widget(self.temperature_bar)
        self.add_widget(self.battery_bar)
        self.add_widget(TextWidget(
            x=10, y=39, font=resources.small_font, color=self.theme.accent,
            data_source=lambda: f"{self.weather.temperature:.0f}°C", name="TemperatureValue",
        ))
        self.battery_text = TextWidget(
            y=39, font=resources.small_font, color=self.theme.accent,
            data_source=lambda: f"{self.mouse.battery_percentage * 100:.0f}%"
            if self.mouse.is_available else "--%", name="BatteryValue",
        )
        self.battery_text.x = 54 - self.battery_text.width
        self.add_widget(self.battery_text)
        self.add_widget(BarWidget(
            x=2, y=46, width=60, height=1, percentage=1, outline=False,
            color=self.theme.divider, name="SystemDivider",
        ))
        self.system_bars = {}
        self.system_labels = {}
        self._system_label_elapsed = 0.0
        for metric, x in zip(('cpu', 'ram', 'gpu'), (2, 23, 44)):
            label = TextWidget(text=metric.upper(), y=50, font=resources.small_font,
                               color=self.system_colors[None], name=f"{metric.upper()}Label")
            label.x = x + (18 - label.width) // 2
            bar = BarWidget(x=x, y=58, width=18, height=4, percentage=0,
                            color=self.system_colors[None], outline=True,
                            outline_color=self.theme.outline, name=f"{metric.upper()}Bar")
            self.system_bars[metric] = bar
            self.system_labels[metric] = label
            self.add_widget(label)
            self.add_widget(bar)

    def _position_clock(self):
        self.clock_box.x = (64 - self.clock_box.width) // 2
        self.clock_box.reposition()
        self.clock_date.y = self.clock_box.y + self.clock_box.height + 2
        self.clock_date.x = (64 - self.clock_date.width) // 2

    def update(self, dt: float) -> bool:
        weather_changed = self.weather.update(dt)
        mouse_changed = self.mouse.update(dt)
        system_changed = self.system.update(dt)
        if self.harvest is not None:
            self.harvest.update(dt)
        self._system_label_elapsed = min(3, self._system_label_elapsed + max(0, dt))
        show_names = self._system_label_elapsed < 3
        labels_changed = False
        for metric, bar in self.system_bars.items():
            value = getattr(self.system.sample, metric)
            color = self.system_colors[self.system.states[metric].level]
            bar.default_color = color
            bar.set_percentage(value if value is not None else 0)
            label = self.system_labels[metric]
            text = metric.upper() if show_names else (
                f"{value * 100:.0f}%" if value is not None else "--%"
            )
            if label.text != text:
                label.text = text
                label.mark_dirty()
                labels_changed = True
            label.x = bar.x + (bar.width - label.width) // 2
            label.current_color = color
        status_color = {
            'SYS.OK': self.theme.accent,
            'SYS.BUSY': self.system_colors[1],
            'SYS.HIGH': self.system_colors[2],
        }.get(self.system.status, self.system_colors[None])
        self.system_header.current_color = status_color
        if self.system_header.text != self.system.status:
            self.system_header.text = self.system.status
            self.system_header.mark_dirty()
        widgets_changed = super().update(dt)
        self._position_clock()
        self.battery_text.x = 54 - self.battery_text.width
        return weather_changed or mouse_changed or system_changed or labels_changed or widgets_changed

    def close(self):
        if self.harvest is not None:
            self.harvest.close()
        try:
            self.system.close()
        finally:
            self.mouse.close()


def build_cyberpunk_dashboard(theme: Theme = CATPPUCCIN) -> Dashboard:
    return CyberpunkDashboard(theme=theme)


class TutorialDashboard(Dashboard):
    """
    A minimalistic dashboard showcasing the layout engine.
    Features a styled header, side-by-side data widgets, and a footer bar.
    """
    
    # --- THEME / PALETTE ---
    BG_COLOR       = Color(15, 15, 20)  # Dark grey/blue
    HEADER_BG      = Color(40, 40, 55)  # Distinct, lighter background for the header
    HEADER_COLOR   = Colors.CYAN        # Cyan looks great against dark blue
    CLOCK_COLOR    = Colors.WHITE
    TEMP_COLOR     = Colors.YELLOW
    FOOTER_TEXT    = Color(100, 100, 100) # Dim grey for footer text

    def __init__(self, theme: Theme | None = None):
        # Apply background color from palette
        super().__init__(background_color=self.BG_COLOR if theme is None else None, theme=theme)

        # --- 1. INITIALIZE PROVIDERS ---
        self.location = LocationProvider()
        self.weather = WeatherProvider(self.location)

        # --- 2. CREATE WIDGETS ---
        # Header & Main Data
        self.header_label = TextWidget(text="PYXOOHUB", color=theme.accent if theme else self.HEADER_COLOR, name="HeaderText")
        self.clock = DateTimeWidget(format="%H:%M", font=resources.medium_01, color=theme.primary if theme else self.CLOCK_COLOR, name="Clock")
        self.temp_label = TextWidget(data_source=lambda: f"{self.weather.temperature:.1f}°C", color=theme.accent if theme else self.TEMP_COLOR, name="Temp")
        
        # Footer Widgets (Showcasing the BarWidget!)
        self.footer_label = TextWidget(text="SYS", color=theme.secondary if theme else self.FOOTER_TEXT, name="FooterLabel")
        self.sys_bar = BarWidget(
            width=39, 
            height=5, 
            percentage=0.65,      # Static for the tutorial, but could be tied to a data_source!
            color=theme.accent if theme else Colors.GREEN,
            outline=True, 
            outline_color=theme.outline if theme else Color(50, 50, 50),
            name="SysBar"
        )

        # --- 3. ASSEMBLE LAYOUT ---
        
        # Top Header Bar
        header_bar = HorizontalContainer(
            width=64, height=11, color=theme.divider if theme else self.HEADER_BG, align="center",
            children=[Spacer(), self.header_label, Spacer()], name="HeaderBar"
        )

        # Middle Data Row
        data_row = HorizontalContainer(
            width=64, align="center",
            children=[Spacer(), self.clock, Spacer(), self.temp_label, Spacer()], name="DataRow"
        )

        # Bottom Footer Row
        footer_row = HorizontalContainer(
            width=64, height=9, align="center", padding=2, spacing=4, autosize=False,
            children=[Spacer(), self.footer_label, self.sys_bar, Spacer()], name="FooterRow"
        )

        # Main Vertical Stack
        main_layout = VerticalContainer(
            width=64, autosize=False, spacing=0,
            children=[
                header_bar,
                Gap(10),           # Hardcoded distance from header to data
                data_row,
                Spacer(),          # <--- Pushes the footer_row firmly to the bottom!
                footer_row
            ], name="MainLayout"
        )

        # --- 4. ADD TO DASHBOARD ---
        self.add_widget(main_layout)

    def update(self, dt: float) -> bool:
        weather_changed = self.weather.update(dt)
        widgets_changed = super().update(dt)
        return weather_changed or widgets_changed

class DailyGlanceDashboard(Dashboard):
    """Time, date, local temperature, and progress through the local day."""

    BACKGROUND = Color(5, 9, 18)
    TIME_COLOR = Color(245, 248, 255)
    DATE_COLOR = Color(125, 145, 170)
    ACCENT_COLOR = Color(82, 210, 255)

    def __init__(self, theme: Theme | None = None):
        super().__init__(background_color=self.BACKGROUND if theme is None else None, theme=theme)
        self.location = LocationProvider()
        self.weather = WeatherProvider(self.location)
        self.add_widget(DateTimeWidget(
            x=4, y=8, format="%H:%M", font=resources.medium_01,
            color=theme.primary if theme else self.TIME_COLOR, name="Time",
        ))
        self.add_widget(DateTimeWidget(
            x=4, y=23, format="%d-%m-%Y", font=resources.small_font,
            color=theme.secondary if theme else self.DATE_COLOR, name="Date",
        ))
        self.add_widget(TextWidget(
            x=4, y=37, data_source=lambda: f"{self.weather.temperature:.0f}°C",
            font=resources.small_font, color=theme.accent if theme else self.ACCENT_COLOR,
            name="LocalTemperature",
        ))
        self.add_widget(BarWidget(
            x=4, y=57, width=56, height=3, outline=False,
            color=theme.accent if theme else self.ACCENT_COLOR, data_source=self.day_progress,
            name="DayProgress",
        ))

    @staticmethod
    def day_progress():
        from datetime import datetime

        now = datetime.now()
        return (now.hour * 3600 + now.minute * 60 + now.second) / 86400

    def update(self, dt: float) -> bool:
        weather_changed = self.weather.update(dt)
        widgets_changed = super().update(dt)
        return weather_changed or widgets_changed


DEFAULT_DASHBOARDS = {
    "Daily Glance": DailyGlanceDashboard,
    "CyberPunk": build_cyberpunk_dashboard,
    "Tutorial Dashboard": TutorialDashboard
}
