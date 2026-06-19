"""Przykład 7: analiza osiągów wygenerowanej łopaty metodą BEM.

Liczy charakterystykę C_T, C_P, η w funkcji współczynnika postępu J, znajduje
punkt maksymalnej sprawności i zapisuje wykres.

Uruchom:  python examples/07_performance_bem.py
"""

from propgen import Propeller, presets

# weź gotową łopatę (można też zbudować własną przez PropellerSpec)
prop = Propeller(presets.build_spec("rc_aircraft_11x7"))

RPM = 10000
curve = prop.performance(rpm=RPM, j_max=1.1, n_points=12)
print(f"Charakterystyka @ {RPM} rpm:")
print(curve.table())

be = curve.best_efficiency()
print(f"\nMaksymalna sprawność: η = {be.efficiency:.3f} przy J = {be.J:.2f} "
      f"(V = {be.V:.1f} m/s, ciąg = {be.thrust:.1f} N)")
print(f"Ciąg statyczny (J=0): {curve.points[0].thrust:.1f} N "
      f"({curve.points[0].thrust/9.81:.2f} kgf)")

# pojedynczy punkt pracy — przelot z prędkością 25 m/s
pt = prop.analyze(rpm=RPM, speed_ms=25)
print(f"\nPunkt pracy V=25 m/s: ciąg={pt.thrust:.1f} N, moc={pt.power:.0f} W, η={pt.efficiency:.3f}")

# wykres
png = prop.plot_performance(rpm=RPM, path="rc_11x7_performance.png", j_max=1.1)
if png:
    print(f"\nWykres charakterystyki: {png}")
