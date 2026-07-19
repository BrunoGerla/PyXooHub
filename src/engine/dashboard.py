from engine.pixoo_driver import PixooDriver
from engine.widget import Widget
from engine.color import Color, Colors, ColorValue

class Dashboard:
    """
    A container that manages a collection of widgets.
    Handles updating, drawing, and lifecycle management of its children.
    """
    def __init__(self, widgets: list[Widget] | None = None, background_color: ColorValue = Colors.BLACK):
        self.widgets: list[Widget] = widgets or []
        self.background_color: Color = Color.parse(background_color)
        self._is_dirty = True

    @property
    def is_dirty(self) -> bool:
        return self._is_dirty or any(widget.is_dirty for widget in self.widgets)

    def mark_dirty(self):
        self._is_dirty = True

    def mark_clean(self):
        self._is_dirty = False
        for widget in self.widgets:
            widget.mark_clean()

    @property
    def widget_count(self) -> int:
        """
        Returns the total number of widgets in the entire tree.
        """
        return sum(w.widget_count for w in self.widgets)
        
    def add_widget(self, widget: Widget):
        """Adds a widget to the dashboard."""
        self.widgets.append(widget)
        self.mark_dirty()

    def remove_widget(self, widget: Widget):
        """Removes a specific widget from the dashboard."""
        if widget in self.widgets:
            self.widgets.remove(widget)
            self.mark_dirty()

    def clear_widgets(self):
        """Removes all widgets."""
        self.widgets.clear()
        self.mark_dirty()

    def update(self, dt: float) -> bool:
        """Updates all of the widgets inside the Dashboard."""
        changed = False
        for widget in self.widgets:
            changed = bool(widget.update(dt)) or changed

        if changed:
            self.mark_dirty()

        return changed

    def draw(self, driver: PixooDriver):
        """Draws all of the widgets onto the selected driver's buffer."""
        driver.fill(self.background_color)
        
        for widget in self.widgets:
            widget.draw(driver)

        self.mark_clean()


class ClockDashboard(Dashboard):
    """A clean, left-aligned clock and local-temperature dashboard."""

    BACKGROUND = Color(5, 9, 18)
    BRAND_COLOR = Color(82, 210, 255)
    TIME_COLOR = Color(245, 248, 255)
    DATE_COLOR = Color(125, 145, 170)
    TEMPERATURE_COLOR = Color(255, 188, 82)

    def __init__(self):
        # Imports live here to keep the base Dashboard class lightweight and to
        # avoid loading fonts/providers for dashboards that do not use them.
        from datetime import datetime

        import resources
        from providers.weather.weather_provider import WeatherProvider
        from utils.geo import LocationProvider
        from widgets.container import VerticalContainer
        from widgets.datetime import DateTimeWidget
        from widgets.gap import Gap
        from widgets.spacer import Spacer
        from widgets.text import TextWidget

        super().__init__(background_color=self.BACKGROUND)

        self.location = LocationProvider()
        self.weather = WeatherProvider(self.location)

        self.temperature = TextWidget(
            data_source=lambda: f"{self.weather.temperature:.0f}°C",
            update_interval=1.0,
            font=resources.small_font,
            color=self.TEMPERATURE_COLOR,
            name="LocalTemperature",
        )

        self.add_widget(VerticalContainer(
            x=0,
            y=0,
            width=64,
            fixed_height=64,
            padding=4,
            spacing=0,
            align="left",
            autosize=False,
            children=[
                TextWidget(
                    text="PYXOOHUB",
                    font=resources.medium_01,
                    color=self.BRAND_COLOR,
                    name="Brand",
                ),
                Gap(8),
                DateTimeWidget(
                    format="%H:%M:%S",
                    font=resources.medium_01,
                    color=self.TIME_COLOR,
                    update_interval=1.0,
                    name="Time",
                ),
                Gap(3),
                TextWidget(
                    data_source=lambda: datetime.now().strftime("%d-%m-%Y"),
                    font=resources.small_font,
                    color=self.DATE_COLOR,
                    update_interval=1.0,
                    name="Date",
                ),
                Spacer(),
                self.temperature,
            ],
            name="ClockLayout",
        ))

    def update(self, dt: float) -> bool:
        # Refresh the provider first so its TextWidget sees fresh data in this
        # same frame rather than one update interval later.
        weather_changed = self.weather.update(dt)
        widgets_changed = super().update(dt)
        return weather_changed or widgets_changed
