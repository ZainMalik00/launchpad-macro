"""
Color Converter
Converts hex color codes to Launchpad MK2 velocity values (0-127)
"""
import re
from typing import Union, Tuple, Optional
from functools import lru_cache


# Approximate Launchpad MK2 color palette (velocity 1-127)
# Based on common Launchpad color patterns: red, green, amber, yellow, and brightness variations
# This is an approximation - the exact mapping would require the official lookup table
_LAUNCHPAD_COLOR_PALETTE = None


def _generate_launchpad_palette() -> list:
    """
    Generate an approximate Launchpad MK2 color palette.
    Creates 127 colors covering the typical Launchpad color range.
    
    Returns:
        List of (R, G, B) tuples for velocities 1-127
    """
    palette = []
    
    # Generate colors based on Launchpad's typical color system
    # The Launchpad uses red, green, amber (red+green), and various brightness levels
    
    # Off (velocity 0) - not included in palette
    # Velocities 1-127:
    
    # Red variations (low to high brightness)
    for i in range(16):
        brightness = int(255 * (i + 1) / 16)
        palette.append((brightness, 0, 0))  # Pure red
    
    # Green variations
    for i in range(16):
        brightness = int(255 * (i + 1) / 16)
        palette.append((0, brightness, 0))  # Pure green
    
    # Amber/Yellow variations (red + green)
    for i in range(16):
        brightness = int(255 * (i + 1) / 16)
        palette.append((brightness, brightness, 0))  # Amber/yellow
    
    # Orange variations (more red than green)
    for i in range(12):
        brightness = int(255 * (i + 1) / 12)
        palette.append((brightness, int(brightness * 0.5), 0))
    
    # Yellow-green variations
    for i in range(12):
        brightness = int(255 * (i + 1) / 12)
        palette.append((int(brightness * 0.5), brightness, 0))
    
    # White variations (all channels equal)
    for i in range(15):
        brightness = int(255 * (i + 1) / 15)
        palette.append((brightness, brightness, brightness))
    
    # Fill remaining slots with interpolated colors
    remaining = 127 - len(palette)
    for i in range(remaining):
        # Create a gradient across the color spectrum
        hue = (i / remaining) * 360
        # Simple HSV to RGB conversion for remaining colors
        import colorsys
        rgb = colorsys.hsv_to_rgb(hue / 360, 1.0, 0.8)
        palette.append((int(rgb[0] * 255), int(rgb[1] * 255), int(rgb[2] * 255)))
    
    return palette[:127]  # Ensure exactly 127 colors


def _get_launchpad_palette() -> list:
    """Get or generate the Launchpad color palette (lazy initialization)"""
    global _LAUNCHPAD_COLOR_PALETTE
    if _LAUNCHPAD_COLOR_PALETTE is None:
        _LAUNCHPAD_COLOR_PALETTE = _generate_launchpad_palette()
    return _LAUNCHPAD_COLOR_PALETTE


def velocity_to_hex(velocity: int) -> str:
    """
    Convert a Launchpad velocity (0-127) to a display hex color #RRGGBB.
    Velocity 0 (off) returns a dark gray; 1-127 use the palette.

    Args:
        velocity: Launchpad velocity (0-127)

    Returns:
        Hex string e.g. "#386826"
    """
    velocity = max(0, min(127, int(velocity)))
    if velocity == 0:
        return "#404040"
    palette = _get_launchpad_palette()
    r, g, b = palette[velocity - 1]
    return f"#{r:02x}{g:02x}{b:02x}"


def parse_hex_color(hex_str: str) -> Optional[Tuple[int, int, int]]:
    """
    Parse a hex color string and return RGB tuple (0-255).
    
    Supports formats:
    - #RRGGBB (e.g., #FF5733)
    - RRGGBB (e.g., FF5733)
    - #RGB (e.g., #F73) - expands to #FF7733
    - RGB (e.g., F73)
    
    Args:
        hex_str: Hex color string
        
    Returns:
        Tuple of (R, G, B) values (0-255), or None if invalid
    """
    if not hex_str:
        return None
    
    # Remove leading # if present
    hex_str = hex_str.strip().lstrip('#')
    
    # Validate hex characters
    if not re.match(r'^[0-9A-Fa-f]+$', hex_str):
        return None
    
    # Handle 3-digit hex (expand to 6 digits)
    if len(hex_str) == 3:
        hex_str = ''.join(c * 2 for c in hex_str)
    
    # Must be 6 digits now
    if len(hex_str) != 6:
        return None
    
    try:
        r = int(hex_str[0:2], 16)
        g = int(hex_str[2:4], 16)
        b = int(hex_str[4:6], 16)
        return (r, g, b)
    except ValueError:
        return None


def rgb_to_velocity(rgb: Tuple[int, int, int]) -> int:
    """
    Convert RGB color to Launchpad MK2 velocity value (1-127).
    Uses color distance algorithm to find the closest match.
    
    Args:
        rgb: Tuple of (R, G, B) values (0-255)
        
    Returns:
        Velocity value (1-127), or 1 if conversion fails
    """
    if not rgb or len(rgb) != 3:
        return 1
    
    r, g, b = rgb
    
    # Clamp values
    r = max(0, min(255, r))
    g = max(0, min(255, g))
    b = max(0, min(255, b))
    
    palette = _get_launchpad_palette()
    
    # Find closest color using Euclidean distance
    min_distance = float('inf')
    best_velocity = 1
    
    for velocity, (pr, pg, pb) in enumerate(palette, start=1):
        # Calculate Euclidean distance in RGB space
        distance = ((r - pr) ** 2 + (g - pg) ** 2 + (b - pb) ** 2) ** 0.5
        
        if distance < min_distance:
            min_distance = distance
            best_velocity = velocity
    
    return best_velocity


@lru_cache(maxsize=256)
def resolve_color(color_value: Union[str, int]) -> int:
    """
    Resolve a color value to a Launchpad velocity (0-127).
    Accepts either hex string or integer.
    
    Args:
        color_value: Hex color string (e.g., "#FF5733") or integer (0-127)
        
    Returns:
        Velocity value (0-127)
        
    Examples:
        resolve_color("#FF5733") -> 1-127 (closest match)
        resolve_color(60) -> 60
        resolve_color("60") -> 60 (if it's a string number)
    """
    # Handle None or empty
    if color_value is None:
        return 0
    
    # If it's already an integer, validate and return
    if isinstance(color_value, int):
        return max(0, min(127, color_value))
    
    # If it's a string, try to parse
    if isinstance(color_value, str):
        # Try parsing as integer first
        try:
            int_value = int(color_value)
            return max(0, min(127, int_value))
        except ValueError:
            pass
        
        # Try parsing as hex color
        rgb = parse_hex_color(color_value)
        if rgb:
            return rgb_to_velocity(rgb)
    
    # Default to off if we can't parse
    return 0
