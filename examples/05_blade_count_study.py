"""Przykład 5: studium liczby łopat — wygeneruj warianty 2..5 łopat tego samego śmigła.

Dla każdego wariantu wypisuje masę i objętość — pomaga porównać „gotowe
rozwiązania" o różnej liczbie łopat.

Uruchom:  python examples/05_blade_count_study.py
"""

from propgen import presets
from propgen.propeller import Propeller

PRESET = "ul_aircraft"

print(f"Studium liczby łopat dla presetu: {PRESET}\n")
print(f"{'łopaty':>7} {'objętość[cm³]':>14} {'masa Al[g]':>11} {'masa carbon[g]':>15}")
print("-" * 50)

for blades in (2, 3, 4, 5):
    spec = presets.build_spec(PRESET, blades=blades,
                              blade={"n_sections": 16, "section_points": 90})
    prop = Propeller(spec).build()
    vol = prop.stats.get("volume_cm3", 0)
    print(f"{blades:>7} {vol:>14.0f} {prop.mass_estimate('aluminium'):>11.0f} "
          f"{prop.mass_estimate('carbon'):>15.0f}")
    prop.export_step(f"{PRESET}_{blades}B.step")

print("\nWskazówka: użyj `propgen recommend -p ul_aircraft`, aby poznać rekomendację.")
