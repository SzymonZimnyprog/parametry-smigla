"""Uproszczone obliczenia aero/hydrodynamiczne śmigła.

Moduł dostarcza wielkości używane przez selektor liczby łopat oraz raport:

* teoria strumieniowa dysku (actuator disk) — ciąg statyczny, moc indukowana,
  prędkość indukowana, sprawność idealna,
* współczynniki: postępu ``J``, mocy ``C_P``, ciągu ``C_T``,
* prędkość i liczba Macha końcówki (również śrubowa, z prędkością lotu),
* współczynnik aktywności (Activity Factor),
* liczba kawitacji (dla śmigieł pracujących w wodzie).

Zakres modelu jest celowo prosty i inżynierski (poziom „pierwszego
przybliżenia”) — służy doborowi i ocenie, nie zastępuje analizy CFD/BEM.
"""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Dict, Optional


# --------------------------------------------------------------------------- #
@dataclass
class Fluid:
    """Właściwości płynu roboczego."""

    name: str
    density: float            # kg/m^3
    sound_speed: float        # m/s (dla powietrza; w wodzie nieistotne dla Ma)
    kinematic_viscosity: float  # m^2/s
    vapor_pressure: float = 0.0   # Pa (dla kawitacji w cieczach)
    ambient_pressure: float = 101325.0  # Pa

    @property
    def is_liquid(self) -> bool:
        return self.density > 100.0


def air_isa(altitude_m: float = 0.0, temperature_c: Optional[float] = None) -> Fluid:
    """Powietrze wg ISA na zadanej wysokości (troposfera, do ~11 km)."""
    T0 = 288.15
    p0 = 101325.0
    L = 0.0065
    R = 287.058
    g = 9.80665
    T = T0 - L * altitude_m
    if temperature_c is not None:
        T = temperature_c + 273.15
    p = p0 * (T / T0) ** (g / (R * L))
    rho = p / (R * T)
    a = math.sqrt(1.4 * R * T)
    # Sutherland (przybliżenie lepkości dynamicznej)
    mu = 1.716e-5 * (T / 273.15) ** 1.5 * (273.15 + 110.4) / (T + 110.4)
    nu = mu / rho
    return Fluid("air", rho, a, nu, vapor_pressure=0.0, ambient_pressure=p)


def water(seawater: bool = True, temperature_c: float = 15.0) -> Fluid:
    """Woda (słona lub słodka). Liczona pod kątem kawitacji."""
    rho = 1025.0 if seawater else 999.0
    nu = 1.19e-6 if temperature_c <= 15 else 1.0e-6
    pv = 1700.0  # Pa, ~15°C
    return Fluid("seawater" if seawater else "freshwater", rho, 1500.0, nu,
                 vapor_pressure=pv, ambient_pressure=101325.0)


FLUIDS = {
    "air": air_isa,
    "water": lambda: water(seawater=False),
    "seawater": lambda: water(seawater=True),
}


def get_fluid(name: str, **kw) -> Fluid:
    name = (name or "air").lower()
    if name in ("air", "atmosphere"):
        return air_isa(**{k: v for k, v in kw.items() if k in ("altitude_m", "temperature_c")})
    if name in ("water", "freshwater"):
        return water(seawater=False)
    if name in ("seawater", "sea", "marine"):
        return water(seawater=True)
    raise ValueError(f"Nieznany płyn: {name!r}")


# --------------------------------------------------------------------------- #
def rps(rpm: float) -> float:
    """Obroty na sekundę z obrotów na minutę."""
    return rpm / 60.0


def omega(rpm: float) -> float:
    """Prędkość kątowa [rad/s] z RPM."""
    return rpm * 2.0 * math.pi / 60.0


def tip_speed(rpm: float, diameter_m: float) -> float:
    """Prędkość obwodowa końcówki [m/s]."""
    return omega(rpm) * diameter_m / 2.0


def helical_tip_speed(rpm: float, diameter_m: float, forward_speed: float = 0.0) -> float:
    """Wypadkowa (śrubowa) prędkość końcówki z prędkością lotu/postępu."""
    vt = tip_speed(rpm, diameter_m)
    return math.hypot(vt, forward_speed)


def tip_mach(rpm: float, diameter_m: float, fluid: Fluid, forward_speed: float = 0.0) -> float:
    """Śrubowa liczba Macha końcówki (istotna dla powietrza)."""
    return helical_tip_speed(rpm, diameter_m, forward_speed) / fluid.sound_speed


def disk_area(diameter_m: float) -> float:
    return math.pi * (diameter_m ** 2) / 4.0


def advance_ratio(forward_speed: float, rpm: float, diameter_m: float) -> float:
    """Współczynnik postępu ``J = V / (n·D)`` (n w obr/s)."""
    n = rps(rpm)
    if n <= 0 or diameter_m <= 0:
        return 0.0
    return forward_speed / (n * diameter_m)


