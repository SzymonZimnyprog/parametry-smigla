"""Przykład 1: zbuduj proste śmigło 2-łopatowe od zera i wyeksportuj STEP.

Uruchom:  python examples/01_generate_basic.py
"""

from propgen import Propeller, PropellerSpec

spec = PropellerSpec.from_dict({
    "name": "basic_10x6",
    "num_blades": 2,
    "units": "in",            # cale — śmigło 10×6
    "diameter": 10.0,
    "hand": "right",
    "blade": {
        "airfoil": {"kind": "clark_y"},
        # cięciwa zadana w calach przez punkty kontrolne (s = 0..1: nasada→koniec)
        "chord": {"kind": "spline", "points": [[0.0, 0.6], [0.4, 1.1],
                                               [0.7, 0.95], [1.0, 0.25]]},
        "pitch": {"mode": "geometric", "pitch": 6.0},   # skok 6"
        "thickness": {"kind": "linear", "root": 0.14, "tip": 0.07},
        "n_sections": 24,
        "section_points": 120,
    },
    "hub": {"diameter": 1.0, "length": 0.5, "bore_diameter": 0.25},
})

prop = Propeller(spec).build(verbose=True)
prop.export_step("basic_10x6.step")
prop.export_stl("basic_10x6.stl")
print(prop.report())
