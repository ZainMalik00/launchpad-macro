"""
Config Manager for Macro Designer
Loads and saves the full config.json; never overwrites with only macros.
"""
import json
import os
from pathlib import Path
from typing import Any, Dict, Optional

# Default keys expected in config (preserve all on save)
DEFAULT_CONFIG = {
    "launchpad_type": "mk2",
    "macros": {},
    "colors": {
        "default": 60,
        "app": 5,
        "script": 21,
        "command": 13,
        "mode_button": 62,
        "mode_button_animation": 21,
    },
    "animations": {
        "modes": ["rainbow", "wave_horizontal", "wave_vertical", "radial"],
    },
    "mode_switcher_button": 19,
}


def _default_config_path() -> Path:
    """Resolve config.json path: project root (parent of macro-designer)."""
    here = Path(__file__).resolve().parent
    return here.parent / "config.json"


class ConfigManager:
    """Load/save full config.json; preserves all keys."""

    def __init__(self, config_path: Optional[str] = None):
        self._path = Path(config_path) if config_path else _default_config_path()
        self._config: Dict[str, Any] = {}
        self._load_error: Optional[str] = None
        self.load()

    @property
    def path(self) -> Path:
        return self._path

    def load(self) -> bool:
        """Load full config from file. Returns True on success."""
        self._load_error = None
        if not self._path.exists():
            self._config = json.loads(json.dumps(DEFAULT_CONFIG))
            return True
        try:
            with open(self._path, "r", encoding="utf-8") as f:
                data = json.load(f)
            # Merge with defaults so missing keys are present
            self._config = json.loads(json.dumps(DEFAULT_CONFIG))
            for key in self._config:
                if key in data:
                    self._config[key] = data[key]
            # Preserve any extra top-level keys from file
            for key, value in data.items():
                if key not in self._config:
                    self._config[key] = value
            return True
        except json.JSONDecodeError as e:
            self._load_error = str(e)
            self._config = json.loads(json.dumps(DEFAULT_CONFIG))
            return False
        except OSError as e:
            self._load_error = str(e)
            self._config = json.loads(json.dumps(DEFAULT_CONFIG))
            return False

    def get_load_error(self) -> Optional[str]:
        return self._load_error

    def save(self) -> Optional[str]:
        """
        Write full config to file. Returns None on success, error message on failure.
        """
        if self._load_error and not self._path.exists():
            # Was missing on load; allow creating
            pass
        try:
            with open(self._path, "w", encoding="utf-8") as f:
                json.dump(self._config, f, indent=2)
            return None
        except OSError as e:
            return str(e)

    def get_config(self) -> Dict[str, Any]:
        return self._config

    def get_macros(self) -> Dict[str, Dict]:
        return self._config.get("macros", {})

    def set_macro(self, note: int, macro: Dict) -> None:
        macros = self._config.setdefault("macros", {})
        macros[str(note)] = macro

    def remove_macro(self, note: int) -> None:
        macros = self._config.get("macros", {})
        macros.pop(str(note), None)

    def get_macro(self, note: int) -> Optional[Dict]:
        return self._config.get("macros", {}).get(str(note))

    def get_colors(self) -> Dict[str, Any]:
        return self._config.get("colors", {})

    def set_colors(self, colors: Dict[str, Any]) -> None:
        self._config["colors"] = colors

    def get_animations(self) -> Dict[str, Any]:
        return self._config.get("animations", {})

    def set_animations(self, animations: Dict[str, Any]) -> None:
        self._config["animations"] = animations

    def get_mode_switcher_button(self) -> int:
        return self._config.get("mode_switcher_button", 19)

    def set_mode_switcher_button(self, value: int) -> None:
        self._config["mode_switcher_button"] = value