def power_coefficient(power_w: float, rpm: float, diameter_m: float, fluid: Fluid) -> float:
    """Współczynnik mocy ``C_P = P / (ρ n³ D⁵)`` (n w obr/s)."""
    n = rps(rpm)
    if n <= 0 or diameter_m <= 0:
        return 0.0
    return power_w / (fluid.density * n ** 3 * diameter_m ** 5)


def thrust_coefficient(thrust_n: float, rpm: float, diameter_m: float, fluid: Fluid) -> float:
    """Współczynnik ciągu ``C_T = T / (ρ n² D⁴)``."""
    n = rps(rpm)
    if n <= 0 or diameter_m <= 0:
        return 0.0
    return thrust_n / (fluid.density * n ** 2 * diameter_m ** 4)


def static_thrust_from_power(power_w: float, diameter_m: float, fluid: Fluid,
                             figure_of_merit: float = 0.7) -> float:
    """Ciąg statyczny z teorii strumieniowej (zawis/postój).

    ``T = (FM · P · sqrt(2 ρ A))^{2/3}``.
    """
    A = disk_area(diameter_m)
    if A <= 0 or power_w <= 0:
        return 0.0
    return (figure_of_merit * power_w * math.sqrt(2 * fluid.density * A)) ** (2.0 / 3.0)


def ideal_power_for_thrust(thrust_n: float, diameter_m: float, fluid: Fluid) -> float:
    """Idealna moc indukowana dla zadanego ciągu w zawisie/postoju."""
    A = disk_area(diameter_m)
    if A <= 0:
        return 0.0
    return thrust_n ** 1.5 / math.sqrt(2 * fluid.density * A)


def induced_velocity(thrust_n: float, diameter_m: float, fluid: Fluid) -> float:
    A = disk_area(diameter_m)
    if A <= 0:
        return 0.0
    return math.sqrt(thrust_n / (2 * fluid.density * A))


def disk_loading(thrust_n: float, diameter_m: float) -> float:
    """Obciążenie tarczy [N/m²]."""
    A = disk_area(diameter_m)
    return thrust_n / A if A > 0 else 0.0


def reynolds_075R(rpm: float, diameter_m: float, chord_075_m: float, fluid: Fluid,
                  forward_speed: float = 0.0) -> float:
    """Liczba Reynoldsa w przekroju 0.75R."""
    r = 0.375 * diameter_m
    v_local = math.hypot(omega(rpm) * r, forward_speed)
    if fluid.kinematic_viscosity <= 0:
        return 0.0
    return v_local * chord_075_m / fluid.kinematic_viscosity


def cavitation_number(rpm: float, diameter_m: float, fluid: Fluid,
                      depth_m: float = 0.5, forward_speed: float = 0.0) -> float:
    """Liczba kawitacji σ w okolicy końcówki (dla śmigieł wodnych).

    ``σ = (p_atm + ρ g h − p_v) / (½ ρ V²)`` przy ``V`` ≈ prędkość końcówki.
    """
    g = 9.80665
    V = helical_tip_speed(rpm, diameter_m, forward_speed)
    if V <= 0:
        return float("inf")
    p_static = fluid.ambient_pressure + fluid.density * g * depth_m - fluid.vapor_pressure
    return p_static / (0.5 * fluid.density * V ** 2)


def activity_factor_per_blade(chord_dist, radius_m: float, hub_frac: float = 0.15,
                              n: int = 60) -> float:
    """Współczynnik aktywności jednej łopaty (Activity Factor).

    ``AF = (10^5 / 16) ∫ (c/D) (r/R)³ d(r/R)`` w granicach od piasty do końca.
    ``chord_dist`` — funkcja ``s∈[0,1] → cięciwa`` w tych samych jednostkach co R.
    """
    D = 2 * radius_m
    xs = [hub_frac + (1 - hub_frac) * i / (n - 1) for i in range(n)]
    integ = 0.0
    for i in range(n - 1):
        x0, x1 = xs[i], xs[i + 1]
        s0 = (x0 - hub_frac) / (1 - hub_frac)
        s1 = (x1 - hub_frac) / (1 - hub_frac)
        c0 = float(chord_dist(s0)) / D
        c1 = float(chord_dist(s1)) / D
        f0 = c0 * x0 ** 3
        f1 = c1 * x1 ** 3
        integ += 0.5 * (f0 + f1) * (x1 - x0)
    return (1.0e5 / 16.0) * integ


@dataclass
class AeroReport:
    """Zbiorczy wynik obliczeń aero dla punktu pracy."""

    fluid: str
    rpm: float
    diameter_m: float
    power_w: float
    forward_speed: float
    tip_speed: float
    helical_tip_speed: float
    tip_mach: float
    disk_area: float
    disk_loading: float
    advance_ratio: float
    cp: float
    static_thrust: float
    induced_velocity: float
    ideal_efficiency: float
    cavitation_number: float

    def as_dict(self) -> Dict[str, float]:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


