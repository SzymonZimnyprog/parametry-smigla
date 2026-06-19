"""Dobór liczby łopat śmigła (blade-count selection engine).

To serce funkcji „pomóż dobrać liczbę śmigieł”.  Selektor łączy:

1. **Fizykę** (moduł :mod:`propgen.aero`): prędkość/Mach końcówki, obciążenie
   tarczy oraz — jako główne kryterium doboru — **współczynnik mocy na łopatę**
   ``C_P/B``.  ``C_P = P/(ρ n³ D⁵)`` zależy tylko od mocy, obrotów i średnicy,
   więc jest odporny i dobrze opisuje „ile mocy musi przyjąć jedna łopata”.
   Każde zastosowanie ma skalibrowane (empirycznie, na bazie realnych konstrukcji)
   pasmo dobrego ``C_P/B``: poniżej — łopaty niedociążone (można mniej),
   powyżej — przeciążone (trzeba dodać łopaty albo poszerzyć cięciwę).
2. **Heurystyki branżowe** — typowe zakresy liczby łopat dla zastosowań.
3. **Priorytety** — wagi: sprawność / hałas / drgania / koszt-masa / ciąg.

Dla turbin wiatrowych stosowany jest osobny model oparty na wyróżniku
szybkobieżności (Tip-Speed Ratio, TSR/λ).

Uwaga: model ma charakter inżynierskiego doboru wstępnego (poziom „pierwszego
przybliżenia”) i celowo jest przejrzysty; nie zastępuje analizy BEM/CFD.

Wynik (:class:`BladeCountResult`) zawiera rekomendację, ranking kandydatów z
ocenami cząstkowymi oraz czytelne uzasadnienie.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple

from . import aero


# --------------------------------------------------------------------------- #
# Konfiguracja zastosowań                                                     #
# --------------------------------------------------------------------------- #
@dataclass
class ApplicationProfile:
    key: str
    label: str
    fluid: str                  # air | water | seawater
    mode: str                   # thrust | turbine
    blade_min: int
    blade_max: int
    typical: Tuple[int, ...]
    figure_of_merit: float
    blade_aspect_ratio: float   # nominalna smukłość łopaty (R_eff / c_mean)
    # pasmo współczynnika mocy na łopatę C_P/B (kalibracja empiryczna)
    cp_blade_lo: float
    cp_blade_target: float
    cp_blade_hi: float
    cp_blade_max: float
    tip_mach_limit: float       # limit śrubowej liczby Macha (powietrze)
    tip_speed_limit: float      # limit prędkości końcówki [m/s] (ciecz/wentyl.)
    noise_sensitive: bool
    notes: str = ""


APPLICATIONS: Dict[str, ApplicationProfile] = {
    "aircraft": ApplicationProfile(
        "aircraft", "Samolot / lotnictwo ogólne", "air", "thrust",
        2, 6, (2, 3), 0.72, 9.0,
        0.012, 0.022, 0.040, 0.055, 0.88, 270.0, False,
        "Mało łopat = wyższa sprawność; więcej łopat gdy ograniczona średnica lub duża moc.",
    ),
    "turboprop": ApplicationProfile(
        "turboprop", "Turbośmigłowy / dużej mocy", "air", "thrust",
        3, 8, (4, 5, 6), 0.75, 10.0,
        0.018, 0.032, 0.050, 0.070, 0.90, 250.0, True,
        "Duża moc przy ograniczonej średnicy → 4–6 łopat, często o obrysie szablastym (scimitar).",
    ),
    "uav": ApplicationProfile(
        "uav", "Dron / UAV (wirnik nośny)", "air", "thrust",
        2, 4, (2, 3), 0.65, 6.5,
        0.025, 0.045, 0.075, 0.100, 0.60, 170.0, True,
        "2 łopaty = najwyższa sprawność; 3 dla cichszej pracy i większego ciągu przy małej średnicy.",
    ),
    "marine": ApplicationProfile(
        "marine", "Śmigło wodne (łódź)", "seawater", "thrust",
        3, 6, (3, 4), 0.60, 3.5,
        0.020, 0.040, 0.060, 0.085, 99.0, 50.0, True,
        "3 łopaty — uniwersalne; 4–5 przy dużym ciągu/wyporności i dla gładkości; ograniczenie: kawitacja.",
    ),
    "wind": ApplicationProfile(
        "wind", "Turbina wiatrowa (HAWT)", "air", "turbine",
        1, 24, (3,), 0.45, 12.0,
        0.0, 0.0, 0.0, 0.0, 0.30, 90.0, True,
        "Liczba łopat wynika z wyróżnika szybkobieżności λ (TSR). 3 = standard energetyczny.",
    ),
    "fan": ApplicationProfile(
        "fan", "Wentylator osiowy / HVAC", "air", "thrust",
        2, 12, (4, 5, 6, 7), 0.55, 3.0,
        0.020, 0.050, 0.090, 0.130, 0.30, 80.0, True,
        "Więcej łopat → niższy hałas i pulsacja przy niskich obrotach; duże wypełnienie.",
    ),
    "ducted": ApplicationProfile(
        "ducted", "Wentylator kanałowy / EDF", "air", "thrust",
        4, 14, (5, 7, 9, 11), 0.78, 3.5,
        0.030, 0.060, 0.100, 0.150, 0.95, 230.0, True,
        "Kanał podnosi sprawność; dużo wąskich łopat dla wysokiego spiętrzenia ciśnienia.",
    ),
    "hovercraft": ApplicationProfile(
        "hovercraft", "Poduszkowiec / airboat", "air", "thrust",
        2, 8, (3, 4, 6), 0.62, 7.0,
        0.015, 0.030, 0.050, 0.070, 0.80, 220.0, True,
        "Często ograniczona średnica przy dużej mocy → 4–6 łopat.",
    ),
    "pump": ApplicationProfile(
        "pump", "Śmigło pompowe / mieszadło", "water", "thrust",
        2, 6, (3, 4), 0.55, 3.0,
        0.020, 0.045, 0.070, 0.100, 99.0, 30.0, False,
        "Dobór wg wymaganego przepływu/momentu; wypełnienie zwykle wysokie.",
    ),
    "generic": ApplicationProfile(
        "generic", "Ogólne", "air", "thrust",
        2, 8, (2, 3, 4), 0.65, 7.0,
        0.015, 0.030, 0.055, 0.080, 0.80, 200.0, False,
        "Profil ogólny.",
    ),
}

# aliasy
_ALIASES = {
    "airplane": "aircraft", "plane": "aircraft", "ul": "aircraft",
    "samolot": "aircraft", "lotnictwo": "aircraft",
    "drone": "uav", "quad": "uav", "multirotor": "uav", "dron": "uav",
    "boat": "marine", "ship": "marine", "outboard": "marine", "lodz": "marine",
    "wodne": "marine", "smiglo_wodne": "marine",
    "wind_turbine": "wind", "windturbine": "wind", "turbine": "wind",
    "wiatrak": "wind", "turbina": "wind",
    "hvac": "fan", "cooling": "fan", "wentylator": "fan",
    "edf": "ducted", "ducted_fan": "ducted", "kanalowy": "ducted",
    "airboat": "hovercraft", "poduszkowiec": "hovercraft",
    "mixer": "pump", "mieszadlo": "pump", "pompa": "pump",
}


def resolve_application(name: str) -> ApplicationProfile:
    key = (name or "generic").strip().lower().replace(" ", "_").replace("-", "_")
    key = _ALIASES.get(key, key)
    if key not in APPLICATIONS:
        return APPLICATIONS["generic"]
    return APPLICATIONS[key]


# --------------------------------------------------------------------------- #
# Priorytety                                                                  #
# --------------------------------------------------------------------------- #
#: wagi: (sprawność, cisza, gładkość/drgania, niski koszt/masa, ciąg/moc)
PRIORITY_WEIGHTS: Dict[str, Tuple[float, float, float, float, float]] = {
    "balanced":   (1.0, 0.7, 0.7, 0.6, 0.7),
    "efficiency": (1.8, 0.4, 0.4, 0.5, 0.6),
    "quiet":      (0.7, 1.8, 1.0, 0.3, 0.5),
    "smooth":     (0.7, 0.9, 1.8, 0.3, 0.6),
    "low_cost":   (0.8, 0.4, 0.4, 1.8, 0.5),
    "thrust":     (0.8, 0.4, 0.6, 0.4, 1.8),
    "max_power":  (0.7, 0.4, 0.6, 0.4, 1.8),
}


# --------------------------------------------------------------------------- #
# Wyniki                                                                      #
# --------------------------------------------------------------------------- #
@dataclass
class BladeCandidate:
    blades: int
    solidity: float
    cp_per_blade: float            # C_P / B — główne kryterium (NaN gdy brak danych)
    efficiency_index: float        # 0..1 (względny)
    noise_index: float             # 0..1 (mniej = ciszej)
    vibration_index: float         # 0..1 (mniej = gładziej)
    cost_index: float              # 0..1 (mniej = taniej)
    feasible: bool
    score: float
    remarks: List[str] = field(default_factory=list)


@dataclass
class BladeCountResult:
    recommended: int
    application: str
    rationale: str
    candidates: List[BladeCandidate]
    aero: Optional[aero.AeroReport]
    diameter_m: float
    sized_diameter: bool
    cp_total: float = float("nan")
    warnings: List[str] = field(default_factory=list)
    priority: str = "balanced"

    # ---- prezentacja ----
    def table(self) -> str:
        """Czytelna tabela rankingu kandydatów."""
        head = (
            f"{'B':>2}  {'σ':>6}  {'C_P/B':>7}  "
            f"{'spraw.':>6}  {'hałas':>6}  {'drgania':>7}  {'koszt':>6}  "
            f"{'wynik':>6}  {'ok':>3}"
        )
        lines = [head, "-" * len(head)]
        best = self.recommended
        for c in self.candidates:
            mark = " *" if c.blades == best else ""
            cpb = f"{c.cp_per_blade:>7.4f}" if not math.isnan(c.cp_per_blade) else f"{'—':>7}"
            lines.append(
                f"{c.blades:>2}  {c.solidity:>6.3f}  {cpb}  "
                f"{c.efficiency_index:>6.2f}  {c.noise_index:>6.2f}  "
                f"{c.vibration_index:>7.2f}  {c.cost_index:>6.2f}  {c.score:>6.3f}  "
                f"{'tak' if c.feasible else 'NIE':>3}{mark}"
            )
        return "\n".join(lines)

    def summary(self) -> str:
        lines = [
            f"Zastosowanie : {self.application}",
            f"Priorytet    : {self.priority}",
            f"Średnica     : {self.diameter_m*1000:.0f} mm"
            + ("  (dobrana automatycznie)" if self.sized_diameter else ""),
        ]
        if not math.isnan(self.cp_total):
            lines.append(f"C_P (całk.)  : {self.cp_total:.4f}")
        if self.aero is not None:
            a = self.aero
            lines += [
                f"Pręd. końcówki: {a.tip_speed:.1f} m/s"
                + (f" (Ma_śrub {a.tip_mach:.2f})" if a.fluid == 'air' else ""),
                f"Ciąg statyczny~ {a.static_thrust:.0f} N (obciążenie tarczy {a.disk_loading:.0f} N/m²)",
            ]
            if a.fluid != "air" and not math.isnan(a.cavitation_number):
                lines.append(f"Liczba kawitacji σ_c ~ {a.cavitation_number:.2f}"
                             + ("  (RYZYKO kawitacji <~1.2)" if a.cavitation_number < 1.2 else ""))
        lines.append("")
        lines.append(f">>> Rekomendacja: {self.recommended} łopat(y)")
        lines.append(self.rationale)
        if self.warnings:
            lines.append("")
            lines.append("Uwagi:")
            for w in self.warnings:
                lines.append(f"  ! {w}")
        return "\n".join(lines)

    def __str__(self) -> str:  # pragma: no cover
        return self.summary() + "\n\n" + self.table()


# --------------------------------------------------------------------------- #
# Model turbiny wiatrowej (osobny)                                            #
# --------------------------------------------------------------------------- #
#: optymalna liczba łopat wg wyróżnika szybkobieżności λ (TSR) — Glauert/praktyka
_TSR_BLADES = [
    (1.0, (8, 24)),
    (2.0, (6, 12)),
    (3.0, (3, 6)),
    (4.0, (3, 4)),
    (5.0, (2, 3)),
    (8.0, (2, 3)),
    (99.0, (1, 2)),
]


def _blades_for_tsr(tsr: float) -> Tuple[int, int]:
    for lim, rng in _TSR_BLADES:
        if tsr <= lim:
            return rng
    return _TSR_BLADES[-1][1]


def _select_wind(tsr, priority, warnings):
    lo, hi = _blades_for_tsr(tsr)
    cands: List[BladeCandidate] = []
    for B in range(lo, hi + 1):
        eff = 1.0 - 0.04 * abs(B - 3) - 0.01 * max(0, B - 3)
        noise = 0.25 + 0.06 * (hi - B)
        vib = 0.5 if B <= 2 else (0.2 if B == 3 else 0.25)
        cost = 0.2 + 0.12 * (B - lo)
        score = 1.2 * eff + 0.8 * (1 - noise) + 0.9 * (1 - vib) + 0.7 * (1 - cost)
        cands.append(BladeCandidate(B, float("nan"), float("nan"), round(eff, 3),
                                    round(noise, 3), round(vib, 3), round(cost, 3),
                                    True, round(score, 3), ["turbina: dobór wg TSR"]))
    if priority == "low_cost":
        rec = lo
    elif priority in ("max_power", "thrust", "efficiency"):
        rec = 3 if lo <= 3 <= hi else lo
    else:
        rec = max(cands, key=lambda c: c.score).blades
    rec = min(max(rec, lo), hi)
    rationale = (
        f"Dla wyróżnika szybkobieżności λ≈{tsr:.1f} optymalny zakres to {lo}–{hi} łopat. "
        f"3 łopaty to standard turbin energetycznych (gładkość i dobry współczynnik mocy); "
        f"2 są tańsze, lecz głośniejsze, a więcej łopat daje wyższy moment rozruchowy przy niskiej λ."
    )
    return rec, rationale, cands


# --------------------------------------------------------------------------- #
# Główna funkcja                                                              #
# --------------------------------------------------------------------------- #
def select_blade_count(
    application: str = "generic",
    power_kw: Optional[float] = None,
    rpm: Optional[float] = None,
    diameter_m: Optional[float] = None,
    max_diameter_m: Optional[float] = None,
    forward_speed_ms: float = 0.0,
    thrust_n: Optional[float] = None,
    priority: str = "balanced",
    tsr: Optional[float] = None,
    wind_speed_ms: Optional[float] = None,
    altitude_m: float = 0.0,
    blade_min: Optional[int] = None,
    blade_max: Optional[int] = None,
    figure_of_merit: Optional[float] = None,
    depth_m: float = 0.6,
) -> BladeCountResult:
    """Dobiera liczbę łopat dla zadanych warunków pracy.

    Zob. docstring modułu. Najważniejsze parametry: ``application``,
    ``power_kw``, ``rpm``, ``diameter_m`` (lub ``max_diameter_m``),
    ``forward_speed_ms``, ``priority``. Dla turbin: ``tsr`` lub ``wind_speed_ms``.
    """
    app = resolve_application(application)
    priority = (priority or "balanced").lower()
    if priority not in PRIORITY_WEIGHTS:
        priority = "balanced"
    warnings: List[str] = []

    bmin = max(1, int(blade_min if blade_min is not None else app.blade_min))
    bmax = max(bmin, int(blade_max if blade_max is not None else app.blade_max))

    # ---------- turbina wiatrowa: osobny tor ----------
    if app.mode == "turbine":
        if tsr is None:
            if wind_speed_ms and rpm and diameter_m:
                tsr = aero.tip_speed(rpm, diameter_m) / max(wind_speed_ms, 0.1)
            else:
                tsr = 7.0
                warnings.append("Brak λ/RPM/wiatru — przyjęto domyślne λ=7 (typowa HAWT).")
        rec, rationale, cands = _select_wind(tsr, priority, warnings)
        rec = min(max(rec, bmin), bmax)
        return BladeCountResult(
            recommended=rec, application=app.label, rationale=rationale,
            candidates=cands, aero=None, diameter_m=diameter_m or 0.0,
            sized_diameter=False, warnings=warnings, priority=priority,
        )

    # ---------- zastosowania napędowe ----------
    fluid = aero.get_fluid(app.fluid, altitude_m=altitude_m)
    fm = figure_of_merit if figure_of_merit is not None else app.figure_of_merit
    power_w = (power_kw or 0.0) * 1000.0
    if power_kw is None and thrust_n is None:
        warnings.append("Brak mocy i ciągu — ocena oparta wyłącznie o heurystyki branżowe.")

    # ---- dobór średnicy (jeśli nie podano) ----
    sized = False
    if diameter_m is None:
        if rpm and rpm > 0:
            if app.fluid == "air":
                v_tip_max = app.tip_mach_limit * fluid.sound_speed
                v_tip_max = math.sqrt(max(v_tip_max ** 2 - forward_speed_ms ** 2, 1.0))
            else:
                v_tip_max = app.tip_speed_limit
            diameter_m = 2.0 * v_tip_max / aero.omega(rpm)
            if max_diameter_m:
                diameter_m = min(diameter_m, max_diameter_m)
            sized = True
            warnings.append(f"Średnica dobrana z limitu prędkości końcówki: {diameter_m*1000:.0f} mm.")
        else:
            diameter_m = max_diameter_m or 0.3
            sized = True
            warnings.append("Brak RPM i średnicy — przyjęto wartość orientacyjną.")
    if max_diameter_m and diameter_m > max_diameter_m:
        diameter_m = max_diameter_m
        warnings.append(f"Średnica ograniczona do {max_diameter_m*1000:.0f} mm.")

    # ---- aero + współczynnik mocy ----
    rep = None
    cp_total = float("nan")
    if rpm and rpm > 0:
        rep = aero.analyse(power_w, rpm, diameter_m, fluid, forward_speed_ms, fm, depth_m)
        if power_w > 0:
            cp_total = aero.power_coefficient(power_w, rpm, diameter_m, fluid)
        if app.fluid == "air" and rep.tip_mach > app.tip_mach_limit:
            warnings.append(
                f"Ma końcówki {rep.tip_mach:.2f} > limit {app.tip_mach_limit:.2f}"
                " — rozważ mniejszą średnicę lub niższe RPM."
            )
        if app.fluid != "air" and not math.isnan(rep.cavitation_number) and rep.cavitation_number < 1.2:
            warnings.append(
                f"Liczba kawitacji σ_c={rep.cavitation_number:.2f} (<1.2) — wysokie ryzyko"
                " kawitacji; potrzebne większe pole łopat (więcej/szersze łopaty)."
            )
    else:
        warnings.append("Brak RPM — pomijam ocenę C_P; dobór wg heurystyk i priorytetów.")

    # ---- ocena kandydatów ----
    w_eff, w_quiet, w_smooth, w_cost, w_thrust = PRIORITY_WEIGHTS[priority]
    R_eff_frac = 0.85
    candidates: List[BladeCandidate] = []

    for B in range(bmin, bmax + 1):
        c_mean = (R_eff_frac * (diameter_m / 2.0)) / app.blade_aspect_ratio
        sigma = B * c_mean / (math.pi * (diameter_m / 2.0))
        cpb = (cp_total / B) if not math.isnan(cp_total) else float("nan")

        feasible = True
        remarks: List[str] = []

        # --- sprawność (na bazie C_P/łopatę) ---
        eff = 0.90 - 0.016 * max(0, B - 2)   # lekka kara za interferencję łopat
        if not math.isnan(cpb):
            if cpb > app.cp_blade_hi:
                eff -= 4.0 * (cpb - app.cp_blade_hi)
                remarks.append("łopata przeciążona mocą (rośnie ryzyko przeciągnięcia)")
            elif cpb < app.cp_blade_lo:
                eff -= 2.5 * (app.cp_blade_lo - cpb)
                remarks.append("łopata niedociążona (nadmiar pola → straty tarcia)")
            if cpb > app.cp_blade_max:
                feasible = False
                remarks.append("PRZEKROCZONY limit C_P/łopatę — za mało łopat na tę moc")
        eff = max(0.0, min(1.0, eff))

        # --- hałas (mniej = ciszej) ---
        noise = 0.5
        if rep is not None and app.fluid == "air":
            noise = min(1.0, 0.22 + 0.95 * max(0.0, rep.tip_mach - 0.30))
        noise *= (2.0 / B) ** 0.5             # więcej łopat → ciszej (przy danej mocy)
        if not math.isnan(cpb) and cpb > app.cp_blade_hi:
            noise *= 1.12
        noise = max(0.0, min(1.0, noise))

        # --- drgania / gładkość (mniej = gładziej) ---
        vib = 1.0 if B == 1 else (0.6 if B == 2 else max(0.1, 0.45 - 0.05 * (B - 3)))
        if B % 2 == 0:
            vib *= 0.95

        # --- koszt/masa (mniej = taniej) ---
        cost = min(1.0, 0.12 * B)

        # --- wykorzystanie (przyjęcie mocy/ciągu) ---
        if not math.isnan(cpb):
            t = app.cp_blade_target
            thrust_cap = max(0.0, 1.0 - abs(cpb - t) / max(t, 1e-6))
        else:
            thrust_cap = 0.5

        score = (
            w_eff * eff + w_quiet * (1 - noise) + w_smooth * (1 - vib)
            + w_cost * (1 - cost) + w_thrust * thrust_cap
        ) / (w_eff + w_quiet + w_smooth + w_cost + w_thrust)
        if not feasible:
            score *= 0.30

        candidates.append(BladeCandidate(
            blades=B,
            solidity=round(sigma, 4),
            cp_per_blade=round(cpb, 4) if not math.isnan(cpb) else float("nan"),
            efficiency_index=round(eff, 3),
            noise_index=round(noise, 3),
            vibration_index=round(vib, 3),
            cost_index=round(cost, 3),
            feasible=feasible,
            score=round(score, 4),
            remarks=remarks,
        ))

    # ---- wybór rekomendacji ----
    feasible_cands = [c for c in candidates if c.feasible] or candidates
    best = max(feasible_cands, key=lambda c: c.score)
    # dociągnij do typowej liczby, jeśli różnica wyniku znikoma
    typical_feasible = [c for c in feasible_cands if c.blades in app.typical]
    if typical_feasible:
        bt = max(typical_feasible, key=lambda c: c.score)
        if bt.score >= best.score - 0.02:
            best = bt

    rationale = _build_rationale(app, best, priority)

    return BladeCountResult(
        recommended=best.blades, application=app.label, rationale=rationale,
        candidates=candidates, aero=rep, diameter_m=diameter_m, sized_diameter=sized,
        cp_total=cp_total, warnings=warnings, priority=priority,
    )


def _build_rationale(app, best, priority) -> str:
    parts: List[str] = []
    cpb = best.cp_per_blade
    if not math.isnan(cpb):
        if cpb > app.cp_blade_hi:
            parts.append(
                f"Przy {best.blades} łopatach współczynnik mocy na łopatę C_P/B={cpb:.4f} jest "
                f"wysoki (pasmo {app.cp_blade_lo:.3f}–{app.cp_blade_hi:.3f}); mniejsza liczba "
                f"przeciążyłaby łopaty."
            )
        elif cpb < app.cp_blade_lo:
            parts.append(
                f"Przy {best.blades} łopatach C_P/B={cpb:.4f} jest niskie — łopaty niedociążone; "
                f"mniej łopat byłoby sprawniejsze, o ile mieści się w limicie."
            )
        else:
            parts.append(
                f"Przy {best.blades} łopatach obciążenie mocą na łopatę C_P/B={cpb:.4f} mieści się "
                f"w korzystnym pasmie {app.cp_blade_lo:.3f}–{app.cp_blade_hi:.3f}."
            )
    parts.append({
        "efficiency": "Priorytet: sprawność — preferowana najmniejsza wystarczająca liczba łopat.",
        "quiet": "Priorytet: cicha praca — premiowane większe liczby łopat i niższe obciążenie.",
        "smooth": "Priorytet: gładkość — premiowane większe liczby łopat (mniejsze drgania).",
        "low_cost": "Priorytet: niski koszt/masa — premiowana mniejsza liczba łopat.",
        "thrust": "Priorytet: ciąg/moc — premiowane pełne wykorzystanie obciążenia łopaty.",
        "max_power": "Priorytet: maks. moc — premiowane pełne wykorzystanie obciążenia łopaty.",
        "balanced": "Priorytet: zrównoważony — kompromis sprawności, hałasu, drgań i kosztu.",
    }.get(priority, ""))
    if app.notes:
        parts.append(app.notes)
    return " ".join(p for p in parts if p)


# --------------------------------------------------------------------------- #
# Dobór liczby kierownic stojana EDF (Tyler–Sofrin)                           #
# --------------------------------------------------------------------------- #
@dataclass
class StatorCandidate:
    vanes: int
    coprime: bool
    mode_order: int        # najniższy rząd modu interakcji |B - kV| przy BPF
    cut_off: bool          # czy ton BPF jest odcięty (mode_order > B·Ma_końc)
    noise_index: float     # 0..1 (mniej = ciszej)
    cost_index: float      # 0..1 (mniej = taniej)
    score: float
    remarks: List[str] = field(default_factory=list)


@dataclass
class StatorCountResult:
    recommended: int
    rotor_blades: int
    rationale: str
    candidates: List[StatorCandidate]
    tip_mach: float
    priority: str = "balanced"

    def table(self) -> str:
        head = f"{'V':>2}  {'wzgl.pierw.':>11}  {'mod BPF':>8}  {'odcięty':>8}  {'hałas':>6}  {'koszt':>6}  {'wynik':>6}"
        lines = [head, "-" * len(head)]
        for c in self.candidates:
            mark = " *" if c.vanes == self.recommended else ""
            lines.append(
                f"{c.vanes:>2}  {('tak' if c.coprime else 'nie'):>11}  {c.mode_order:>8}  "
                f"{('tak' if c.cut_off else 'nie'):>8}  {c.noise_index:>6.2f}  "
                f"{c.cost_index:>6.2f}  {c.score:>6.3f}{mark}"
            )
        return "\n".join(lines)

    def summary(self) -> str:
        return (
            f"Wirnik: {self.rotor_blades} łopat;  Ma końcówki ≈ {self.tip_mach:.2f}\n"
            f">>> Rekomendacja kierownic (stojan): {self.recommended}\n"
            f"{self.rationale}"
        )

    def __str__(self) -> str:  # pragma: no cover
        return self.summary() + "\n\n" + self.table()


def _gcd(a: int, b: int) -> int:
    while b:
        a, b = b, a % b
    return a


def _lowest_interaction_mode(B: int, V: int, kmax: int = 6) -> int:
    """Najniższy |m| = |B − kV| dla k = 0..kmax (rząd modu interakcji przy BPF)."""
    return min(abs(B - k * V) for k in range(0, kmax + 1))


def select_stator_count(
    rotor_blades: int,
    tip_mach: Optional[float] = None,
    priority: str = "balanced",
    vane_min: Optional[int] = None,
    vane_max: Optional[int] = None,
) -> StatorCountResult:
    """Dobiera liczbę kierownic (stojana) EDF.

    Kryterium akustyczne wg teorii **Tylera–Sofrina**: interakcja wirnik–stojan
    przy częstotliwości łopatkowej (BPF) generuje mody obwodowe ``m = B − kV``.
    Ton jest „odcięty” (nie propaguje w kanale), gdy najniższy ``|m| > B·Ma_końc``.
    Premiowane są liczby kierownic **względnie pierwsze** z liczbą łopat
    (``gcd=1``) i dające wysoki, odcięty rząd modu; karane — równość ``V=B``
    (mod ``m=0``, głośny) oraz nadmiar kierownic (koszt/masa).

    Parameters
    ----------
    rotor_blades:
        Liczba łopat wirnika ``B``.
    tip_mach:
        Liczba Macha końcówki wirnika (do kryterium odcięcia). Domyślnie 0.7.
    priority:
        ``balanced`` | ``quiet`` | ``low_cost`` | ``smooth``.
    """
    B = max(1, int(rotor_blades))
    Ma = tip_mach if tip_mach is not None else 0.7
    priority = (priority or "balanced").lower()
    vmin = vane_min if vane_min is not None else max(3, B - 1)
    vmax = vane_max if vane_max is not None else (2 * B + 4)
    vmin = max(3, int(vmin))
    vmax = max(vmin, int(vmax))

    # wagi (hałas/odcięcie, koszt)
    w_noise, w_cost = {
        "balanced": (1.0, 0.6),
        "quiet": (1.8, 0.3),
        "smooth": (1.4, 0.4),
        "low_cost": (0.6, 1.6),
    }.get(priority, (1.0, 0.6))

    candidates: List[StatorCandidate] = []
    for V in range(vmin, vmax + 1):
        g = _gcd(B, V)
        coprime = (g == 1)
        m = _lowest_interaction_mode(B, V)
        cut_off = m > B * Ma
        remarks: List[str] = []

        # hałas: mniejszy gdy mod odcięty; korzyść z rzędu modu nasyca się przy ~B
        noise = 0.5
        noise -= 0.22 if cut_off else 0.0
        noise -= 0.10 * min(m / max(B, 1), 1.0)
        if not coprime:
            noise += 0.18
            remarks.append(f"wspólny dzielnik z B ({g}) — mody się wzmacniają")
        if V == B:
            noise += 0.5
            remarks.append("V = B → mod m=0 (fala płaska), bardzo głośne")
        noise = max(0.0, min(1.0, noise))

        # koszt/masa rośnie z liczbą kierownic (bez nasycenia — zniechęca do nadmiaru)
        cost = min(1.2, 0.05 * V)

        score = (w_noise * (1 - noise) + w_cost * (1 - cost)) / (w_noise + w_cost)
        if cut_off:
            remarks.append("ton BPF odcięty (nie propaguje)")
        candidates.append(StatorCandidate(
            vanes=V, coprime=coprime, mode_order=m, cut_off=cut_off,
            noise_index=round(noise, 3), cost_index=round(cost, 3),
            score=round(score, 4), remarks=remarks,
        ))

    best = max(candidates, key=lambda c: c.score)
    rationale = (
        f"Przy {B} łopatach zalecane {best.recommended if False else best.vanes} kierownic "
        f"(gcd={_gcd(B, best.vanes)}, najniższy mod interakcji |m|={best.mode_order}, "
        f"{'odcięty' if best.cut_off else 'propagujący'}). "
        "Wybór względnie pierwszy z liczbą łopat rozprasza energię tonalną; "
        "unikamy V=B (fala płaska)."
    )
    return StatorCountResult(
        recommended=best.vanes, rotor_blades=B, rationale=rationale,
        candidates=candidates, tip_mach=Ma, priority=priority,
    )
