"""
Launchpad Macro Keyboard
Main application entry point
"""
import json
import signal
import sys
import time
from pathlib import Path

from launchpad_controller import LaunchpadController
from launchpad_config import get_device_config, list_available_configs
from macro_handler import MacroHandler
from animation_engine import AnimationEngine
from toggle_manager import ToggleManager
from color_converter import resolve_color


class LaunchpadMacroApp:
    """Main application class"""
    
    def __init__(self, config_path: str = "config.json"):
        """
        Initialize the application
        
        Args:
            config_path: Path to configuration file
        """
        self.config_path = config_path
        self.config = self._load_config()
        self._configs_dir = Path(config_path).resolve().parent
        self.device_config = None  # Set in initialize() after launchpad_type is resolved
        self.controller = None
        self.macro_handler = None
        self.animation_engine = None
        self.running = False
        self.active = False  # Whether macro keyboard is currently active
        self.idle_animation_stop = None
        self.toggle_manager = None
        self.input_name = None
        self.output_name = None
        self.mode = 'macro'  # 'macro' or 'animation'
        # Animation mode list and current index (only applies when mode == 'animation')
        modes_cfg = self.config.get('animations', {}).get('modes', ['rainbow'])
        self.animation_modes = modes_cfg if isinstance(modes_cfg, list) and modes_cfg else ['rainbow']
        self.current_animation_index = 0
        
    def _load_config(self) -> dict:
        """Load configuration from JSON file"""
        try:
            with open(self.config_path, 'r') as f:
                return json.load(f)
        except FileNotFoundError:
            print(f"Config file not found: {self.config_path}")
            return {}
        except json.JSONDecodeError as e:
            print(f"Error parsing config file: {e}")
            return {}
    
    def _run_launchpad_selection(self) -> str:
        """Prompt user to select Launchpad type. Saves to config and returns chosen type key."""
        available = list_available_configs(self._configs_dir)
        if not available:
            raise ValueError("No Launchpad device configs found in launchpad_configs/")
        print("\nSelect Launchpad type:")
        for i, (key, display_name) in enumerate(available, 1):
            print(f"  {i}) {display_name}")
        while True:
            try:
                choice = input("Enter number: ").strip()
                idx = int(choice)
                if 1 <= idx <= len(available):
                    chosen_key = available[idx - 1][0]
                    self.config["launchpad_type"] = chosen_key
                    with open(self.config_path, "w", encoding="utf-8") as f:
                        json.dump(self.config, f, indent=2)
                    print(f"Saved launchpad_type: {chosen_key}")
                    return chosen_key
            except (ValueError, OSError):
                pass
            print("Invalid choice. Try again.")

    def initialize(self):
        """Initialize all components"""
        print("Initializing Launchpad Macro Keyboard...")

        # Resolve launchpad_type and load device config (prompt if missing/invalid)
        launchpad_type = self.config.get("launchpad_type")
        self.device_config = get_device_config(launchpad_type or "", self._configs_dir) if launchpad_type else None
        if not self.device_config:
            launchpad_type = self._run_launchpad_selection()
            self.device_config = get_device_config(launchpad_type, self._configs_dir)
        if not self.device_config:
            raise ValueError("Failed to load Launchpad device config")
        print(f"Using Launchpad config: {self.device_config.get('display_name', launchpad_type)}")

        # Initialize macro handler (doesn't need Launchpad)
        self.macro_handler = MacroHandler(self.config_path)

        # Try to detect Launchpad device names (but don't connect yet)
        try:
            import mido
            inputs = mido.get_input_names()
            outputs = mido.get_output_names()
            
            for name in inputs:
                if 'launchpad' in name.lower() or 'novation' in name.lower():
                    self.input_name = name
                    break
            
            for name in outputs:
                if 'launchpad' in name.lower() or 'novation' in name.lower():
                    self.output_name = name
                    break
            
            if self.input_name and self.output_name:
                print(f"Launchpad detected: {self.input_name}")
            else:
                print("Warning: Launchpad not detected. You may need to specify device names manually.")
        except Exception as e:
            print(f"Warning: Could not detect Launchpad: {e}")
        
        # Initialize toggle manager
        self.toggle_manager = ToggleManager(self)
        self.toggle_manager.start()
        
        print("Initialization complete!")
        # Activate by default when Launchpad is available
        if self.input_name and self.output_name:
            self.activate()
        else:
            print("\nMacro keyboard is currently OFF (inactive)")
            print("Toggle it ON via system tray icon or press Ctrl+Shift+L")
    
    def _resolve_config_color(self, color_value):
        """
        Resolve a color value from config (hex string or integer) to velocity.
        
        Args:
            color_value: Hex color string (e.g., "#FF5733") or integer (0-127)
            
        Returns:
            Velocity value (0-127)
        """
        return resolve_color(color_value)
    
    def _get_macro_button_color(self, note: int):
        """
        Get the LED color for a macro button, or None if not a macro.
        
        Priority order:
        1. Per-macro color field (if present)
        2. Type-based color from global colors section
        3. Default color
        """
        if note not in self.macro_handler.macros:
            return None
        
        macro = self.macro_handler.macros[note]
        colors = self.config.get('colors', {})
        
        # Priority 1: Check if macro has a per-macro color field
        if 'color' in macro:
            return self._resolve_config_color(macro['color'])
        
        # Priority 2: Use type-based color from global colors section
        macro_type = macro.get('type', 'app')
        type_color = colors.get(macro_type)
        if type_color is not None:
            return self._resolve_config_color(type_color)
        
        # Priority 3: Fall back to default color
        default_color = colors.get('default', 60)
        return self._resolve_config_color(default_color)

    def _update_button_colors(self):
        """Update LED colors based on macro mappings and current mode"""
        colors = self.config.get('colors', {})
        mode_btn = self.config.get('mode_switcher_button', 19)
        mode_button_color = self._resolve_config_color(colors.get('mode_button', 62))
        mode_button_animation_color = self._resolve_config_color(colors.get('mode_button_animation', 21))
        
        if self.mode == 'macro':
            for note in self.macro_handler.macros:
                color = self._get_macro_button_color(note)
                if color is not None:
                    self.controller.set_led(note, color)
        
        if self.mode == 'animation':
            self.controller.set_led(mode_btn, mode_button_animation_color)
        else:
            self.controller.set_led(mode_btn, mode_button_color)
    
    def _switch_to_animation_mode(self):
        """Switch to animation-only mode: stop macro idle, start animation idle."""
        self.mode = 'animation'
        self.stop_idle_animation()
        self._update_button_colors()
        # Turn off grid LEDs so animation owns the grid
        for row in range(self.controller.grid_rows):
            for col in range(self.controller.grid_cols):
                note = self.controller.grid_to_note(col, row)
                if note is not None:
                    self.controller.set_led(note, 0)
        # Start current animation from configured modes list (default: rainbow)
        self.start_idle_animation(force_type=self.animation_modes[self.current_animation_index])
        self._update_button_colors()  # restore mode button after clear (e.g. radial)
        print("Switched to Animation mode")
    
    def _switch_to_macro_mode(self):
        """Switch back to macro mode: stop animation, restore macro colors."""
        self.mode = 'macro'
        self.stop_idle_animation()
        self._update_button_colors()
        mode_btn = self.config.get("mode_switcher_button", 19)
        for midi_row in range(1, self.controller.grid_rows + 1):
            for col in range(self.controller.grid_cols, 10):
                note = midi_row * 10 + col
                if note != mode_btn:
                    self.controller.set_led(note, 0)
        print("Switched to Macro mode")
    
    def _handle_mode_button(self, note: int) -> None:
        """Handle press on the mode-switch button (macro ↔ animation)."""
        if self.mode == 'macro':
            self._switch_to_animation_mode()
        else:
            self._switch_to_macro_mode()
        if self.animation_engine:
            colors = self.config.get('colors', {})
            mode_button_color = self._resolve_config_color(colors.get('mode_button', 62))
            mode_button_animation_color = self._resolve_config_color(colors.get('mode_button_animation', 21))
            restore_color = mode_button_animation_color if self.mode == 'animation' else mode_button_color
            self.animation_engine.flash_button(note, color=127, duration=0.1, restore_color=restore_color)

    def _handle_animation_mode_press(self, note: int) -> bool:
        """Handle button press in animation mode. Returns True if handled."""
        if self.controller.is_control_button(note):
            n = len(self.animation_modes)
            if n == 0:
                return True
            if note == 106:   # Left - previous
                self.current_animation_index = (self.current_animation_index - 1) % n
            elif note == 107:  # Right - next
                self.current_animation_index = (self.current_animation_index + 1) % n
            elif note == 104:  # Up - first
                self.current_animation_index = 0
            elif note == 105:  # Down - last
                self.current_animation_index = n - 1
            else:
                return True
            self.stop_idle_animation()
            self.start_idle_animation(force_type=self.animation_modes[self.current_animation_index])
            self._update_button_colors()
            if self.animation_engine:
                self.animation_engine.flash_button(note, color=127, duration=0.1)
            return True
        if self.controller.is_grid_button(note):
            current_mode = self.animation_modes[self.current_animation_index] if self.animation_modes else None
            if current_mode == 'radial':
                grid_pos = self.controller.note_to_grid(note)
                if grid_pos:
                    x, y = grid_pos
                    self.animation_engine.single_radial_wave(x, y, color=127, speed=0.07, on_done=None)
        return True

    def _handle_macro_mode_press(self, note: int) -> None:
        """Handle button press in macro mode: visual feedback and execute macro."""
        if not self.controller.is_grid_button(note) and not self.controller.is_control_button(note):
            return
        restore_color = self._get_macro_button_color(note)
        self.animation_engine.flash_button(note, color=127, duration=0.1, restore_color=restore_color)
        success = self.macro_handler.execute_macro(note)
        if not success:
            restore_color = self._get_macro_button_color(note)
            self.animation_engine.flash_button(note, color=3, duration=0.2, restore_color=restore_color)
            loc = self.controller.note_to_grid(note) if self.controller.is_grid_button(note) else f"control {note}"
            print(f"Button {note} ({loc}) is not mapped or execution failed")

    def _on_button_press(self, note: int, pressed: bool):
        """
        Handle button press events.
        Dispatches to mode button, animation-mode, or macro-mode handlers.
        """
        if not self.active or not pressed:
            return
        mode_btn = self.config.get('mode_switcher_button', 19)
        if note == mode_btn:
            self._handle_mode_button(note)
            return
        if self.mode == 'animation':
            self._handle_animation_mode_press(note)
            return
        self._handle_macro_mode_press(note)
    
    def start_idle_animation(self, force_type: str = None):
        """Start idle animation. In animation mode uses current mode from list or force_type."""
        if force_type is None and self.mode == 'animation':
            force_type = self.animation_modes[self.current_animation_index]
        idle_type = force_type or 'rainbow'
        
        if idle_type == 'wave_horizontal':
            self.idle_animation_stop = self.animation_engine.horizontal_wave_animation()
        elif idle_type == 'wave_vertical':
            self.idle_animation_stop = self.animation_engine.vertical_wave_animation()
        elif idle_type == 'rainbow':
            self.idle_animation_stop = self.animation_engine.rainbow_cycle(speed=0.1)
        elif idle_type == 'radial':
            # No continuous animation; grid stays dark. Press a pad to trigger single radial wave.
            self.idle_animation_stop = None
            if self.animation_engine:
                self.animation_engine.clear_all()
    
    def stop_idle_animation(self):
        """Stop idle animation"""
        if self.idle_animation_stop:
            self.idle_animation_stop.set()
            self.idle_animation_stop = None
            self.animation_engine.clear_all()
    
    def is_active(self) -> bool:
        """Check if macro keyboard is currently active"""
        return self.active
    
    def activate(self):
        """Activate macro keyboard (connect to Launchpad)"""
        if self.active:
            return
        
        print("\nActivating macro keyboard...")
        
        try:
            # Connect to Launchpad
            self.controller = LaunchpadController(
                self.device_config, self.input_name, self.output_name
            )
            
            # Initialize animation engine
            self.animation_engine = AnimationEngine(self.controller)
            
            # Set up button callback
            self.controller.set_button_callback(self._on_button_press)
            
            # Set up LED colors for mapped buttons (includes mode switch button)
            self._update_button_colors()
            # Turn off side buttons except the mode switch button
            mode_btn = self.config.get("mode_switcher_button", 19)
            for midi_row in range(1, self.controller.grid_rows + 1):
                for col in range(self.controller.grid_cols, 10):
                    note = midi_row * 10 + col
                    if note != mode_btn:
                        self.controller.set_led(note, 0)
            # Turn off control (round) buttons that are not mapped (skip mode button)
            for cc in self.controller.all_control_ccs:
                if cc != mode_btn and cc not in self.macro_handler.macros:
                    self.controller.set_led(cc, 0)
            
            # Start listening for button presses
            self.controller.start_listening()
            
            # Macro mode: no idle animation (animations only in animation mode via button 19)
            self.mode = "macro"
            self._update_button_colors()
            for midi_row in range(1, self.controller.grid_rows + 1):
                for col in range(self.controller.grid_cols, 10):
                    note = midi_row * 10 + col
                    if note != self.config.get("mode_switcher_button", 19):
                        self.controller.set_led(note, 0)
            for cc in self.controller.all_control_ccs:
                if cc != self.config.get("mode_switcher_button", 19) and cc not in self.macro_handler.macros:
                    self.controller.set_led(cc, 0)
            
            self.active = True
            print("✓ Macro keyboard is now ACTIVE")
            print("  Launchpad is connected and ready to use")
            
            # Update system tray icon
            if self.toggle_manager:
                self.toggle_manager.update_icon()
                
        except Exception as e:
            print(f"✗ Failed to activate: {e}")
            print("  Make sure FL Studio (or other apps) are not using the Launchpad")
            if self.controller:
                try:
                    self.controller.close()
                except:
                    pass
                self.controller = None
    
    def deactivate(self):
        """Deactivate macro keyboard (release Launchpad for other apps)"""
        if not self.active:
            return
        
        print("\nDeactivating macro keyboard...")
        
        self.active = False
        
        # Stop idle animation
        self.stop_idle_animation()
        
        # Flush LED colors via 2 MIDI messages (avoids blocking on 128 sends)
        if self.controller:
            self.controller.flush_leds()
            self.controller.clear_all()
        
        # Disconnect from Launchpad
        if self.controller:
            self.controller.close()
            self.controller = None
            self.animation_engine = None
        
        print("✓ Macro keyboard is now INACTIVE")
        print("  Launchpad is released and available for FL Studio")
        
        # Update system tray icon
        if self.toggle_manager:
            self.toggle_manager.update_icon()
    
    def run(self):
        """Run the main application loop"""
        self.running = True
        
        print("\n" + "="*50)
        print("Launchpad Macro Keyboard is running!")
        print("System tray icon: Look for the icon in your system tray")
        print("Hotkey: Press Ctrl+Shift+L to toggle ON/OFF")
        print("Press Ctrl+C to exit")
        print("="*50 + "\n")
        
        try:
            # Keep the main thread alive
            while self.running:
                time.sleep(0.1)
        except KeyboardInterrupt:
            print("\nShutting down...")
        finally:
            self.shutdown()
    
    def shutdown(self):
        """Clean shutdown"""
        self.running = False
        
        # Deactivate if active
        if self.active:
            self.deactivate()
        
        # Stop toggle manager
        if self.toggle_manager:
            self.toggle_manager.stop()
        
        print("Application closed.")


def main():
    """Main entry point"""
    app = LaunchpadMacroApp()
    
    # Set up signal handlers for graceful shutdown
    def signal_handler(sig, frame):
        app.shutdown()
        sys.exit(0)
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    try:
        app.initialize()
        app.run()
    except Exception as e:
        print(f"Fatal error: {e}")
        import traceback
        traceback.print_exc()
        sys.exit(1)


if __name__ == "__main__":
    main()
