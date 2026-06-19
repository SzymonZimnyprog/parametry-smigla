"""Gotowe rozwiązania (presety) śmigieł + integracja z doborem liczby łopat.

Każdy preset to kompletna, realistyczna specyfikacja śmigła wraz z metadanymi
punktu pracy (``meta``: zastosowanie, moc, obroty, prędkość), dzięki którym
można automatycznie **dobrać liczbę łopat** selektorem
(:func:`recommend_blades`) i od razu zbudować geometrię z rekomendowaną liczbą
(:func:`build_spec(..., auto_blades=True)`).

Lista presetów: :data:`PRESETS` (klucze) / :func:`list_presets`.
"""

from __future__ import annotations

import copy
from typing import Any, Dict, List, Optional

from .parameters import PropellerSpec
from .selector import BladeCountResult, select_blade_count

# --------------------------------------------------------------------------- #
# Definicje presetów                                                          #
# --------------------------------------------------------------------------- #
PRESETS: Dict[str, Dict[str, Any]] = {
    # ---------------- Drony / modele ---------------- #
    "drone_5045": {
        "name": "drone_5045",
        "num_blades": 2,
        "units": "in",
        "diameter": 5.0,
        "hand": "right",
        "blade": {
            "airfoil": {"kind": "clark_y"},
            "chord": {"kind": "spline", "points": [[0.0, 0.32], [0.35, 0.62],
                                                    [0.7, 0.55], [1.0, 0.12]]},
            "pitch": {"mode": "geometric", "pitch": 4.5},
            "thickness": {"kind": "linear", "root": 0.13, "tip": 0.06},
            "n_sections": 22, "section_points": 110, "stack_fraction": 0.30,
        },
        "hub": {"diameter": 0.55, "length": 0.32, "bore_diameter": 0.197,  # 5 mm
                "bolt_count": 0},
        "meta": {"application": "uav", "power_kw": 0.18, "rpm": 24000,
                 "forward_speed_ms": 0.0,
                 "description": "Wyścigowe 5×4.5 (FPV). Mała średnica, wysokie obroty."},
    },
    "drone_heavy_1855": {
        "name": "drone_heavy_1855",
        "num_blades": 2,
        "units": "in",
        "diameter": 18.0,
        "hand": "right",
        "blade": {
            "airfoil": {"kind": "clark_y"},
            "chord": {"kind": "spline", "points": [[0.0, 1.0], [0.4, 1.8],
                                                   [0.75, 1.55], [1.0, 0.4]]},
            "pitch": {"mode": "geometric", "pitch": 5.5},
            "thickness": {"kind": "linear", "root": 0.15, "tip": 0.07},
            "n_sections": 24, "section_points": 120,
        },
        "hub": {"diameter": 1.4, "length": 0.7, "bore_diameter": 0.315, "bolt_count": 0},
        "meta": {"application": "uav", "power_kw": 1.2, "rpm": 4500,
                 "forward_speed_ms": 0.0,
                 "description": "Udźwigowy multirotor 18×5.5 (low-RPM, cichy)."},
    },
    "rc_aircraft_11x7": {
        "name": "rc_aircraft_11x7",
        "num_blades": 2,
        "units": "in",
        "diameter": 11.0,
        "blade": {
            "airfoil": {"kind": "clark_y"},
            "chord": {"kind": "spline", "points": [[0.0, 0.6], [0.4, 1.05],
                                                   [0.7, 0.95], [1.0, 0.25]]},
            "pitch": {"mode": "geometric", "pitch": 7.0},
            "thickness": {"kind": "linear", "root": 0.14, "tip": 0.07},
            "n_sections": 22, "section_points": 110,
        },
        "hub": {"diameter": 1.0, "length": 0.5, "bore_diameter": 0.25},
        "meta": {"application": "aircraft", "power_kw": 0.8, "rpm": 11000,
                 "forward_speed_ms": 25.0,
                 "description": "Aeromodelarskie 11×7 (np. spalinowe .46)."},
    },

    # ---------------- Lotnictwo ---------------- #
    "ul_aircraft": {
        "name": "ul_aircraft",
        "num_blades": 3,
        "units": "mm",
        "diameter": 1700.0,
        "blade": {
            "airfoil": {"kind": "clark_y"},
            "airfoil_tip": {"kind": "naca4", "code": "4409"},
            "chord": {"kind": "spline", "points": [[0.0, 90], [0.35, 150],
                                                   [0.7, 130], [1.0, 45]]},
            "pitch": {"mode": "geometric", "pitch": 1100.0},
            "thickness": {"kind": "spline", "points": [[0.0, 0.22], [0.5, 0.12],
                                                       [1.0, 0.08]]},
            "n_sections": 26, "section_points": 130, "stack_fraction": 0.33,
        },
        "hub": {"diameter": 130, "length": 70, "bore_diameter": 0,
                "bolt_circle_diameter": 75, "bolt_count": 6, "bolt_diameter": 8,
                "spinner": True, "spinner_height": 140},
        "meta": {"application": "aircraft", "power_kw": 75, "rpm": 2700,
                 "forward_speed_ms": 50.0,
                 "description": "Śmigło ultralekkiego/UL ~1.7 m (np. Rotax 912)."},
    },
    "paramotor_125": {
        "name": "paramotor_125",
        "num_blades": 2,
        "units": "mm",
        "diameter": 1250.0,
        "blade": {
            "airfoil": {"kind": "clark_y"},
            "chord": {"kind": "spline", "points": [[0.0, 70], [0.4, 120],
                                                   [0.75, 100], [1.0, 35]]},
            "pitch": {"mode": "geometric", "pitch": 600.0},
            "thickness": {"kind": "linear", "root": 0.18, "tip": 0.08},
            "n_sections": 24, "section_points": 120,
        },
        "hub": {"diameter": 90, "length": 30, "bolt_circle_diameter": 60,
                "bolt_count": 4, "bolt_diameter": 6},
        "meta": {"application": "aircraft", "power_kw": 15, "rpm": 2600,
                 "forward_speed_ms": 12.0,
                 "description": "Paramotor/PPG ~1.25 m, napęd pchający."},
    },

    # ---------------- Woda ---------------- #
    "marine_outboard": {
        "name": "marine_outboard",
        "num_blades": 3,
        "units": "mm",
        "diameter": 330.0,
        "blade": {
            "airfoil": {"kind": "naca4", "code": "0015"},
            "chord": {"kind": "spline", "points": [[0.0, 70], [0.5, 120],
                                                   [0.85, 110], [1.0, 60]]},
            "pitch": {"mode": "geometric", "pitch": 330.0},
            "thickness": {"kind": "linear", "root": 0.18, "tip": 0.08},
            "rake": {"kind": "linear", "root": 0.0, "tip": 25.0},
            "n_sections": 24, "section_points": 120, "stack_fraction": 0.40,
            "tip_chord_frac": 0.5,
        },
        "hub": {"diameter": 60, "length": 70, "bore_diameter": 28, "bore_type": "plain"},
        "meta": {"application": "marine", "power_kw": 37, "rpm": 2500,
                 "forward_speed_ms": 8.0, "depth_m": 0.4,
                 "description": "Śmigło silnika zaburtowego ~13″, 3-łopatowe."},
    },

    # ---------------- Wiatr ---------------- #
    "wind_turbine_2m": {
        "name": "wind_turbine_2m",
        "num_blades": 3,
        "units": "mm",
        "diameter": 2000.0,
        "blade": {
            "airfoil": {"kind": "naca4", "code": "4415"},
            "chord": {"kind": "spline", "points": [[0.0, 160], [0.3, 130],
                                                   [0.7, 80], [1.0, 45]]},
            "pitch": {"mode": "beta", "beta_dist": {"kind": "spline",
                      "points": [[0.0, 28], [0.3, 16], [0.7, 7], [1.0, 3]]}},
            "thickness": {"kind": "spline", "points": [[0.0, 0.30], [0.4, 0.18],
                                                       [1.0, 0.12]]},
            "n_sections": 26, "section_points": 130, "stack_fraction": 0.30,
        },
        "hub": {"diameter": 180, "length": 90, "bore_diameter": 0,
                "bolt_circle_diameter": 110, "bolt_count": 6, "bolt_diameter": 10,
                "spinner": True, "spinner_height": 160},
        "meta": {"application": "wind", "tsr": 7.0, "rpm": 400,
                 "wind_speed_ms": 11.0,
                 "description": "Mała turbina wiatrowa HAWT Ø2 m, 3-łopatowa."},
    },

    # ---------------- Wentylatory ---------------- #
    "hvac_fan_600": {
        "name": "hvac_fan_600",
        "num_blades": 5,
        "units": "mm",
        "diameter": 600.0,
        "blade": {
            "airfoil": {"kind": "naca4", "code": "4412"},
            "chord": {"kind": "spline", "points": [[0.0, 70], [0.5, 110],
                                                   [1.0, 95]]},
            "pitch": {"mode": "geometric", "pitch": 450.0},
            "thickness": {"kind": "linear", "root": 0.12, "tip": 0.08},
            "n_sections": 20, "section_points": 110, "tip_chord_frac": 0.7,
        },
        "hub": {"diameter": 150, "length": 40, "bore_diameter": 25, "bore_type": "keyed",
                "key_width": 8, "key_depth": 3.3},
        "meta": {"application": "fan", "power_kw": 2.0, "rpm": 900,
                 "forward_speed_ms": 0.0,
                 "description": "Wentylator osiowy HVAC Ø600, 5 łopat (cichy)."},
    },
    "edf_70mm": {
        "name": "edf_70mm",
        "num_blades": 7,
        "units": "mm",
        "diameter": 70.0,
        "blade": {
            "airfoil": {"kind": "naca4", "code": "0010"},
            "chord": {"kind": "spline", "points": [[0.0, 9], [0.5, 14], [1.0, 8]]},
            "pitch": {"mode": "geometric", "pitch": 95.0},
            "thickness": {"kind": "linear", "root": 0.10, "tip": 0.05},
            "n_sections": 18, "section_points": 100, "tip_chord_frac": 0.85,
        },
        "hub": {"diameter": 30, "length": 22, "bore_diameter": 5},
        "meta": {"application": "ducted", "power_kw": 2.5, "rpm": 33000,
                 "forward_speed_ms": 0.0,
                 "description": "Wirnik EDF 70 mm, wysokoobrotowy, wielołopatowy."},
    },

    # ---------------- Pełne wentylatory kanałowe (EDF) ---------------- #
    "edf_70mm_full": {
        "name": "edf_70mm_full",
        "num_blades": 5,
        "units": "mm",
        "diameter": 70.0,
        "blade": {
            "airfoil": {"kind": "naca4", "code": "0010"},
            "chord": {"kind": "spline", "points": [[0.0, 10], [0.5, 15], [1.0, 8]]},
            "pitch": {"mode": "geometric", "pitch": 110.0},
            "thickness": {"kind": "linear", "root": 0.10, "tip": 0.05},
            "n_sections": 16, "section_points": 90, "tip_chord_frac": 0.85,
        },
        "hub": {"diameter": 28, "length": 22, "spinner": True, "spinner_height": 20,
                "bore_diameter": 5},
        "duct": {"exit_area_ratio": 0.86},
        "stator": {"count": 0, "stagger": 22, "airfoil": {"kind": "naca4", "code": "0012"}},
        "center_body": {"tail_shape": "ogive", "motor_bore": 6},
        "meta": {"application": "ducted", "power_kw": 2.5, "rpm": 33000,
                 "description": "Kompletny EDF 70 mm: wirnik + kanał + stojan + kadłub."},
    },
    "edf_90mm_full": {
        "name": "edf_90mm_full",
        "num_blades": 7,
        "units": "mm",
        "diameter": 90.0,
        "blade": {
            "airfoil": {"kind": "naca4", "code": "0009"},
            "chord": {"kind": "spline", "points": [[0.0, 12], [0.5, 18], [1.0, 9]]},
            "pitch": {"mode": "geometric", "pitch": 150.0},
            "thickness": {"kind": "linear", "root": 0.09, "tip": 0.05},
            "n_sections": 16, "section_points": 90, "tip_chord_frac": 0.85,
        },
        "hub": {"diameter": 36, "length": 28, "spinner": True, "spinner_height": 26,
                "bore_diameter": 6},
        "duct": {"exit_area_ratio": 0.84, "auto_wall_frac": 0.07},
        "stator": {"count": 0, "stagger": 24, "airfoil": {"kind": "naca4", "code": "0012"}},
        "center_body": {"tail_shape": "ogive", "motor_bore": 8},
        "meta": {"application": "ducted", "power_kw": 6.0, "rpm": 26000,
                 "description": "Kompletny EDF 90 mm, 7-łopatowy (większy ciąg)."},
    },
    "edf_120mm_full": {
        "name": "edf_120mm_full",
        "num_blades": 9,
        "units": "mm",
        "diameter": 120.0,
        "blade": {
            "airfoil": {"kind": "naca4", "code": "0008"},
            "chord": {"kind": "spline", "points": [[0.0, 15], [0.5, 22], [1.0, 11]]},
            "pitch": {"mode": "geometric", "pitch": 210.0},
            "thickness": {"kind": "linear", "root": 0.09, "tip": 0.05},
            "n_sections": 16, "section_points": 90, "tip_chord_frac": 0.85,
        },
        "hub": {"diameter": 48, "length": 34, "spinner": True, "spinner_height": 34,
                "bore_diameter": 8},
        "duct": {"exit_area_ratio": 0.82},
        "stator": {"count": 0, "stagger": 24, "airfoil": {"kind": "naca4", "code": "0012"}},
        "center_body": {"tail_shape": "ogive", "motor_bore": 10},
        "meta": {"application": "ducted", "power_kw": 12.0, "rpm": 20000,
                 "description": "Kompletny EDF 120 mm, 9-łopatowy (duży model odrzutowy)."},
    },
}

