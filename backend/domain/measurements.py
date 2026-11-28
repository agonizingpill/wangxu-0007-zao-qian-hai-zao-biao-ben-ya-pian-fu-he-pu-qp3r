"""Encode bench observations consistently for new scans and historical cards."""
from domain.contracts import OpticalIn

OPTICAL_FIELDS = (
    "scan_dpi", "background", "edge_clearance_mm", "fold_pct", "reflection_pct", "label_visible"
)
BACKGROUND = ("neutral", "warm", "dark")
FEATURE_NAMES = (
    "scan_dpi", "edge_clearance_mm", "fold_pct", "reflection_pct", "label_visible",
    *(f"background_{name}" for name in BACKGROUND),
)
DISCRETE_FEATURES = (False, False, False, False, True, True, True, True)


def values(optics: OpticalIn):
    return tuple(getattr(optics, key) for key in OPTICAL_FIELDS)


def encode(optics: dict):
    return (optics["scan_dpi"], optics["edge_clearance_mm"], optics["fold_pct"], optics["reflection_pct"],
            float(optics["label_visible"]), *(float(optics["background"] == name) for name in BACKGROUND))
