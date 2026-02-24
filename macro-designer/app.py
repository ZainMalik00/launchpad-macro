"""
Macro Designer — UI to select Launchpad buttons and edit config.json.
Run from project root: python macro-designer/app.py
"""
import sys
from pathlib import Path

# Allow importing color_converter from project root
_project_root = Path(__file__).resolve().parent.parent
if str(_project_root) not in sys.path:
    sys.path.insert(0, str(_project_root))

import tkinter as tk
from tkinter import ttk, messagebox, filedialog
from typing import Any, Dict, Optional

from config_manager import ConfigManager, DEFAULT_CONFIG

try:
    from launchpad_config import get_device_config, list_available_configs
except ImportError:
    get_device_config = None
    list_available_configs = None

try:
    from color_converter import resolve_color, velocity_to_hex, parse_hex_color
except ImportError:
    resolve_color = None
    velocity_to_hex = None
    parse_hex_color = None


PAD_PX = 12  # Padding between main grid and control_cc rows/columns

def _clear_color_cache() -> None:
    """Clear resolve_color LRU cache to free memory."""
    if resolve_color is not None and hasattr(resolve_color, "cache_clear"):
        try:
            resolve_color.cache_clear()
        except Exception:
            pass


def _get_device_config_for_type(launchpad_type: str, configs_dir: Path) -> Optional[Dict]:
    """Load device config for given type. Returns None if unavailable."""
    if get_device_config is None:
        return None
    return get_device_config(launchpad_type, configs_dir)


def _get_grid_from_device_config(cfg: ConfigManager) -> tuple:
    """Return (grid_cols, grid_rows) from launchpad_type device config, or (8, 8) fallback."""
    if get_device_config is None:
        return 8, 8
    configs_dir = cfg.path.parent
    launchpad_type = cfg.get_config().get("launchpad_type", "mk2")
    device_config = get_device_config(launchpad_type, configs_dir)
    if not device_config:
        return 8, 8
    return int(device_config["grid_cols"]), int(device_config["grid_rows"])


def format_color_key(key: str) -> str:
    return key.replace("_", " ").title()


def note_to_cell(note: int, grid_cols: int, grid_rows: int) -> Optional[tuple]:
    """Note to grid (x, y) where x=0..grid_cols-1, y=0..grid_rows-1.
    Grid occupies MIDI rows 1..grid_rows, MIDI cols 1..grid_cols (e.g. 11-88 for 8x8)."""
    if note < 11:
        return None
    col = note % 10   # MIDI column (1-based)
    midi_row = note // 10
    if col < 1 or col > grid_cols or midi_row < 1 or midi_row > grid_rows:
        return None
    return (col - 1, midi_row - 1)


def cell_to_note(x: int, y: int, grid_cols: int, grid_rows: int) -> Optional[int]:
    """Cell (x, y) to MIDI note. Grid (0,0) = bottom-left = MIDI note 11."""
    if 0 <= x < grid_cols and 0 <= y < grid_rows:
        return (y + 1) * 10 + (x + 1)
    return None


def _lighten_hex(hex_str: str, white_ratio: float = 0.4) -> str:
    """Blend hex color with white for better label contrast. Returns #RRGGBB."""
    if not hex_str or not hex_str.startswith("#"):
        return hex_str or "#c0e0c0"
    if parse_hex_color is None:
        return hex_str
    rgb = parse_hex_color(hex_str)
    if not rgb:
        return hex_str
    r, g, b = rgb
    w = white_ratio
    r = int(r * (1 - w) + 255 * w)
    g = int(g * (1 - w) + 255 * w)
    b = int(b * (1 - w) + 255 * w)
    return f"#{min(255, r):02x}{min(255, g):02x}{min(255, b):02x}"