# aliasy nazw
_ALIASES = {
    "5045": "drone_5045", "5x4.5": "drone_5045",
    "ul": "ul_aircraft", "rotax": "ul_aircraft",
    "outboard": "marine_outboard", "marine": "marine_outboard",
    "wind": "wind_turbine_2m", "turbine": "wind_turbine_2m",
    "fan": "hvac_fan_600", "hvac": "hvac_fan_600",
    "edf": "edf_70mm_full", "edf70": "edf_70mm_full", "edf_full": "edf_70mm_full",
    "edf90": "edf_90mm_full", "edf120": "edf_120mm_full",
}


def is_edf_preset(name: str) -> bool:
    """Czy preset opisuje wentylator kanałowy (ma sekcję ``duct``)."""
    return "duct" in PRESETS.get(_resolve(name), {})


# --------------------------------------------------------------------------- #
def list_presets() -> List[str]:
    return sorted(PRESETS.keys())


def describe_presets() -> str:
    lines = ["Dostępne gotowe rozwiązania (presety):", ""]
    for key in list_presets():
        p = PRESETS[key]
        meta = p.get("meta", {})
        tag = "EDF" if "duct" in p else meta.get("application", "-")
        lines.append(
            f"  {key:<22} {p['num_blades']}× Ø{p['diameter']:g}{p['units']:<3}"
            f"  [{tag}]  {meta.get('description', '')}"
        )
    lines.append("")
    lines.append("Presety EDF (z kanałem) buduj poleceniem `edf`, pozostałe `generate`.")
    return "\n".join(lines)


