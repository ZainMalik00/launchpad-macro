"""
Load and validate per-device Launchpad configs from launchpad_configs/*.json.
Normalizes CC fields to a common shape (list of CC numbers per region).
"""
import json
from pathlib import Path
from typing import Dict, List, Optional


REQUIRED_KEYS = ("display_name", "grid_cols", "grid_rows")
CC_KEYS = ("control_cc_top_row", "control_cc_bottom_row", "control_cc_left_column", "control_cc_right_column")


def _normalize_cc_list(value: List[int]) -> List[int]:
    """
    Normalize a CC field from JSON: [a, b] with exactly two elements and a <= b
    is treated as inclusive range a..b; otherwise treat as explicit list of CCs.
    """
    if not value or not isinstance(value, list):
        return []
    if len(value) == 2 and isinstance(value[0], (int, float)) and isinstance(value[1], (int, float)):
        a, b = int(value[0]), int(value[1])
        if a <= b:
            return list(range(a, b + 1))
    return [int(x) for x in value if isinstance(x, (int, float))]


def get_device_config(launchpad_type: str, configs_dir: Optional[Path] = None) -> Optional[Dict]:
    """
    Load and validate device config for the given launchpad type.
    Normalizes all control_cc_* fields to lists of CC numbers.

    Args:
        launchpad_type: Key matching filename without .json (e.g. "mk2", "pro").
        configs_dir: Directory containing launchpad_configs. If None, uses caller's
                     directory (caller should pass Path(__file__).parent for project root).

    Returns:
        Normalized config dict, or None if file missing or invalid.
    """
    if configs_dir is None:
        configs_dir = Path(__file__).resolve().parent
    config_path = configs_dir / "launchpad_configs" / f"{launchpad_type}.json"
    if not config_path.is_file():
        return None
    try:
        with open(config_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    except (json.JSONDecodeError, OSError):
        return None
    for key in REQUIRED_KEYS:
        if key not in data:
            return None
    if not isinstance(data.get("grid_cols"), (int, float)) or not isinstance(data.get("grid_rows"), (int, float)):
        return None
    # Build normalized config
    normalized = {
        "display_name": str(data["display_name"]),
        "grid_cols": int(data["grid_cols"]),
        "grid_rows": int(data["grid_rows"]),
    }
    for key in CC_KEYS:
        raw = data.get(key)
        if raw is None:
            raw = []
        if not isinstance(raw, list):
            raw = []
        normalized[key] = _normalize_cc_list(raw)
    # Union of all CCs for convenience
    all_cc: List[int] = []
    for key in CC_KEYS:
        all_cc.extend(normalized[key])
    normalized["control_cc_all"] = list(dict.fromkeys(all_cc))  # preserve order, no dupes
    return normalized


def list_available_configs(configs_dir: Optional[Path] = None) -> List[tuple]:
    """
    List available launchpad types and their display names by scanning
    launchpad_configs/*.json.

    Returns:
        List of (type_key, display_name) tuples, e.g. [("mk2", "Launchpad MK2"), ...].
    """
    if configs_dir is None:
        configs_dir = Path(__file__).resolve().parent
    configs_folder = configs_dir / "launchpad_configs"
    if not configs_folder.is_dir():
        return []
    result = []
    for path in sorted(configs_folder.glob("*.json")):
        key = path.stem
        cfg = get_device_config(key, configs_dir)
        if cfg:
            result.append((key, cfg["display_name"]))
    return result
