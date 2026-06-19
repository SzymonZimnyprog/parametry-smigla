"""Przykład 6: kompletny wentylator kanałowy (EDF) z doborem kierownic.

Buduje EDF (wirnik + kanał + stojan + kadłub), z automatycznym doborem liczby
kierownic wg kryterium Tylera–Sofrina, eksportuje STEP i wypisuje osiągi.

Uruchom:  python examples/06_edf_ducted_fan.py
"""

from propgen.edf import EDF
from propgen.parameters import PropellerSpec
from propgen.selector import select_stator_count

# --- dobór liczby kierownic dla 5-łopatowego wirnika (Ma końcówki ~0.6) ---
print(select_stator_count(rotor_blades=5, tip_mach=0.6, priority="quiet"))
print()

# --- pełna specyfikacja EDF 80 mm ---
spec = PropellerSpec.from_dict({
    "name": "edf_80mm",
    "num_blades": 5,
    "units": "mm",
    "diameter": 80.0,
    "blade": {
        "airfoil": {"kind": "naca4", "code": "0010"},
        "chord": {"kind": "spline", "points": [[0.0, 11], [0.5, 17], [1.0, 9]]},
        "pitch": {"mode": "geometric", "pitch": 130.0},
        "thickness": {"kind": "linear", "root": 0.10, "tip": 0.05},
        "n_sections": 16, "section_points": 90, "tip_chord_frac": 0.85,
    },
    "hub": {"diameter": 32, "length": 24, "spinner": True, "spinner_height": 22,
            "bore_diameter": 5},
    "duct": {"exit_area_ratio": 0.85},          # dysza zbieżna
    "stator": {"count": 0, "stagger": 22},      # 0 => dobór automatyczny
    "center_body": {"tail_shape": "ogive", "motor_bore": 6},
    "meta": {"application": "ducted", "power_kw": 3.5, "rpm": 30000},
})

edf = EDF(spec).build(verbose=True)
edf.export_step("edf_80mm.step")
edf.export_stl("edf_80mm.stl")
print()
print(edf.report())