def _resolve(name: str) -> str:
    key = (name or "").strip().lower()
    key = _ALIASES.get(key, key)
    if key not in PRESETS:
        raise KeyError(
            f"Nieznany preset: {name!r}. Dostępne: {', '.join(list_presets())}"
        )
    return key


def _deep_merge(base: dict, over: dict) -> dict:
    out = copy.deepcopy(base)
    for k, v in over.items():
        if isinstance(v, dict) and isinstance(out.get(k), dict):
            out[k] = _deep_merge(out[k], v)
        else:
            out[k] = copy.deepcopy(v)
    return out


def get_preset_dict(name: str) -> Dict[str, Any]:
    """Zwraca kopię słownika presetu."""
    return copy.deepcopy(PRESETS[_resolve(name)])


def recommend_blades(name: str, priority: str = "balanced", **kw) -> BladeCountResult:
    """Dobiera liczbę łopat dla presetu na podstawie jego punktu pracy (``meta``)."""
    key = _resolve(name)
    p = PRESETS[key]
    meta = dict(p.get("meta", {}))
    meta.update(kw)
    scale = {"in": 0.0254, "mm": 0.001, "cm": 0.01, "m": 1.0}.get(p.get("units", "mm"), 0.001)
    diameter_m = p["diameter"] * scale
    return select_blade_count(
        application=meta.get("application", "generic"),
        power_kw=meta.get("power_kw"),
        rpm=meta.get("rpm"),
        diameter_m=meta.get("diameter_m", diameter_m),
        forward_speed_ms=meta.get("forward_speed_ms", 0.0),
        priority=priority,
        tsr=meta.get("tsr"),
        wind_speed_ms=meta.get("wind_speed_ms"),
        depth_m=meta.get("depth_m", 0.6),
    )


def build_spec(name: str, blades: Optional[int] = None, auto_blades: bool = False,
               priority: str = "balanced", **overrides) -> PropellerSpec:
    """Buduje :class:`PropellerSpec` z presetu, z opcjonalnymi nadpisaniami.

    Parameters
    ----------
    blades:
        Wymuszona liczba łopat (nadpisuje preset).
    auto_blades:
        Jeśli ``True`` — liczba łopat zostanie dobrana selektorem dla punktu
        pracy presetu (z uwzględnieniem ``priority``).
    overrides:
        Dowolne nadpisania (scalane głęboko), np. ``diameter=...``,
        ``blade={...}``, ``hub={...}``.
    """
    d = get_preset_dict(name)
    if overrides:
        d = _deep_merge(d, overrides)
    if auto_blades:
        rec = recommend_blades(name, priority=priority)
        d["num_blades"] = rec.recommended
        d.setdefault("meta", {})["blade_selection"] = {
            "recommended": rec.recommended, "priority": priority,
            "rationale": rec.rationale,
        }
    if blades is not None:
        d["num_blades"] = int(blades)
    return PropellerSpec.from_dict(d)