class MacroDesignerApp:
    def __init__(self, config_path: Optional[str] = None):
        self.root = tk.Tk()
        self.root.title("Launchpad Macro Designer")
        self.cfg = ConfigManager(config_path)
        self._configs_dir = self.cfg.path.parent
        self.grid_cols, self.grid_rows = _get_grid_from_device_config(self.cfg)
        self._device_config: Optional[Dict] = None
        self.selected_note: Optional[int] = None
        self._listen_window: Optional[tk.Toplevel] = None
        self._listen_after_id = None
        self._build_ui()

    def _build_ui(self):
        main = ttk.Frame(self.root, padding=10)
        main.pack(fill=tk.BOTH, expand=True)

        # Horizontal layout: left = grid, right = editor + global; save at bottom
        content = ttk.Frame(main)
        content.pack(fill=tk.BOTH, expand=True, padx=15)

        # Left: Model selector + Launchpad grid + listen
        left_panel = ttk.Frame(content)
        left_panel.pack(side=tk.LEFT, padx=(0, 30))

        # Model selector
        model_row = ttk.Frame(left_panel)
        model_row.pack(anchor=tk.W, pady=(0, 5))
        ttk.Label(model_row, text="Launchpad model:").pack(side=tk.LEFT, padx=(0, 5))
        available = list_available_configs(self._configs_dir) if list_available_configs else []
        model_keys = [k for k, _ in available]
        model_names = [n for _, n in available]
        current_type = self.cfg.get_config().get("launchpad_type", "mk2")
        if current_type not in model_keys and model_keys:
            current_type = model_keys[0]
        self._model_key_to_name = dict(available)
        self._model_name_to_key = {n: k for k, n in available}
        initial_display = self._model_key_to_name.get(current_type, current_type)
        self._model_var = tk.StringVar(value=initial_display)
        self._model_combo = ttk.Combobox(
            model_row,
            textvariable=self._model_var,
            values=model_names if model_names else [current_type],
            state="readonly",
            width=max(14, max(len(n) for n in model_names) if model_names else 14),
        )
        self._model_combo.pack(side=tk.LEFT, padx=(0, 5))
        self._model_var.trace_add("write", self._on_model_change)
        ttk.Button(model_row, text="Reload config", command=self._reload_config).pack(side=tk.LEFT)

        ttk.Label(left_panel, text="Launchpad Grid (click to select button):").pack(anchor=tk.W)
        self.grid_container = ttk.Frame(left_panel)
        self.grid_container.pack(pady=5)
        self.grid_buttons: Dict[int, tk.Button] = {}
        self._rebuild_grid()
        listen_btn = ttk.Button(left_panel, text="Listen for Button…", command=self._start_listen)
        listen_btn.pack(pady=5)

        # Right: Macro editor + global settings
        right_panel = ttk.Frame(content)
        right_panel.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)

        # Macro editor (selected button)
        editor_frame = ttk.LabelFrame(right_panel, text="Macro for Selected Button", padding=5)
        editor_frame.pack(fill=tk.X, pady=10)
        self._macro_type = tk.StringVar(value="app")
        self._macro_name = tk.StringVar()
        self._macro_path = tk.StringVar()
        self._macro_command = tk.StringVar()
        self._macro_args = tk.StringVar()
        self._macro_color = tk.StringVar()

        row = ttk.Frame(editor_frame)
        row.pack(fill=tk.X)
        ttk.Label(row, text="Type:").pack(side=tk.LEFT, padx=(0, 5))
        ttk.Combobox(
            row,
            textvariable=self._macro_type,
            values=("app", "script", "command"),
            state="readonly",
            width=10,
        ).pack(side=tk.LEFT)
        self._macro_type.trace_add("write", self._on_macro_type_change)

        row = ttk.Frame(editor_frame)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text="Name:").pack(side=tk.LEFT, padx=(0, 5))
        ttk.Entry(row, textvariable=self._macro_name, width=40).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self._path_row = ttk.Frame(editor_frame)
        self._path_row.pack(fill=tk.X, pady=2)
        ttk.Label(self._path_row, text="Path:").pack(side=tk.LEFT, padx=(0, 5))
        ttk.Entry(self._path_row, textvariable=self._macro_path, width=35).pack(side=tk.LEFT, fill=tk.X, expand=True)
        ttk.Button(self._path_row, text="Browse…", command=self._browse_path).pack(side=tk.LEFT, padx=(5, 0))

        self._command_row = ttk.Frame(editor_frame)
        self._command_row.pack(fill=tk.X, pady=2)
        ttk.Label(self._command_row, text="Command:").pack(side=tk.LEFT, padx=(0, 5))
        ttk.Entry(self._command_row, textvariable=self._macro_command, width=40).pack(side=tk.LEFT, fill=tk.X, expand=True)

        self._args_row = ttk.Frame(editor_frame)
        self._args_row.pack(fill=tk.X, pady=2)
        ttk.Label(self._args_row, text="Args (comma-separated):").pack(side=tk.LEFT, padx=(0, 5))
        ttk.Entry(self._args_row, textvariable=self._macro_args, width=40).pack(side=tk.LEFT, fill=tk.X, expand=True)

        row = ttk.Frame(editor_frame)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text="Color (hex, optional):").pack(side=tk.LEFT, padx=(0, 5))
        ttk.Entry(row, textvariable=self._macro_color, width=12).pack(side=tk.LEFT)

        row = ttk.Frame(editor_frame)
        row.pack(fill=tk.X, pady=5)
        ttk.Button(row, text="Delete Macro", command=self._delete_macro).pack(side=tk.LEFT, padx=(0, 10))
        ttk.Button(row, text="Apply to Selected", command=self._apply_macro).pack(side=tk.LEFT)

        self._on_macro_type_change()

        # Global settings
        global_frame = ttk.LabelFrame(right_panel, text="Global settings", padding=5)
        global_frame.pack(fill=tk.X, pady=10)

        colors = self.cfg.get_colors()
        self._color_vars: Dict[str, tk.StringVar] = {}
        row = ttk.Frame(global_frame)
        row.pack(fill=tk.X, pady=1)
        ttk.Label(row, text="Default Colors:", width=25, anchor=tk.W).pack(side=tk.LEFT, padx=(0, 5))
        for key in colors:
            v = tk.StringVar(value=str(colors.get(key, "")))
            self._color_vars[key] = v
            row = ttk.Frame(global_frame)
            row.pack(fill=tk.X, pady=1)
            ttk.Label(row, text=f"{format_color_key(key)}:", width=25, anchor=tk.W).pack(side=tk.LEFT, padx=(10, 5))
            ttk.Entry(row, textvariable=v, width=10).pack(side=tk.LEFT)

        anim = self.cfg.get_animations()
        row = ttk.Frame(global_frame)
        row.pack(fill=tk.X, pady=2)
        ttk.Label(row, text="Animation Modes (comma-separated):").pack(anchor=tk.W)
        row = ttk.Frame(global_frame)
        row.pack(fill=tk.X, pady=2)
        self._anim_modes_text = tk.Text(row, height=4, width=50, wrap=tk.WORD)
        self._anim_modes_text.pack(side=tk.LEFT, fill=tk.BOTH, expand=True)
        initial_modes = anim.get("modes", [])
        self._anim_modes_text.insert("1.0", ", ".join(initial_modes))
        row = ttk.Frame(global_frame)
        row.pack(fill=tk.X, pady=2)
        self._anim_mode_btn_var = tk.StringVar(value=str(self.cfg.get_mode_switcher_button()))
        ttk.Label(row, text="Mode Switcher Button:").pack(side=tk.LEFT, padx=(0, 5))
        mode_btn_entry = ttk.Entry(row, textvariable=self._anim_mode_btn_var, width=6)
        mode_btn_entry.pack(side=tk.LEFT)
        vcmd = (self.root.register(lambda s: s == "" or s.isdigit()), "%P")
        mode_btn_entry.config(validate="key", validatecommand=vcmd)

        row = ttk.Frame(global_frame)
        row.pack(fill=tk.X, pady=(8, 0))
        ttk.Button(row, text="Refresh Grid", command=self._refresh_grid_from_global_settings).pack(side=tk.LEFT)

        # Save (full width at bottom)
        save_row = ttk.Frame(main)
        save_row.pack(fill=tk.X, pady=10)
        ttk.Button(save_row, text="Save config.json", command=self._save_config).pack(side=tk.LEFT, padx=(0, 10))
        self._status_var = tk.StringVar()
        ttk.Label(save_row, textvariable=self._status_var).pack(side=tk.LEFT)

        if self.cfg.get_load_error():
            self._status_var.set(f"Load Warning: {self.cfg.get_load_error()}")
        else:
            self._status_var.set(f"Loaded: {self.cfg.path}")

        self._refresh_grid_labels()
        self._update_editor_visibility()

        # Prevent window from being resized shorter than content
        self.root.update_idletasks()
        min_h = main.winfo_reqheight() + 50
        self.root.minsize(0, min_h)

    def _get_selected_model_key(self) -> str:
        """Return launchpad type key from current model selection."""
        name = self._model_var.get()
        return self._model_name_to_key.get(name, name) if hasattr(self, "_model_name_to_key") else "mk2"

    def _on_model_change(self, *args):
        if getattr(self, "_reloading_config", False):
            return
        key = self._get_selected_model_key()
        self.cfg.get_config()["launchpad_type"] = key
        self._rebuild_grid()
        self._refresh_grid_labels()
        if hasattr(self, "_status_var"):
            self._status_var.set(f"Model: {self._model_var.get()} (Save to write file).")

    def _reload_config(self):
        """Reload config from file and refresh the UI."""
        self._reloading_config = True
        try:
            self.cfg.load()
            # Update model dropdown
            current_type = self.cfg.get_config().get("launchpad_type", "mk2")
            display = self._model_key_to_name.get(current_type, current_type)
            self._model_var.set(display)
            # Update colors
            colors = self.cfg.get_colors()
            for key, var in self._color_vars.items():
                var.set(str(colors.get(key, "")))
            # Update animation modes
            anim = self.cfg.get_animations()
            self._anim_modes_text.delete("1.0", tk.END)
            self._anim_modes_text.insert("1.0", ", ".join(anim.get("modes", [])))
            # Update mode button
            self._anim_mode_btn_var.set(str(self.cfg.get_mode_switcher_button()))
            # Rebuild grid and refresh
            self._rebuild_grid()
            self._refresh_grid_labels()
            # Refresh editor if a button is selected
            if self.selected_note is not None:
                macro = self.cfg.get_macro(self.selected_note)
                if macro:
                    self._macro_type.set(macro.get("type", "app"))
                    self._macro_name.set(macro.get("name", ""))
                    self._macro_path.set(macro.get("path", ""))
                    self._macro_command.set(macro.get("command", ""))
                    args = macro.get("args", [])
                    self._macro_args.set(", ".join(str(a) for a in args) if isinstance(args, list) else str(args))
                    self._macro_color.set(macro.get("color", ""))
                else:
                    self._macro_type.set("app")
                    self._macro_name.set("")
                    self._macro_path.set("")
                    self._macro_command.set("")
                    self._macro_args.set("")
                    self._macro_color.set("")
            self._update_editor_visibility()
            err = self.cfg.get_load_error()
            self._status_var.set(f"Reloaded: {self.cfg.path}" + (f" (Warning: {err})" if err else ""))
        finally:
            self._reloading_config = False

    def _rebuild_grid(self):
        """Rebuild the grid based on selected Launchpad model, with padding for control regions."""
        # Clear existing
        for w in self.grid_container.winfo_children():
            w.destroy()
        self.grid_buttons.clear()

        key = self._get_selected_model_key()
        self._device_config = _get_device_config_for_type(key, self._configs_dir)
        if not self._device_config:
            self.grid_cols, self.grid_rows = 8, 8
            self._device_config = {}
        else:
            self.grid_cols = int(self._device_config["grid_cols"])
            self.grid_rows = int(self._device_config["grid_rows"])

        top_row = self._device_config.get("control_cc_top_row", [])
        bottom_row = self._device_config.get("control_cc_bottom_row", [])
        left_col = self._device_config.get("control_cc_left_column", [])
        right_col = self._device_config.get("control_cc_right_column", [])

        # Unified grid: top row and bottom row align with main grid left column (11-81)
        # Left/right columns occupy 1 column each; main grid starts after left + padding.
        main_start_col = 2 if left_col else 0  # 1 for left col + 1 for padding

        mid_frame = ttk.Frame(self.grid_container)
        mid_frame.grid(row=0, column=0, sticky=tk.NW)

        row_idx = 0

        # Top control row (aligned with main grid left column 11-81)
        if top_row:
            for c, cc in enumerate(top_row):
                btn = tk.Button(
                    mid_frame,
                    text=f"CC{cc}",
                    width=5,
                    height=3,
                    relief=tk.RAISED,
                    command=(lambda n: lambda: self._on_grid_select(n))(cc),
                )
                btn.grid(row=row_idx, column=main_start_col + c, padx=1, pady=1)
                self.grid_buttons[cc] = btn
            row_idx += 1
            ttk.Frame(mid_frame, height=PAD_PX).grid(row=row_idx, column=0, columnspan=100, sticky=tk.EW)
            row_idx += 1

        # Middle section: left col | pad | main grid | pad | right col
        col_offset = 0

        # Left control column (inverted so top CC aligns with main grid row 0)
        if left_col:
            for r, cc in enumerate(reversed(left_col)):
                btn = tk.Button(
                    mid_frame,
                    text=f"CC{cc}",
                    width=5,
                    height=3,
                    relief=tk.RAISED,
                    command=(lambda n: lambda: self._on_grid_select(n))(cc),
                )
                btn.grid(row=row_idx + r, column=col_offset, padx=1, pady=1)
                self.grid_buttons[cc] = btn
            col_offset += 1
            ttk.Frame(mid_frame, width=PAD_PX).grid(row=row_idx, column=col_offset, rowspan=len(left_col), sticky=tk.NS)
            col_offset += 1

        # Main grid
        for r in range(self.grid_rows):
            for x in range(self.grid_cols):
                y = self.grid_rows - 1 - r
                note = cell_to_note(x, y, self.grid_cols, self.grid_rows)
                if note is None:
                    continue
                btn = tk.Button(
                    mid_frame,
                    text=str(note),
                    width=5,
                    height=3,
                    relief=tk.RAISED,
                    command=(lambda n: lambda: self._on_grid_select(n))(note),
                )
                btn.grid(row=row_idx + r, column=col_offset + x, padx=1, pady=1)
                self.grid_buttons[note] = btn
        col_offset += self.grid_cols

        # Padding before right column
        if right_col:
            ttk.Frame(mid_frame, width=PAD_PX).grid(row=row_idx, column=col_offset, rowspan=len(right_col), sticky=tk.NS)
            col_offset += 1

        # Right control column (inverted so top CC aligns with main grid row 0)
        if right_col:
            for r, cc in enumerate(reversed(right_col)):
                btn = tk.Button(
                    mid_frame,
                    text=f"CC{cc}",
                    width=5,
                    height=3,
                    relief=tk.RAISED,
                    command=(lambda n: lambda: self._on_grid_select(n))(cc),
                )
                btn.grid(row=row_idx + r, column=col_offset, padx=1, pady=1)
                self.grid_buttons[cc] = btn

        row_idx += self.grid_rows

        # Padding row above bottom
        if bottom_row:
            ttk.Frame(mid_frame, height=PAD_PX).grid(row=row_idx, column=0, columnspan=100, sticky=tk.EW)
            row_idx += 1

        # Bottom control row (aligned with main grid left column 11-81)
        if bottom_row:
            for c, cc in enumerate(bottom_row):
                btn = tk.Button(
                    mid_frame,
                    text=f"CC{cc}",
                    width=5,
                    height=3,
                    relief=tk.RAISED,
                    command=(lambda n: lambda: self._on_grid_select(n))(cc),
                )
                btn.grid(row=row_idx, column=main_start_col + c, padx=1, pady=1)
                self.grid_buttons[cc] = btn

    def _on_macro_type_change(self, *args):
        self._update_editor_visibility()

    def _update_editor_visibility(self):
        t = self._macro_type.get()
        self._path_row.pack(fill=tk.X, pady=2) if t in ("app", "script") else self._path_row.pack_forget()
        self._command_row.pack(fill=tk.X, pady=2) if t == "command" else self._command_row.pack_forget()
        self._args_row.pack(fill=tk.X, pady=2) if t == "script" else self._args_row.pack_forget()

    def _macro_display_hex(self, macro: Dict[str, Any]) -> str:
        """Resolve macro color (per-macro or type/default) to display hex."""
        default_hex = "#c0e0c0"
        if resolve_color is None or velocity_to_hex is None:
            return default_hex
        colors = self.cfg.get_colors()
        if "color" in macro:
            raw = macro["color"]
            if raw is None or (isinstance(raw, str) and not raw.strip()):
                pass
            elif isinstance(raw, str) and parse_hex_color:
                rgb = parse_hex_color(raw)
                if rgb:
                    return f"#{rgb[0]:02x}{rgb[1]:02x}{rgb[2]:02x}"
            else:
                try:
                    vel = resolve_color(raw)
                    return velocity_to_hex(vel)
                except Exception:
                    pass
        macro_type = macro.get("type", "app")
        type_vel = colors.get(macro_type)
        if type_vel is None:
            type_vel = colors.get("default", 60)
        try:
            vel = resolve_color(type_vel)
            return velocity_to_hex(vel)
        except Exception:
            return default_hex

    def _mode_button_animation_hex(self) -> str:
        """Return hex color for mode switcher button (mode_button_animation)."""
        if velocity_to_hex is None or resolve_color is None:
            return "#ede46b"
        try:
            colors = self.cfg.get_colors()
            vel = resolve_color(colors.get("mode_button_animation", 21))
            return velocity_to_hex(vel)
        except Exception:
            return "#ede46b"

    def _refresh_grid_from_global_settings(self):
        """Apply global settings (colors, mode button) from UI to config in memory, then refresh grid."""
        colors = {}
        for key, var in self._color_vars.items():
            val = var.get().strip()
            if val.isdigit():
                colors[key] = int(val)
            elif val:
                try:
                    if resolve_color:
                        colors[key] = resolve_color(val)
                    else:
                        colors[key] = int(val)
                except Exception:
                    colors[key] = int(val) if val.isdigit() else 60
            else:
                colors[key] = DEFAULT_CONFIG["colors"].get(key, 60)
        self.cfg.set_colors(colors)
        try:
            mode_btn = int(self._anim_mode_btn_var.get().strip())
            self.cfg.set_mode_switcher_button(mode_btn)
        except ValueError:
            pass
        self._refresh_grid_labels()

    def _refresh_grid_labels(self):
        macros = self.cfg.get_macros()
        control_ccs = set(self._device_config.get("control_cc_all", [])) if self._device_config else set()
        mode_btn = self.cfg.get_mode_switcher_button()
        mode_anim_hex = self._mode_button_animation_hex()
        for note, btn in self.grid_buttons.items():
            if note == mode_btn:
                btn.config(text="Mode", bg=_lighten_hex(mode_anim_hex), relief=tk.RAISED)
            elif m := macros.get(str(note)):
                name = (m.get("name") or "?")[:6]
                display_hex = self._macro_display_hex(m)
                bg = _lighten_hex(display_hex)
                btn.config(text=name, bg=bg, relief=tk.RAISED)
            else:
                default_text = f"CC{note}" if note in control_ccs else str(note)
                btn.config(text=default_text, bg="SystemButtonFace", relief=tk.RAISED)
        if self.selected_note is not None and self.selected_note in self.grid_buttons:
            btn = self.grid_buttons[self.selected_note]
            btn.config(relief=tk.SUNKEN)
            if self.selected_note == mode_btn:
                selected_bg = _lighten_hex(mode_anim_hex, white_ratio=0.5)
                btn.config(bg=selected_bg)
            elif m := macros.get(str(self.selected_note)):
                display_hex = self._macro_display_hex(m)
                selected_bg = _lighten_hex(display_hex, white_ratio=0.5)
                btn.config(bg=selected_bg)
            else:
                btn.config(bg="#a0c0ff")

    def _on_grid_select(self, note: int):
        self.selected_note = note
        self._refresh_grid_labels()
        macro = self.cfg.get_macro(note)
        if macro:
            self._macro_type.set(macro.get("type", "app"))
            self._macro_name.set(macro.get("name", ""))
            self._macro_path.set(macro.get("path", ""))
            self._macro_command.set(macro.get("command", ""))
            args = macro.get("args", [])
            self._macro_args.set(", ".join(str(a) for a in args) if isinstance(args, list) else str(args))
            self._macro_color.set(macro.get("color", ""))
        else:
            self._macro_type.set("app")
            self._macro_name.set("")
            self._macro_path.set("")
            self._macro_command.set("")
            self._macro_args.set("")
            self._macro_color.set("")
        self._update_editor_visibility()

    def _browse_path(self):
        path = filedialog.askopenfilename(title="Select file")
        if path:
            self._macro_path.set(path)

    def _apply_macro(self):
        if self.selected_note is None:
            messagebox.showinfo("No selection", "Select a button first.")
            return
        name = self._macro_name.get().strip()
        if not name:
            messagebox.showwarning("Name required", "Enter a name for the macro.")
            return
        t = self._macro_type.get()
        macro = {"type": t, "name": name}
        if t == "app":
            macro["path"] = self._macro_path.get().strip()
        elif t == "script":
            macro["path"] = self._macro_path.get().strip()
            args_str = self._macro_args.get().strip()
            macro["args"] = [a.strip() for a in args_str.split(",") if a.strip()]
        elif t == "command":
            macro["command"] = self._macro_command.get().strip()
        color = self._macro_color.get().strip()
        if color:
            if resolve_color is not None:
                try:
                    resolve_color(color)
                except Exception:
                    messagebox.showwarning("Invalid color", f"Color '{color}' could not be resolved.")
                    return
            macro["color"] = color
        self.cfg.set_macro(self.selected_note, macro)
        self._refresh_grid_labels()
        self._status_var.set("Macro applied (Save to write file).")

    def _delete_macro(self):
        if self.selected_note is None:
            messagebox.showinfo("No selection", "Select a button first.")
            return
        self.cfg.remove_macro(self.selected_note)
        self._macro_name.set("")
        self._macro_path.set("")
        self._macro_command.set("")
        self._macro_args.set("")
        self._macro_color.set("")
        self._refresh_grid_labels()
        self._status_var.set("Macro removed (Save to write file).")

    def _save_config(self):
        # Commit global settings
        colors = {}
        for key, var in self._color_vars.items():
            val = var.get().strip()
            if val.isdigit():
                colors[key] = int(val)
            elif val:
                try:
                    if resolve_color:
                        colors[key] = resolve_color(val)
                    else:
                        colors[key] = int(val)
                except Exception:
                    colors[key] = int(val) if val.isdigit() else 60
            else:
                colors[key] = DEFAULT_CONFIG["colors"].get(key, 60)
        self.cfg.set_colors(colors)
        modes_raw = self._anim_modes_text.get("1.0", tk.END)
        modes = [m.strip() for m in modes_raw.split(",") if m.strip()]
        self.cfg.set_animations({"modes": modes})
        try:
            mode_btn = int(self._anim_mode_btn_var.get().strip())
            self.cfg.set_mode_switcher_button(mode_btn)
        except ValueError:
            pass
        err = self.cfg.save()
        if err:
            messagebox.showerror("Save failed", err)
            self._status_var.set(f"Save failed: {err}")
        else:
            _clear_color_cache()
            self._status_var.set(f"Saved to {self.cfg.path}")
            if self.cfg.get_load_error():
                self.cfg.load()
                self.cfg._load_error = None

    def _start_listen(self):
        """Optional Listen mode: open Launchpad, wait for one button press."""
        try:
            import mido
        except ImportError:
            messagebox.showerror("Listen", "mido not installed. Install from project venv.")
            return
        inputs = mido.get_input_names()
        in_name = None
        for n in inputs:
            if "launchpad" in n.lower() or "novation" in n.lower():
                in_name = n
                break
        if not in_name:
            messagebox.showerror("Listen", "Launchpad not found. Connect the device and try again.")
            return
        self._listen_window = tk.Toplevel(self.root)
        self._listen_window.title("Listening…")
        ttk.Label(self._listen_window, text="Press a button on the Launchpad…").pack(padx=20, pady=20)
        self._listen_port = mido.open_input(in_name)
        self._listen_after_id = None
        self._listen_poll()

    def _listen_poll(self):
        if not self.root.winfo_exists():
            return
        if not self._listen_window or not self._listen_window.winfo_exists():
            return
        try:
            for msg in self._listen_port.iter_pending():
                if msg.type == "note_on" and msg.velocity > 0:
                    self._on_listen_note(msg.note)
                    return
                if msg.type == "control_change" and msg.value > 0:
                    self._on_listen_note(msg.control)
                    return
        except (OSError, AttributeError):
            self._listen_done()
            return
        if self.root.winfo_exists():
            self._listen_after_id = self.root.after(50, self._listen_poll)

    def _on_listen_note(self, note: int):
        self._listen_done()
        # Some devices send grid notes off-by-one (e.g. 11 for pad we label 10); normalize to our grid
        if (note - 1) in self.grid_buttons:
            note = note - 1
        # Map control 104-111 to same numbers; grid notes 10-87
        self.selected_note = note
        self._refresh_grid_labels()
        macro = self.cfg.get_macro(note)
        if macro:
            self._macro_type.set(macro.get("type", "app"))
            self._macro_name.set(macro.get("name", ""))
            self._macro_path.set(macro.get("path", ""))
            self._macro_command.set(macro.get("command", ""))
            args = macro.get("args", [])
            self._macro_args.set(", ".join(str(a) for a in args) if isinstance(args, list) else str(args))
            self._macro_color.set(macro.get("color", ""))
        else:
            self._macro_type.set("app")
            self._macro_name.set("")
            self._macro_path.set("")
            self._macro_command.set("")
            self._macro_args.set("")
            self._macro_color.set("")
        self._update_editor_visibility()
        self._status_var.set(f"Selected button {note}")

    def _listen_done(self):
        if self._listen_after_id and self.root.winfo_exists():
            try:
                self.root.after_cancel(self._listen_after_id)
            except tk.TclError:
                pass
            self._listen_after_id = None
        if hasattr(self, "_listen_port") and self._listen_port:
            try:
                self._listen_port.close()
            except Exception:
                pass
            self._listen_port = None
        if self._listen_window and self._listen_window.winfo_exists():
            try:
                self._listen_window.destroy()
            except tk.TclError:
                pass
        self._listen_window = None
        self._listen_after_id = None

    def run(self):
        self.root.protocol("WM_DELETE_WINDOW", self._on_close)
        self.root.mainloop()

    def _on_close(self):
        self._listen_done()
        _clear_color_cache()
        try:
            self.root.quit()
        except tk.TclError:
            pass
        try:
            self.root.destroy()
        except tk.TclError:
            pass


def main():
    import argparse
    p = argparse.ArgumentParser(description="Launchpad Macro Designer")
    p.add_argument("--config", "-c", help="Path to config.json (default: project root)")
    args = p.parse_args()
    app = MacroDesignerApp(config_path=args.config)
    app.run()


if __name__ == "__main__":
    main()
