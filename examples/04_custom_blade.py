"""Przykład 4: w pełni niestandardowa łopata — mieszanie profili, rake i skew.

Pokazuje zaawansowane możliwości parametryzacji:
* inny profil u nasady (gruby) i na końcu (cienki) — blending,
* rozkład grubości t/c jako spline,
* rake (pochylenie osiowe) i skew (sierp/sweep),
* bezpośredni rozkład kąta β zamiast stałego skoku.

Uruchom:  python examples/04_custom_blade.py
"""

from propgen import Propeller, PropellerSpec

spec = PropellerSpec.from_dict({
    "name": "custom_scimitar",
    "num_blades": 4,
    "units": "mm",
    "diameter": 1800.0,
    "hand": "right",
    "blade": {
        "airfoil": {"kind": "naca4", "code": "4415"},        # gruby u nasady
        "airfoil_tip": {"kind": "naca4", "code": "2408"},    # cienki na końcu
        "chord": {"kind": "spline", "points": [[0.0, 95], [0.35, 165],
                                               [0.75, 140], [1.0, 50]]},
        # bezpośredni rozkład kąta nastawienia β [°] wzdłuż promienia
        "pitch": {"mode": "beta", "beta_dist": {"kind": "spline",
                  "points": [[0.0, 42], [0.3, 30], [0.7, 18], [1.0, 12]]}},
        "thickness": {"kind": "spline", "points": [[0.0, 0.22], [0.5, 0.12],
                                                   [1.0, 0.08]]},
        # rake: pochylenie końcówek do przodu (osiowo)
        "rake": {"kind": "polynomial", "coeffs": [0.0, 0.0, 30.0]},   # 30·s²
        # skew: obrys szablasty (scimitar) — końcówka odgięta obwodowo
        "skew": {"kind": "polynomial", "coeffs": [0.0, 0.0, 0.0, 45.0]},  # 45·s³
        "n_sections": 28,
        "section_points": 130,
        "stack_fraction": 0.33,
    },
    "hub": {"diameter": 150, "length": 80,
            "bolt_circle_diameter": 90, "bolt_count": 6, "bolt_diameter": 8,
            "spinner": True, "spinner_height": 150},
})

prop = Propeller(spec).build(verbose=True)
prop.export_step("custom_scimitar.step")
png = prop.plot_blade("custom_scimitar_blade.png")
print(prop.report())
if png:
    print(f"Wykres łopaty: {png}")