def analyse(power_w: float, rpm: float, diameter_m: float, fluid: Fluid,
            forward_speed: float = 0.0, figure_of_merit: float = 0.7,
            depth_m: float = 0.5) -> AeroReport:
    """Pełna analiza punktu pracy → :class:`AeroReport`."""
    T = static_thrust_from_power(power_w, diameter_m, fluid, figure_of_merit)
    vi = induced_velocity(T, diameter_m, fluid)
    # idealna sprawność postępowa (Froude) przy prędkości lotu
    eta_ideal = 0.0
    if forward_speed > 0 and (forward_speed + vi) > 0:
        eta_ideal = forward_speed / (forward_speed + vi)
    cav = cavitation_number(rpm, diameter_m, fluid, depth_m, forward_speed) if fluid.is_liquid else float("nan")
    return AeroReport(
        fluid=fluid.name,
        rpm=rpm,
        diameter_m=diameter_m,
        power_w=power_w,
        forward_speed=forward_speed,
        tip_speed=tip_speed(rpm, diameter_m),
        helical_tip_speed=helical_tip_speed(rpm, diameter_m, forward_speed),
        tip_mach=tip_mach(rpm, diameter_m, fluid, forward_speed),
        disk_area=disk_area(diameter_m),
        disk_loading=disk_loading(T, diameter_m),
        advance_ratio=advance_ratio(forward_speed, rpm, diameter_m),
        cp=power_coefficient(power_w, rpm, diameter_m, fluid),
        static_thrust=T,
        induced_velocity=vi,
        ideal_efficiency=eta_ideal,
        cavitation_number=cav,
    )


# --------------------------------------------------------------------------- #
# Wentylator kanałowy (EDF)                                                    #
# --------------------------------------------------------------------------- #
def edf_exit_velocity(power_w: float, exit_area_m2: float, fluid: Fluid,
                      duct_efficiency: float = 0.65) -> float:
    """Prędkość strumienia na wylocie dyszy [m/s] (teoria strumieniowa, postój).

    Z ``P = ½ ρ A_e V_e³`` (z uwzgl. sprawności kanału): ``V_e = (2ηP/(ρA_e))^{1/3}``.
    """
    if exit_area_m2 <= 0 or power_w <= 0:
        return 0.0
    return (2.0 * duct_efficiency * power_w / (fluid.density * exit_area_m2)) ** (1.0 / 3.0)


def edf_static_thrust(power_w: float, exit_area_m2: float, fluid: Fluid,
                      duct_efficiency: float = 0.65) -> float:
    """Ciąg statyczny wentylatora kanałowego [N]: ``T = ṁ V_e = ρ A_e V_e²``."""
    ve = edf_exit_velocity(power_w, exit_area_m2, fluid, duct_efficiency)
    return fluid.density * exit_area_m2 * ve ** 2


def duct_thrust_augmentation(exit_area_m2: float, fan_disk_area_m2: float) -> float:
    """Przybliżony zysk ciągu kanału względem śmigła otwartego (postój).

    Dla idealnego śmigła otwartego strumień kurczy się do ½ pola tarczy; kanał
    (bez kurczenia, z dyszą) daje większy ciąg przy tej samej mocy. Zwraca
    stosunek ``T_kanał / T_otwarte`` ≈ ``(2·A_e/A_disk)^{1/3}``.
    """
    if fan_disk_area_m2 <= 0 or exit_area_m2 <= 0:
        return 1.0
    return (2.0 * exit_area_m2 / fan_disk_area_m2) ** (1.0 / 3.0)


@dataclass
class EDFReport:
    """Wynik obliczeń osiągów wentylatora kanałowego (postój)."""

    power_w: float
    exit_area_m2: float
    fan_disk_area_m2: float
    exit_velocity: float
    static_thrust: float
    augmentation: float
    rpm: float = 0.0
    tip_mach: float = float("nan")

    def as_dict(self) -> Dict[str, float]:
        return {k: getattr(self, k) for k in self.__dataclass_fields__}


def analyse_edf(power_w: float, exit_area_m2: float, fan_disk_area_m2: float,
                fluid: Optional[Fluid] = None, duct_efficiency: float = 0.65,
                rpm: float = 0.0, fan_diameter_m: float = 0.0) -> EDFReport:
    """Pełna ocena osiągów EDF na postoju → :class:`EDFReport`."""
    fluid = fluid or air_isa()
    ve = edf_exit_velocity(power_w, exit_area_m2, fluid, duct_efficiency)
    T = fluid.density * exit_area_m2 * ve ** 2
    aug = duct_thrust_augmentation(exit_area_m2, fan_disk_area_m2)
    ma = tip_mach(rpm, fan_diameter_m, fluid) if (rpm and fan_diameter_m) else float("nan")
    return EDFReport(power_w, exit_area_m2, fan_disk_area_m2, ve, T, aug, rpm, ma)
