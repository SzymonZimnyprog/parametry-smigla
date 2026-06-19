"""Analiza osiągów śmigła metodą elementu łopaty (Blade Element Momentum, BEM).

Moduł liczy ciąg, moment, moc i sprawność **wygenerowanej** geometrii łopaty w
funkcji prędkości lotu / współczynnika postępu ``J`` — domyka pętlę „projekt →
ocena".  Wykorzystuje te same rozkłady cięciwy i kąta nastawienia ``β`` co
generator geometrii (spójność modelu CAD i analizy).

Model jest inżynierski (poziom „pierwszego przybliżenia"):

* charakterystyki profilu (polar) z prostego modelu analitycznego zależnego od
  krzywizny (kąt zerowego nośnego), grubości i liczby Reynoldsa,
* klasyczna iteracja BEM ze stratami końcówki/nasady (Prandtl),
* osobny tryb zawisu/postoju (``V = 0``).

Nie zastępuje analizy CFD ani danych tunelowych.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

import numpy as np

from . import aero
from .airfoils import make_airfoil, _camber_line, _max_thickness
from .parameters import PropellerSpec


# --------------------------------------------------------------------------- #
# Charakterystyki profilu (polar)                                             #
# --------------------------------------------------------------------------- #
@dataclass
class Polar:
    """Prosty model charakterystyk profilu ``Cl(α)``, ``Cd(α)`` (α w radianach)."""

    cl_alpha: float = 5.9        # nachylenie krzywej nośnej [1/rad]
    alpha0: float = 0.0          # kąt zerowego nośnego [rad]
    cl_max: float = 1.35
    cl_min: float = -0.9
    cd0: float = 0.012           # opór profilowy przy Cl ~ cl_opt
    cd2: float = 0.018           # parabola oporu indukowanego profilu
    cl_opt: float = 0.4          # Cl minimalnego oporu
    stall_width: float = 0.10    # szerokość przejścia przeciągnięcia [rad]

    def cl(self, alpha: float) -> float:
        lin = self.cl_alpha * (alpha - self.alpha0)
        # miękkie nasycenie do cl_max / cl_min (model przeciągnięcia)
        if lin > self.cl_max:
            excess = lin - self.cl_max
            return self.cl_max - 0.6 * self.cl_max * (1 - math.exp(-excess / max(self.cl_alpha * self.stall_width, 1e-6)))
        if lin < self.cl_min:
            excess = self.cl_min - lin
            return self.cl_min + 0.6 * abs(self.cl_min) * (1 - math.exp(-excess / max(self.cl_alpha * self.stall_width, 1e-6)))
        return lin

    def cd(self, alpha: float) -> float:
        cl = self.cl(alpha)
        cd = self.cd0 + self.cd2 * (cl - self.cl_opt) ** 2
        # narastanie oporu po przeciągnięciu
        lin = self.cl_alpha * (alpha - self.alpha0)
        if lin > self.cl_max or lin < self.cl_min:
            da = abs(alpha - self.alpha0) - (self.cl_max / self.cl_alpha)
            cd += 0.9 * max(0.0, math.sin(min(abs(alpha), math.pi / 2))) * min(1.0, max(0.0, da))
        return cd


def polar_for_airfoil(airfoil, thickness_ratio: float = 0.12,
                      reynolds: float = 5e5) -> Polar:
    """Buduje przybliżony :class:`Polar` z geometrii profilu i liczby Reynoldsa."""
    af = make_airfoil(airfoil)
    coords = af.section(120, thickness_ratio=thickness_ratio)
    # krzywizna -> kąt zerowego nośnego (cienka teoria, przybliżenie empiryczne)
    cam = _camber_line(coords)
    max_camber = float(np.max(np.abs(cam[:, 1]))) if len(cam) else 0.0
    alpha0 = -2.0 * max_camber           # rad; np. 2% camber -> ~-2.3°
    tc = thickness_ratio or _max_thickness(coords)
    # opór profilowy: rośnie z grubością; korekta Reynoldsa
    cd0 = (0.006 + 0.012 * (tc / 0.12)) * (5e5 / max(reynolds, 5e4)) ** 0.18
    cd0 = min(max(cd0, 0.005), 0.05)
    cl_max = 1.5 - 1.0 * max(0.0, tc - 0.12)     # cieńsze profile -> niższe Re -> niższe cl_max
    cl_max = min(max(cl_max, 0.9), 1.6)
    cl_alpha = 2 * math.pi * (0.92 - 0.6 * max(0.0, tc - 0.15))
    return Polar(cl_alpha=cl_alpha, alpha0=alpha0, cl_max=cl_max, cl_min=-0.8,
                 cd0=cd0, cd2=0.016, cl_opt=0.35 - alpha0 * cl_alpha * 0.0)


# --------------------------------------------------------------------------- #
# Wyniki                                                                      #
# --------------------------------------------------------------------------- #
@dataclass
class BEMPoint:
    """Wynik BEM w jednym punkcie pracy."""

    rpm: float
    V: float
    J: float
    thrust: float        # N
    torque: float        # N·m
    power: float         # W
    ct: float
    cp: float
    efficiency: float
    converged: bool = True


@dataclass
class BEMCurve:
    """Charakterystyka: lista punktów + wygodne tablice."""

    points: List[BEMPoint] = field(default_factory=list)

    @property
    def J(self):
        return [p.J for p in self.points]

    @property
    def ct(self):
        return [p.ct for p in self.points]

    @property
    def cp(self):
        return [p.cp for p in self.points]

    @property
    def efficiency(self):
        return [p.efficiency for p in self.points]

    def best_efficiency(self) -> Optional[BEMPoint]:
        valid = [p for p in self.points if p.J > 0]
        return max(valid, key=lambda p: p.efficiency) if valid else None

    def table(self) -> str:
        head = f"{'J':>6}  {'V[m/s]':>7}  {'T[N]':>9}  {'Q[N·m]':>9}  {'P[W]':>10}  {'C_T':>7}  {'C_P':>7}  {'η':>6}"
        lines = [head, "-" * len(head)]
        for p in self.points:
            lines.append(f"{p.J:>6.3f}  {p.V:>7.1f}  {p.thrust:>9.1f}  {p.torque:>9.2f}  "
                         f"{p.power:>10.1f}  {p.ct:>7.4f}  {p.cp:>7.4f}  {p.efficiency:>6.3f}")
        return "\n".join(lines)


# --------------------------------------------------------------------------- #
# Model BEM                                                                   #
# --------------------------------------------------------------------------- #
class BladeElementModel:
    """Model BEM zbudowany z :class:`PropellerSpec` (spójny z generatorem CAD)."""

    def __init__(self, spec: PropellerSpec, n_stations: int = 24):
        self.spec = spec
        self.B = spec.num_blades
        self.R = spec.radius_mm / 1000.0           # m
        self.r_hub = spec.root_radius_mm() / 1000.0
        self._build_stations(n_stations)

    def _build_stations(self, n: int) -> None:
        from .propeller import Propeller

        spec = self.spec
        # użyj tej samej definicji przekrojów co generator geometrii
        tmp = Propeller(spec)
        tmp.spec.blade.n_sections = max(n, 12)
        stations = [s for s in tmp._compute_stations() if not s.embed]
        self.r = np.array([s.radius / 1000.0 for s in stations])       # m
        self.chord = np.array([s.chord / 1000.0 for s in stations])    # m
        self.beta = np.array([math.radians(s.beta_deg) for s in stations])
        self.tc = np.array([s.thickness_ratio for s in stations])
        self.airfoil = spec.blade.airfoil

    def _polars(self, reynolds: np.ndarray) -> List[Polar]:
        return [polar_for_airfoil(self.airfoil, float(tc), float(re))
                for tc, re in zip(self.tc, reynolds)]

    @staticmethod
    def _prandtl_loss(B, r, R, r_hub, phi) -> float:
        phi = max(abs(phi), 1e-3)
        s = max(math.sin(phi), 1e-3)
        f_tip = (B / 2.0) * (R - r) / (r * s)
        F_tip = (2.0 / math.pi) * math.acos(min(1.0, math.exp(-f_tip)))
        f_hub = (B / 2.0) * (r - r_hub) / (max(r_hub, 1e-4) * s)
        F_hub = (2.0 / math.pi) * math.acos(min(1.0, math.exp(-max(f_hub, 0.0))))
        return max(1e-3, F_tip * F_hub)

    # ------------------------------------------------------------------ #
    def analyze(self, rpm: float, V: float, fluid: Optional[aero.Fluid] = None,
                max_iter: int = 100, relax: float = 0.3) -> BEMPoint:
        """Analiza w locie (``V > 0``). Dla ``V = 0`` użyj :meth:`hover`."""
        fluid = fluid or aero.air_isa()
        if V <= 1e-6:
            return self.hover(rpm, fluid)
        Omega = aero.omega(rpm)
        rho = fluid.density
        nu = fluid.kinematic_viscosity
        D = 2 * self.R
        n = rpm / 60.0

        dT = np.zeros(len(self.r))
        dQ = np.zeros(len(self.r))
        # liczba Reynoldsa wstępna
        W0 = np.hypot(V, Omega * self.r)
        Re = np.maximum(W0 * self.chord / nu, 5e4)
        polars = self._polars(Re)

        for i, r in enumerate(self.r):
            c = self.chord[i]
            beta = self.beta[i]
            sigma = self.B * c / (2 * math.pi * r)
            pol = polars[i]
            a, ap = 0.1, 0.01
            conv = False
            for _ in range(max_iter):
                Wa = V * (1 + a)
                Wt = Omega * r * (1 - ap)
                phi = math.atan2(Wa, Wt)
                alpha = beta - phi
                Cl = pol.cl(alpha)
                Cd = pol.cd(alpha)
                Cn = Cl * math.cos(phi) - Cd * math.sin(phi)
                Ct = Cl * math.sin(phi) + Cd * math.cos(phi)
                F = self._prandtl_loss(self.B, r, self.R, self.r_hub, phi)
                s2 = max(math.sin(phi) ** 2, 1e-6)
                sc = max(math.sin(phi) * math.cos(phi), 1e-6)
                denom_a = (4 * F * s2) / max(sigma * Cn, 1e-6) - 1
                denom_ap = (4 * F * sc) / max(sigma * Ct, 1e-6) + 1
                a_new = 1.0 / denom_a if denom_a > 1e-6 else 0.4
                ap_new = 1.0 / denom_ap
                a_new = min(max(a_new, -0.4), 1.5)
                ap_new = min(max(ap_new, -0.4), 0.9)
                if abs(a_new - a) < 1e-5 and abs(ap_new - ap) < 1e-5:
                    a, ap = a_new, ap_new
                    conv = True
                    break
                a = (1 - relax) * a + relax * a_new
                ap = (1 - relax) * ap + relax * ap_new
            Wa = V * (1 + a)
            Wt = Omega * r * (1 - ap)
            W2 = Wa ** 2 + Wt ** 2
            phi = math.atan2(Wa, Wt)
            Cl = pol.cl(beta - phi)
            Cd = pol.cd(beta - phi)
            Cn = Cl * math.cos(phi) - Cd * math.sin(phi)
            Ct = Cl * math.sin(phi) + Cd * math.cos(phi)
            dT[i] = self.B * 0.5 * rho * W2 * c * Cn
            dQ[i] = self.B * 0.5 * rho * W2 * c * Ct * r

        T = float(np.trapezoid(dT, self.r)) if hasattr(np, "trapezoid") else float(np.trapz(dT, self.r))
        Q = float(np.trapezoid(dQ, self.r)) if hasattr(np, "trapezoid") else float(np.trapz(dQ, self.r))
        P = Q * Omega
        J = V / (n * D) if n > 0 else 0.0
        ct = T / (rho * n ** 2 * D ** 4) if n > 0 else 0.0
        cp = P / (rho * n ** 3 * D ** 5) if n > 0 else 0.0
        eta = (J * ct / cp) if cp > 1e-9 else 0.0
        return BEMPoint(rpm, V, J, T, Q, P, ct, cp, max(0.0, eta))

    # ------------------------------------------------------------------ #
    def hover(self, rpm: float, fluid: Optional[aero.Fluid] = None,
              max_iter: int = 100) -> BEMPoint:
        """Analiza w zawisie/postoju (``V = 0``) — BEM z prędkością indukowaną."""
        fluid = fluid or aero.air_isa()
        Omega = aero.omega(rpm)
        rho = fluid.density
        nu = fluid.kinematic_viscosity
        D = 2 * self.R
        n = rpm / 60.0
        dT = np.zeros(len(self.r))
        dQ = np.zeros(len(self.r))
        W0 = Omega * self.r
        Re = np.maximum(W0 * self.chord / nu, 5e4)
        polars = self._polars(Re)

        for i, r in enumerate(self.r):
            c = self.chord[i]
            beta = self.beta[i]
            pol = polars[i]
            vi = 0.05 * Omega * r + 1.0
            for _ in range(max_iter):
                phi = math.atan2(vi, Omega * r)
                alpha = beta - phi
                Cl = pol.cl(alpha)
                Cd = pol.cd(alpha)
                Cn = Cl * math.cos(phi) - Cd * math.sin(phi)
                W2 = vi ** 2 + (Omega * r) ** 2
                F = self._prandtl_loss(self.B, r, self.R, self.r_hub, phi)
                dT_be = self.B * 0.5 * rho * W2 * c * Cn
                # moment pędu (zawis): dT = 4π r ρ vi² F dr
                vi_new = math.sqrt(max(dT_be, 0.0) / max(4 * math.pi * r * rho * F, 1e-9))
                if abs(vi_new - vi) < 1e-4:
                    vi = vi_new
                    break
                vi = 0.5 * vi + 0.5 * vi_new
            phi = math.atan2(vi, Omega * r)
            alpha = beta - phi
            Cl = pol.cl(alpha)
            Cd = pol.cd(alpha)
            Cn = Cl * math.cos(phi) - Cd * math.sin(phi)
            Ct = Cl * math.sin(phi) + Cd * math.cos(phi)
            W2 = vi ** 2 + (Omega * r) ** 2
            dT[i] = self.B * 0.5 * rho * W2 * c * Cn
            dQ[i] = self.B * 0.5 * rho * W2 * c * Ct * r

        T = float(np.trapezoid(dT, self.r)) if hasattr(np, "trapezoid") else float(np.trapz(dT, self.r))
        Q = float(np.trapezoid(dQ, self.r)) if hasattr(np, "trapezoid") else float(np.trapz(dQ, self.r))
        P = Q * Omega
        ct = T / (rho * n ** 2 * D ** 4) if n > 0 else 0.0
        cp = P / (rho * n ** 3 * D ** 5) if n > 0 else 0.0
        # współczynnik doskonałości (figure of merit) w zawisie
        return BEMPoint(rpm, 0.0, 0.0, T, Q, P, ct, cp, 0.0)

    # ------------------------------------------------------------------ #
    def sweep(self, rpm: float, j_max: float = 1.2, n_points: int = 13,
              fluid: Optional[aero.Fluid] = None) -> BEMCurve:
        """Charakterystyka w zakresie współczynnika postępu ``J = 0 … j_max``."""
        fluid = fluid or aero.air_isa()
        D = 2 * self.R
        n = rpm / 60.0
        curve = BEMCurve()
        for k in range(n_points):
            J = j_max * k / (n_points - 1)
            V = J * n * D
            pt = self.hover(rpm, fluid) if V <= 1e-6 else self.analyze(rpm, V, fluid)
            curve.points.append(pt)
        return curve


# --------------------------------------------------------------------------- #
def plot_curve(curve: "BEMCurve", path: str = "", title: str = "") -> Optional[str]:
    """Rysuje charakterystyki C_T, C_P i η w funkcji J (wymaga matplotlib)."""
    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except Exception:  # pragma: no cover
        return None
    J = curve.J
    fig, ax1 = plt.subplots(figsize=(8, 5))
    ax1.plot(J, curve.ct, "b-o", ms=3, label="C_T")
    ax1.plot(J, curve.cp, "g-s", ms=3, label="C_P")
    ax1.set_xlabel("Współczynnik postępu J")
    ax1.set_ylabel("C_T, C_P")
    ax1.grid(True, alpha=0.3)
    ax1.axhline(0, color="k", lw=0.6)
    ax2 = ax1.twinx()
    ax2.plot(J, curve.efficiency, "r-^", ms=3, label="η")
    ax2.set_ylabel("Sprawność η")
    ax2.set_ylim(0, 1)
    lines1, labels1 = ax1.get_legend_handles_labels()
    lines2, labels2 = ax2.get_legend_handles_labels()
    ax1.legend(lines1 + lines2, labels1 + labels2, loc="upper center", ncol=3)
    be = curve.best_efficiency()
    if be:
        ax2.annotate(f"η_max={be.efficiency:.2f} @ J={be.J:.2f}",
                     xy=(be.J, be.efficiency), xytext=(be.J, be.efficiency + 0.08),
                     ha="center", fontsize=9,
                     arrowprops=dict(arrowstyle="->", color="r"))
    fig.suptitle(title or "Charakterystyka śmigła (BEM)")
    fig.tight_layout()
    if not path:
        path = "propeller_performance.png"
    fig.savefig(path, dpi=115)
    plt.close(fig)
    return path
