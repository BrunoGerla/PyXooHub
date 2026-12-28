# PyXooHub

A modular **operating hub** for the Divoom Pixoo 64, built in Python.
This project will turn the Pixoo into a smart dashboard.

## Getting started

* Python 3.10+
* A Divoom Pixoo 64 on the same Wi-Fi network

### Installation

1. Clone the repo.
2. Create a `.env` file with `PIXOO_IP=192.168.x.x`.
3. Run `pip install -r requirements.txt`.
4. Run `python app.py`.

## Roadmap & To-Do List

### Phase 1: Core Engine [COMPLETE]

* [x] Basic Project Structure
* [x] Logging system (console + file)
* [x] Create robust connection function
* [x] Fonts: A generic font system

### Phase 2: The UI engine [IN PROGRESS]

* [x] Base {Widget} class
* [x] **Resources**: Add resources.py where we can store fonts centrally
* [x] **TextWidget**: A simple widget for static labels
* [x] **MediumFont**: Add a medium sized (7 high?) font.
* [x] **Colors**: Centralized color class.
* [x] **Granular Bar Dimming**: Sub-pixel accuracy for smooth bars.
* [ ] **Detailed Padding**: Add the ability to set spefici padding for every direction.
* [ ] **Effects system**: A new addition to widgets that allows  for things like blinking lights based on set conditions
* [ ] **ImageWidget**: Support for drawing icons
* [x] **Container**: A widget that holds other widgets (for centering/grouping)

### Phase 3: Data Layer (Inplementing Data and API's)

* [x] **Update Interval**: Modify widgets to have a 'update()' method seperate from 'draw()'
* [x] **Dashboard Class**: Splitting the dashboard logic and the app.
* [ ] **Optimize**: Add async pushing.
* [ ] **AppClass**: Create a proper Engine class to wrap the main loop.

## Razer battery on macOS

The battery provider supports the DeathAdder V2 Pro dongle
(`1532:007D`) without Synapse. Install project dependencies with `uv sync`.

From the project directory:

```sh
PYTHONPATH=src uv run python -m providers.mouse_battery.razer_hid --list
PYTHONPATH=src uv run python -m providers.mouse_battery.razer_hid --json
```

The diagnostic does not use the Pixoo or require `.env`. Exit code 0 means a
successful reading (or matching device list); 1 means unavailable or an error.
If macOS denies HID access, check Privacy & Security > Input Monitoring for your
terminal/Python launcher, then restart it. Keep the mouse awake during testing.

Use `RazerHidProvider` as a context manager, call `update(dt)` on every tick,
and read `battery_percentage` (0–1) only when `is_available` is true.
`charging_available` separately indicates whether `is_charging` is known.
Call `close()` on teardown. Queries run in a spawned process, bounded to five
seconds, every 30 seconds. Scripts constructing a provider must use Python's
`if __name__ == '__main__':` guard. No dashboards are changed automatically.

Protocol references: [RazeCLI](https://github.com/compilererrors/RazeCLI) and
[OpenRazer](https://github.com/openrazer/openrazer). This implementation sends
only battery and charging queries; it does not change mouse settings.

## Harvest timer on CyberPunk

Create a [Harvest personal access token](https://id.getharvest.com/developers)
and add it and the corresponding account ID to your local `.env`:

```dotenv
HARVEST_ACCOUNT_ID=your_account_id
HARVEST_ACCESS_TOKEN=your_personal_access_token
```

Restart PyXooHub and select CyberPunk. The top-right dot blinks red while your
timer is running and disappears when Harvest confirms it has stopped. A steady
amber dot means Harvest status is unavailable. The dashboard reads your timer
in the background about every 10 seconds, including timers left on overnight.

Set `HARVEST_BLINK_AFTER_MINUTES=90` for a steady red dot that starts blinking
after 90 minutes. If Harvest omits the start timestamp, the delay starts when
PyXooHub first sees that timer. The default of `0` blinks immediately.

## CyberPunk system footer

CyberPunk shows CPU, RAM, and GPU bars from left to right. Labels show metric
names for the first three seconds after startup, then stay on percentages
(`--%` when unavailable), while bars remain visible. CPU/GPU fills show
utilization; RAM fill shows occupancy based on available memory, while its colour
reflects macOS memory pressure. A background worker samples every two seconds;
GPU and pressure commands have one-second timeouts and never run in the render loop.

CPU/GPU turn amber at 80% and red at 95% after ten seconds of sustained load.
Recovery uses 75%/90% thresholds and the same ten-second dwell to avoid flicker.
RAM uses normal/warning/critical pressure, also with a ten-second dwell.
The header summarizes the worst state: `SYS.OK`, `SYS.BUSY`, or `SYS.HIGH`.
`SYS.WAIT` means no sample yet; `SYS.PART` means a reading is unavailable
(unless another metric is red). Unavailable bars are grey; samples expire after
six seconds. GPU and pressure reporting currently target macOS; other platforms
can still show CPU/RAM occupancy with partial status. The former decorative
heartbeat has been removed. Short temperature and battery gauges leave room
for this footer.

## Dashboard themes

`Theme` in `engine.theme` groups colours by purpose: `background`, `primary`,
`secondary`, `accent`, `outline`, `divider`, `warning`, and `critical`.
Presets include `DEFAULT_THEME`, `PHOSPHOR`, and `CATPPUCCIN`
([Catppuccin Mocha palette](https://github.com/catppuccin/palette/blob/main/palette.json)).

```python
from dataclasses import replace
from functools import partial

from default_dashboards import CyberpunkDashboard
from engine.color import Color
from engine.theme import CATPPUCCIN, PHOSPHOR

dashboard = CyberpunkDashboard(theme=CATPPUCCIN)
custom_theme = replace(PHOSPHOR, accent=Color(100, 220, 130))

# In your local dashboards.py registry, to change the CLI's CyberPunk preset:
CUSTOM_DASHBOARDS = {
    "CyberPunk": partial(CyberpunkDashboard, theme=custom_theme),
}
```

CyberPunk defaults to phosphor. Daily Glance, Tutorial, and the local clocks
accept an optional theme, retaining their previous colours when omitted.
The base `Dashboard(theme=...)` stores `self.theme` and uses its background;
an explicit `background_color` takes precedence. Custom dashboards map widget
colours to roles such as `self.theme.primary` themselves; existing widgets are
not automatically recoloured. Themes apply at construction, not at runtime.
Use `dataclasses.replace` with new `Color` objects to customise a preset rather
than mutating a preset's colour objects.
