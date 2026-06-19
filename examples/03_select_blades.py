"""Przykład 3: dobór liczby łopat dla różnych zastosowań i priorytetów.

Uruchom:  python examples/03_select_blades.py
"""

from propgen.selector import select_blade_count

print(">> Samolot ultralekki: 75 kW, 2700 rpm, Ø1.7 m, 50 m/s")
print(select_blade_count("aircraft", power_kw=75, rpm=2700, diameter_m=1.7,
                         forward_speed_ms=50, priority="efficiency"))
print("\n" + "=" * 70 + "\n")

print(">> Śmigło wodne: 60 kW, 3500 rpm, Ø0.32 m (ryzyko kawitacji)")
print(select_blade_count("marine", power_kw=60, rpm=3500, diameter_m=0.32,
                         forward_speed_ms=10, priority="balanced"))
print("\n" + "=" * 70 + "\n")

print(">> Turbina wiatrowa przy różnych λ (TSR):")
for tsr in (1.5, 4.0, 7.0):
    r = select_blade_count("wind", tsr=tsr)
    print(f"   λ={tsr}: {r.recommended} łopat")
print("\n" + "=" * 70 + "\n")

print(">> Ten sam dron, różne priorytety:")
for prio in ("efficiency", "balanced", "quiet"):
    r = select_blade_count("uav", power_kw=1.0, rpm=6000, diameter_m=0.40,
                           priority=prio)
    print(f"   {prio:11s}: {r.recommended} łopat")
