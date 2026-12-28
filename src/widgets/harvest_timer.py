from engine.color import Color, Colors
from providers.harvest import HarvestTimerProvider, TimerStatus
from widgets.blink import BlinkWidget


class HarvestTimerWidget(BlinkWidget):
    def __init__(self, provider: HarvestTimerProvider, *, blink_after_seconds: int = 0):
        super().__init__(x=59, y=3, width=3, height=3, color="#e58484",
                         interval=0.5, name="HarvestTimer")
        self.provider = provider
        self.blink_after_seconds = blink_after_seconds
        self.current_color = None
        self._blinking = False

    def update(self, dt: float) -> bool:
        status = self.provider.status
        color = None
        if status is TimerStatus.RUNNING:
            color = self.color
        elif status is TimerStatus.UNAVAILABLE:
            color = Color.parse(Colors.AMBER)
        blinking = (status is TimerStatus.RUNNING
                    and self.provider.running_seconds >= self.blink_after_seconds)
        if color != self.current_color or blinking != self._blinking:
            self.current_color = color
            self._blinking = blinking
            self.timer = 0
            self.is_on = True
            self.mark_dirty()
            return True
        return blinking and super().update(dt)
