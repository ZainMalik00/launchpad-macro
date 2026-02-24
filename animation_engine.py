"""
Animation Engine
Handles LED animations on the Launchpad
"""
import math
import random
import threading
import time
from typing import List, Callable, Optional, Tuple, Dict
from launchpad_controller import LaunchpadController

# Color period for wave animations (1 to HUE_PERIOD, then wraps)
HUE_PERIOD = 64


def _cyclic_lerp(a: int, b: int, frac: float) -> int:
    """Interpolate between a and b along the shorter arc (period HUE_PERIOD)."""
    if a == 64 and b == 1:
        if frac <= 0:
            return 64
        return round(64 + int(round(5 * frac)))
    a_norm = a - 1
    b_norm = b - 1
    diff = (b_norm - a_norm) % HUE_PERIOD
    if diff > HUE_PERIOD // 2:
        diff -= HUE_PERIOD
    result = (a_norm + diff * frac) % HUE_PERIOD
    return 1 + max(0, min(HUE_PERIOD - 1, int(round(result))))


class AnimationEngine:
    """Manages LED animations and visual effects"""
    
    def __init__(self, controller: LaunchpadController):
        """
        Initialize animation engine
        
        Args:
            controller: LaunchpadController instance
        """
        self.controller = controller
        self.running_animations: List[threading.Thread] = []
        self.animation_stop_flags: Dict[str, threading.Event] = {}
    
    def flash_button(self, note: int, color: int = 127, duration: float = 0.2,
                     restore_color: Optional[int] = None):
        """
        Flash a button briefly
        
        Args:
            note: MIDI note number
            color: Flash color (default: bright white)
            duration: Flash duration in seconds
            restore_color: If set, restore LED to this color after duration; otherwise set to 0
        """
        self.controller.set_led(note, color)
        
        def restore():
            time.sleep(duration)
            self.controller.set_led(note, restore_color if restore_color is not None else 0)
        
        thread = threading.Thread(target=restore, daemon=True)
        thread.start()
    
    def ripple_effect(self, center_x: int, center_y: int, color: int = 127, 
                     speed: float = 0.05, max_radius: int = 4):
        """
        Create a ripple effect from a center point
        
        Args:
            center_x: Center X coordinate (0-7)
            center_y: Center Y coordinate (0-9)
            color: Ripple color
            speed: Time between each ring in seconds
            max_radius: Maximum ripple radius
        """
        def ripple():
            positiveX = center_x
            negativeX = center_x
            positiveY = center_y
            negativeY = center_y
            for radius in range(max_radius + 1):
                for x in range(positiveX, negativeX + 1):
                    for y in range(positiveY, negativeY + 1):
                        if x < 0 or x > self.controller.grid_cols or y < 0 or y > self.controller.grid_rows:
                            continue
                        note = self.controller.grid_to_note(x, y)
                        if note is not None:
                            self.controller.set_led(note, color)
                positiveX += 1
                negativeX -= 1
                positiveY += 1


            # for radius in range(max_radius + 1):
            #     # Draw ring at current radius
            #     for dx in range(-radius, radius + 1):
            #         for dy in range(-radius, radius + 1):
            #             if dx*dx + dy*dy == radius*radius or \
            #                (radius > 0 and dx*dx + dy*dy < radius*radius and 
            #                 (dx-1)*(dx-1) + (dy-1)*(dy-1) >= (radius-1)*(radius-1)):
            #                 x = center_x + dx
            #                 y = center_y + dy
            #                 if 0 <= x <= 7 and 0 <= y <= 9:
            #                     note = self.controller.grid_to_note(x, y)
            #                     if note is not None:
            #                         # Fade out based on radius
            #                         fade_color = max(1, color - (radius * 15))
            #                         self.controller.set_led(note, fade_color)
                
            #     time.sleep(speed)
                
            #     # Clear previous ring
            #     if radius > 0:
            #         for dx in range(-(radius-1), radius):
            #             for dy in range(-(radius-1), radius):
            #                 if dx*dx + dy*dy == (radius-1)*(radius-1):
            #                     x = center_x + dx
            #                     y = center_y + dy
            #                     if 0 <= x <= 7 and 0 <= y <= 9:
            #                         note = self.controller.grid_to_note(x, y)
            #                         if note is not None:
            #                             self.controller.set_led(note, 0)
        
        thread = threading.Thread(target=ripple, daemon=True)
        thread.start()

    RING_DEPTH = 2

    def single_radial_wave(self, center_x: int, center_y: int, color: int = 127,
                          speed: float = 0.07, on_done: Optional[Callable[[], None]] = None):
        """
        One-shot radial wave from (center_x, center_y) expanding over the entire grid.
        Keeps RING_DEPTH rings visible at a time (draw new ring, clear ring from depth steps back).
        Calls on_done when finished.
        """
        num_cols = self.controller.grid_cols
        num_rows = self.controller.grid_rows
        max_radius = int(math.ceil(math.hypot(num_cols - 1, num_rows - 1))) + 1
        depth = self.RING_DEPTH

        def wave():
            try:
                hue_offset = random.randint(0, 126)
                for r in range(max_radius + 1):
                    # Clear the ring that is now depth steps behind
                    if r >= depth:
                        clear_r = r - depth
                        for x in range(num_cols):
                            for y in range(num_rows):
                                d = math.hypot(x - center_x, y - center_y)
                                if abs(round(d) - clear_r) < 0.5:
                                    note = self.controller.grid_to_note(x, y)
                                    if note is not None:
                                        self.controller.set_led(note, 0)
                    # Draw ring at current radius
                    ring_color = (1 + (hue_offset + r * 12) % 127)
                    for x in range(num_cols):
                        for y in range(num_rows):
                            d = math.hypot(x - center_x, y - center_y)
                            if abs(round(d) - r) < 0.5:
                                note = self.controller.grid_to_note(x, y)
                                if note is not None:
                                    self.controller.set_led(note, ring_color)
                    time.sleep(speed)
                # Clear the last 'depth' rings when wave finishes
                for clear_r in range(max_radius - depth + 1, max_radius + 1):
                    for x in range(num_cols):
                        for y in range(num_rows):
                            d = math.hypot(x - center_x, y - center_y)
                            if abs(round(d) - clear_r) < 0.5:
                                note = self.controller.grid_to_note(x, y)
                                if note is not None:
                                    self.controller.set_led(note, 0)
            finally:
                if on_done:
                    on_done()
        thread = threading.Thread(target=wave, daemon=True)
        thread.start()

    def horizontal_wave_animation(self, color: int = 127, speed: float = 0.04,
                                  stop_event: Optional[threading.Event] = None):
        """
        Horizontal wave: infinite vertical bands of solid color panning left to right.
        Bands use a palette; colors blended cyclically (period 64).
        """
        if stop_event is None:
            stop_event = threading.Event()
        num_cols = self.controller.grid_cols
        num_rows = self.controller.grid_rows
        band_width = 3
        units_per_sec = 1.8
        frame_interval = 0.02
        palette_size = 8
        palette = [1 + i * (HUE_PERIOD - 1) // (palette_size - 1) for i in range(palette_size)]
        pos_scale = num_cols / max(1, num_cols - 1)

        def run():
            start = time.time()
            while not stop_event.is_set():
                elapsed = time.time() - start
                shift = elapsed * units_per_sec
                for x in range(num_cols):
                    pos = (x + shift) / band_width * pos_scale
                    band_i = int(pos) % palette_size
                    band_next = (band_i + 1) % palette_size
                    frac = pos - int(pos)
                    c = _cyclic_lerp(palette[band_i], palette[band_next], frac)
                    for y in range(num_rows):
                        note = self.controller.grid_to_note(x, y)
                        if note is not None:
                            self.controller.set_led(note, c)
                time.sleep(frame_interval)
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return stop_event

    def vertical_wave_animation(self, color: int = 127, speed: float = 0.04,
                                stop_event: Optional[threading.Event] = None):
        """
        Vertical wave: infinite horizontal bands of solid color panning top to bottom.
        Same logic as horizontal_wave_animation but with y/rows as the band axis.
        Colors blended cyclically (period 64).
        """
        if stop_event is None:
            stop_event = threading.Event()
        num_cols = self.controller.grid_cols
        num_rows = self.controller.grid_rows
        band_width = 3
        units_per_sec = 1.8
        frame_interval = 0.02
        palette_size = 8
        palette = [1 + i * (HUE_PERIOD - 1) // (palette_size - 1) for i in range(palette_size)]
        pos_scale = num_rows / max(1, num_rows - 1)

        def run():
            start = time.time()
            while not stop_event.is_set():
                elapsed = time.time() - start
                shift = elapsed * units_per_sec
                for y in range(num_rows):
                    pos = (y + shift) / band_width * pos_scale
                    band_i = int(pos) % palette_size
                    band_next = (band_i + 1) % palette_size
                    frac = pos - int(pos)
                    c = _cyclic_lerp(palette[band_i], palette[band_next], frac)
                    for x in range(num_cols):
                        note = self.controller.grid_to_note(x, y)
                        if note is not None:
                            self.controller.set_led(note, c)
                time.sleep(frame_interval)
        thread = threading.Thread(target=run, daemon=True)
        thread.start()
        return stop_event

    def pulse_animation(self, notes: List[int], color: int = 127, 
                       speed: float = 0.05, stop_event: Optional[threading.Event] = None):
        """
        Pulse animation for a list of buttons
        
        Args:
            notes: List of MIDI note numbers
            color: Base color
            speed: Pulse speed
            stop_event: Event to stop the animation
        """
        if stop_event is None:
            stop_event = threading.Event()
        
        def pulse():
            while not stop_event.is_set():
                # Pulse up
                for brightness in range(0, color + 1, 5):
                    if stop_event.is_set():
                        break
                    for note in notes:
                        self.controller.set_led(note, brightness)
                    time.sleep(speed)
                
                # Pulse down
                for brightness in range(color, -1, -5):
                    if stop_event.is_set():
                        break
                    for note in notes:
                        self.controller.set_led(note, brightness)
                    time.sleep(speed)
        
        thread = threading.Thread(target=pulse, daemon=True)
        thread.start()
        return stop_event
    
    def rainbow_cycle(self, speed: float = 0.1, stop_event: Optional[threading.Event] = None):
        """
        Rainbow cycle animation across the grid
        
        Args:
            speed: Animation speed
            stop_event: Event to stop the animation
        """
        if stop_event is None:
            stop_event = threading.Event()
        
        def rainbow():
            hue_offset = 0
            while not stop_event.is_set():
                for x in range(self.controller.grid_cols):
                    for y in range(self.controller.grid_rows):
                        note = self.controller.grid_to_note(x, y)
                        if note is not None:
                            hue = (hue_offset + x + y) % 127
                            self.controller.set_led(note, hue + 1)
                
                hue_offset = (hue_offset + 1) % 127
                time.sleep(speed)
        
        thread = threading.Thread(target=rainbow, daemon=True)
        thread.start()
        return stop_event
    
    def pattern_animation(self, pattern: List[List[int]], 
                         speed: float = 0.5, stop_event: Optional[threading.Event] = None):
        """
        Display a repeating pattern
        
        Args:
            pattern: 8x8 grid of color values (0-127)
            speed: Time between pattern updates
            stop_event: Event to stop the animation
        """
        if stop_event is None:
            stop_event = threading.Event()
        
        def display_pattern():
            while not stop_event.is_set():
                for y in range(min(self.controller.grid_rows, len(pattern))):
                    row = pattern[y] if y < len(pattern) else []
                    for x in range(min(self.controller.grid_cols, len(row))):
                        note = self.controller.grid_to_note(x, y)
                        if note is not None:
                            color = pattern[y][x]
                            self.controller.set_led(note, color)
                time.sleep(speed)
        
        thread = threading.Thread(target=display_pattern, daemon=True)
        thread.start()
        return stop_event
    
    def clear_all(self):
        """Clear all animations and turn off LEDs"""
        for event in self.animation_stop_flags.values():
            event.set()
        self.animation_stop_flags.clear()
        self.controller.clear_all()
