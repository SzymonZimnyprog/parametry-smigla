"""Przykład 2: użyj gotowego rozwiązania (presetu) + automatyczny dobór łopat.

Uruchom:  python examples/02_from_preset.py
"""

from propgen import presets
from propgen.propeller import Propeller

# 1) Co jest dostępne?
print(presets.describe_presets())
print()

# 2) Dobór liczby łopat dla śmigła wodnego (z punktu pracy presetu)
rec = presets.recommend_blades("marine_outboard", priority="balanced")
print(rec.summary())
print()

# 3) Zbuduj preset z automatycznie dobraną liczbą łopat
spec = presets.build_spec("marine_outboard", auto_blades=True, priority="balanced")
prop = Propeller(spec).build(verbose=True)
prop.export_step("marine_auto.step")
print(prop.report())
