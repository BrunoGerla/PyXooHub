"""Construction-time dashboard palettes, with colours named by visual role."""

from dataclasses import dataclass

from engine.color import Color


@dataclass(frozen=True)
class Theme:
    background: Color
    primary: Color
    secondary: Color
    accent: Color
    outline: Color
    divider: Color
    warning: Color
    critical: Color


DEFAULT_THEME = Theme(
    background=Color(0, 0, 0),
    primary=Color(255, 255, 255),
    secondary=Color(150, 150, 150),
    accent=Color(0, 255, 255),
    outline=Color(50, 50, 50),
    divider=Color(30, 55, 75),
    warning=Color(255, 188, 82),
    critical=Color(255, 70, 95),
)

PHOSPHOR = Theme(
    background=Color(0, 0, 0),
    primary=Color(190, 255, 195),
    secondary=Color(65, 120, 78),
    accent=Color(70, 200, 105),
    outline=Color(18, 45, 26),
    divider=Color(12, 35, 20),
    warning=Color(255, 188, 82),
    critical=Color(255, 70, 95),
)

# Catppuccin Mocha: https://github.com/catppuccin/palette/blob/main/palette.json
CATPPUCCIN = Theme(
    background=Color.from_hex('#1e1e2e'),
    primary=Color.from_hex('#cdd6f4'),
    secondary=Color.from_hex('#a6adc8'),
    accent=Color.from_hex('#cba6F7'),
    outline=Color.from_hex('#45475a'),
    divider=Color.from_hex('#313244'),
    warning=Color.from_hex('#f9e2af'),
    critical=Color.from_hex('#f38ba8'),
)
