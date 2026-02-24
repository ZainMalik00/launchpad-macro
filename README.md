# Launchpad Macro Keyboard

Turn your Novation Launchpad into a macro keyboard! You can launch apps, run scripts or commands, with LED feedback and idle animations. Made with Cursor AI.

## Features

- **Macro keyboard** — Map grid buttons to apps, scripts, or shell commands
- **LED feedback** — Mapped buttons light up; idle animations (rainbow, wave, radial, pulse)
- **Toggle mode** — System tray icon and **Ctrl+Shift+L** to turn macros on/off (e.g. use FL Studio when off)
- **Macro Designer** — GUI to pick buttons and edit `config.json` visually
- **Device support** — Launchpad type (Mini, MK2, Pro, X) chosen once and stored in config

## Requirements

- Python 3.7+
- Novation Launchpad (Mini, MK2, Pro, or X)
- Windows 10/11 (or Linux/macOS with MIDI support)

## Quick Start

1. **Setup** (once):
   ```bash
   python setup.py
   ```
   This creates a `venv` and installs dependencies.

2. **Run**:
   ```bash
   run.bat        # Windows
   ./run.sh       # Linux/Mac
   ```
   Or: activate `venv` then `python main.py`.

3. On first run you’ll be asked to pick your Launchpad model. Edit `config.json` for button mappings (or use the Macro Designer).

## Configuration

Edit `config.json` in the project root.

- **`launchpad_type`** — `"mini"`, `"mk2"`, `"pro"`, or `"x"` (set on first run or change here).
- **`macros`** — Keys are button IDs (0–63 for 8×8 grid; layout depends on model). Each entry:

| Type      | Fields | Example |
|-----------|--------|--------|
| `app`     | `path`, `name` | Launch an executable |
| `script`  | `path`, `name`, optional `args` | Run a script (.bat, .py, etc.) |
| `command` | `command`, `name` | Shell command (e.g. `explorer`, `notepad`) |

- **`colors`** — Optional velocity (0–127) for `default`, `app`, `script`, `command`. Per-macro `color` can be hex (e.g. `"#386826"`).
- **`animations.modes`** — Idle animation list: `"rainbow"`, `"wave_horizontal"`, `"wave_vertical"`, `"radial"`, `"pulse"`. Cycle with the mode button.

**Grid layout (8×8):** Bottom row = notes 11–18, next row 21–28, etc. Check `launchpad_configs/*.json` for your model’s control rows/columns.

## Macro Designer

Visual editor for button mappings and config:

```bash
run_designer.bat   # Windows
./run_designer.sh  # Linux/Mac
```

## Usage

- **Activate/Deactivate:** Tray menu or **Ctrl+Shift+L**. Green tray icon = active; gray = inactive (Launchpad free for other apps).
- **Exit:** Tray → Exit, or Ctrl+C in the terminal.

## Troubleshooting

- **Launchpad not found** — USB connected, drivers installed ([Novation](https://novationmusic.com/support/downloads)). If needed, set `input_name` / `output_name` in `launchpad_controller.py` to your device name.
- **Can’t activate** — Close any app using the Launchpad (e.g. FL Studios); only one app can use it at a time.
- **App/script doesn’t run** — Use full paths in config; escape backslashes as `\\` in JSON.
- **MIDI issues** — `pip install --upgrade mido python-rtmidi`.

## Project Layout

```
launchpad-macro/
├── main.py              # Entry point
├── launchpad_controller.py
├── launchpad_config.py  # Device config loader
├── launchpad_configs/   # mini, mk2, pro, x
├── macro_handler.py
├── animation_engine.py
├── color_converter.py
├── toggle_manager.py    # Tray + hotkey
├── config.json
├── setup.py
├── run.bat / run.sh
├── macro-designer/      # GUI config editor
│   ├── app.py
│   └── config_manager.py
└── requirements.txt
```

## License

This project is open source and available for personal use. Issues and pull requests welcome.
Made with Cursor AI.
