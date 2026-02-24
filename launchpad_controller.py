"""
Launchpad MIDI Controller
Handles all MIDI communication with the Novation Launchpad.
All grid and CC constants are read from a device config (see launchpad_config.py).
"""
import mido
import threading
import time
from typing import Callable, Optional, Dict, Set


class LaunchpadController:
    """Manages MIDI communication with Novation Launchpad"""

    def __init__(
        self,
        device_config: Dict,
        input_name: Optional[str] = None,
        output_name: Optional[str] = None,
    ):
        """
        Initialize Launchpad controller.

        Args:
            device_config: Normalized device config from launchpad_config.get_device_config()
                          (must contain grid_cols, grid_rows, control_cc_* lists, control_cc_all).
            input_name: Name of MIDI input device (None for auto-detect)
            output_name: Name of MIDI output device (None for auto-detect)
        """
        self.device_config = device_config
        self.grid_cols = int(device_config["grid_cols"])
        self.grid_rows = int(device_config["grid_rows"])
        self._cc_top_row: Set[int] = set(device_config.get("control_cc_top_row", []))
        self._cc_bottom_row: Set[int] = set(device_config.get("control_cc_bottom_row", []))
        self._cc_left_column: Set[int] = set(device_config.get("control_cc_left_column", []))
        self._cc_right_column: Set[int] = set(device_config.get("control_cc_right_column", []))
        self._control_cc_all: Set[int] = set(device_config.get("control_cc_all", []))

        self.input_port = None
        self.output_port = None
        self.running = False
        self.button_callback: Optional[Callable[[int, bool], None]] = None
        self.input_thread: Optional[threading.Thread] = None

        self._find_launchpad(input_name, output_name)

    @property
    def CONTROL_CC_MIN(self) -> int:
        """Minimum control CC number (for iteration)."""
        return min(self._control_cc_all) if self._control_cc_all else 0

    @property
    def CONTROL_CC_MAX(self) -> int:
        """Maximum control CC number (for iteration)."""
        return max(self._control_cc_all) if self._control_cc_all else 0

    @property
    def all_control_ccs(self):
        """List of all control CC numbers (for iteration; supports non-contiguous lists)."""
        return list(self._control_cc_all)

    def _find_launchpad(self, input_name: Optional[str], output_name: Optional[str]):
        """Find and open Launchpad MIDI ports"""
        inputs = mido.get_input_names()
        outputs = mido.get_output_names()

        if input_name is None:
            for name in inputs:
                if "launchpad" in name.lower() or "novation" in name.lower():
                    input_name = name
                    break

        if output_name is None:
            for name in outputs:
                if "launchpad" in name.lower() or "novation" in name.lower():
                    output_name = name
                    break

        if input_name is None or output_name is None:
            print("Available MIDI inputs:", inputs)
            print("Available MIDI outputs:", outputs)
            raise ValueError(
                "Launchpad not found. Please specify input_name and output_name, "
                "or ensure your Launchpad is connected and drivers are installed."
            )

        try:
            self.input_port = mido.open_input(input_name)
            self.output_port = mido.open_output(output_name)
            print(f"Connected to Launchpad: Input={input_name}, Output={output_name}")
        except Exception as e:
            raise ConnectionError(f"Failed to connect to Launchpad: {e}") from e

    def set_button_callback(self, callback: Callable[[int, bool], None]):
        """Set callback function for button presses. Callback receives (note_or_cc, pressed)."""
        self.button_callback = callback

    def start_listening(self):
        """Start listening for MIDI messages"""
        if self.running:
            return
        self.running = True
        self.input_thread = threading.Thread(target=self._listen_loop, daemon=True)
        self.input_thread.start()
        print("Started listening for button presses...")

    def stop_listening(self):
        """Stop listening for MIDI messages. Ensures listen thread exits before returning."""
        self.running = False
        if self.input_thread:
            time.sleep(0.05)
            self.input_thread.join(timeout=2.0)
            if self.input_thread.is_alive():
                print("Warning: listen thread did not exit within timeout")
        self.input_thread = None
        print("Stopped listening for button presses")

    def _listen_loop(self):
        """Main loop for listening to MIDI messages. Exits cleanly when running is False."""
        while self.running:
            if not self.input_port:
                break
            try:
                for msg in self.input_port.iter_pending():
                    if not self.running:
                        break
                    if msg.type == "note_on":
                        note = msg.note
                        pressed = msg.velocity > 0
                        if self.button_callback:
                            threading.Thread(
                                target=self.button_callback,
                                args=(note, pressed),
                                daemon=True,
                            ).start()
                    elif msg.type == "control_change":
                        note = msg.control
                        pressed = msg.value > 0
                        if self.button_callback:
                            threading.Thread(
                                target=self.button_callback,
                                args=(note, pressed),
                                daemon=True,
                            ).start()
            except (AttributeError, OSError, IOError):
                break
            except Exception as e:
                print(f"Error reading MIDI message: {e}")
                time.sleep(0.01)
            time.sleep(0.01)

    def set_led(self, note: int, color: int, channel: int = 0):
        """
        Set LED color for a specific button.
        Top-row CC buttons (104-111) are lit via control_change.
        All other buttons (grid pads, side round buttons) are lit via note_on.
        """
        if not self.output_port:
            return
        if note in self._cc_top_row:
            self.output_port.send(
                mido.Message("control_change", channel=channel, control=note, value=min(color, 127))
            )
        else:
            self.output_port.send(mido.Message("note_on", channel=channel, note=note, velocity=color))

    def set_led_rgb(self, note: int, red: int, green: int, channel: int = 0):
        """Set LED using RGB values (for Launchpad Pro/MK2)."""
        if self.output_port:
            color = min(red, 63) + (min(green, 63) << 4)
            self.set_led(note, color, channel)

    def clear_all(self):
        """Turn off all LEDs"""
        for note in range(128):
            self.set_led(note, 0)
        for cc in self._control_cc_all:
            self.set_led(cc, 0)

    def is_control_button(self, button_id: int) -> bool:
        """Return True if the button is any control-change button (top/bottom/left/right edge)."""
        return button_id in self._control_cc_all

    def is_top_row_control(self, button_id: int) -> bool:
        """Return True if the button is a top-row control (e.g. Up, Down, Session, Mixer)."""
        return button_id in self._cc_top_row

    def is_bottom_row_control(self, button_id: int) -> bool:
        """Return True if the button is a bottom-row control-change button."""
        return button_id in self._cc_bottom_row

    def is_left_column_control(self, button_id: int) -> bool:
        """Return True if the button is a left-column control-change button."""
        return button_id in self._cc_left_column

    def is_right_column_control(self, button_id: int) -> bool:
        """Return True if the button is a right-column control-change button (e.g. scene launch)."""
        return button_id in self._cc_right_column

    def control_region(self, button_id: int) -> Optional[str]:
        """
        Return which edge region the control belongs to: 'top', 'bottom', 'left', 'right', or None.
        """
        if not self.is_control_button(button_id):
            return None
        if button_id in self._cc_top_row:
            return "top"
        if button_id in self._cc_bottom_row:
            return "bottom"
        if button_id in self._cc_left_column:
            return "left"
        if button_id in self._cc_right_column:
            return "right"
        return None

    def is_grid_button(self, note: int) -> bool:
        """Return True if the note is in the main pad grid (config-driven).
        Grid occupies MIDI rows 1..grid_rows, MIDI columns 1..grid_cols.
        E.g. MK2 with grid_cols=8, grid_rows=8 -> notes 11-18 through 81-88.
        """
        if note < 11:
            return False
        col = note % 10  # MIDI column (1-based for grid)
        row = note // 10  # MIDI row (1-based)
        return 1 <= col <= self.grid_cols and 1 <= row <= self.grid_rows

    def note_to_grid(self, note: int) -> Optional[tuple]:
        """
        Convert MIDI note to grid coordinates (x, y) where x=0..grid_cols-1, y=0..grid_rows-1.
        Returns (x, y) or None if not a grid button.
        """
        if not self.is_grid_button(note):
            return None
        x = (note % 10) - 1   # MIDI col 1 -> grid x=0
        y = (note // 10) - 1  # MIDI row 1 -> grid y=0
        return (x, y)

    def grid_to_note(self, x: int, y: int) -> Optional[int]:
        """Convert grid coordinates (x, y) to MIDI note.
        Grid (0,0) = bottom-left pad = MIDI note 11.
        Returns None if out of bounds."""
        if 0 <= x < self.grid_cols and 0 <= y < self.grid_rows:
            return (y + 1) * 10 + (x + 1)
        return None

    def flush_leds(self):
        """Turn off all LEDs via MIDI reset messages. Safe to call from any thread."""
        if self.output_port:
            try:
                self.output_port.send(mido.Message("control_change", channel=0, control=123, value=0))
                self.output_port.send(mido.Message("control_change", channel=0, control=121, value=0))
            except Exception:
                pass

    def close(self):
        """Close MIDI ports. Listen thread is guaranteed exited before ports are closed."""
        self.stop_listening()
        time.sleep(0.1)
        self.flush_leds()
        if self.output_port:
            time.sleep(0.05)
        if self.input_port:
            try:
                self.input_port.close()
            except Exception:
                pass
            self.input_port = None
        if self.output_port:
            try:
                self.output_port.close()
            except Exception:
                pass
            self.output_port = None
        print("Launchpad disconnected")
