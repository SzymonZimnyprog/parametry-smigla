"""Rozkłady wielkości wzdłuż promienia łopaty.

Wszystkie rozkłady są funkcjami znormalizowanej współrzędnej promieniowej
``s ∈ [0, 1]`` (gdzie ``s = 0`` to nasada/root przy piaście, a ``s = 1`` to
koniec/tip łopaty).

Obsługiwane rodzaje (``kind``):

* ``constant``     — wartość stała (``value``).
* ``linear``       — liniowo od ``root`` do ``tip``.
* ``polynomial``   — wielomian: ``sum(coeffs[i] * s**i)``.
* ``elliptical``   — eliptyczny (np. obrys cięciwy): ``scale*sqrt(1-((s-c)/hw)^2)``.
* ``parabolic``    — paraboliczny z maksimum w ``peak_at``.
* ``spline``       — gładki spline przez punkty kontrolne ``points=[(s,v),...]``.
* ``table``        — interpolacja liniowa przez ``points``.

These distributions are functions of the normalised radial coordinate
``s ∈ [0, 1]`` (root → tip). See the Polish docstring for the list of kinds.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import List, Optional, Sequence, Tuple

import numpy as np

try:  # spline gładki, jeśli dostępne scipy
    from scipy.interpolate import CubicSpline, PchipInterpolator

    _HAVE_SCIPY = True
except Exception:  # pragma: no cover
    _HAVE_SCIPY = False


class Distribution:
    """Rozkład wartości wzdłuż znormalizowanego promienia ``s ∈ [0, 1]``."""

    def __init__(
        self,
        kind: str = "constant",
        value: float = 1.0,
        root: Optional[float] = None,
        tip: Optional[float] = None,
        coeffs: Optional[Sequence[float]] = None,
        scale: float = 1.0,
        center: float = 0.0,
        halfwidth: float = 1.0,
        peak: float = 1.0,
        peak_at: float = 0.5,
        points: Optional[Sequence[Tuple[float, float]]] = None,
        clamp_min: Optional[float] = None,
        clamp_max: Optional[float] = None,
    ):
        self.kind = (kind or "constant").lower()
        self.value = value
        self.root = root
        self.tip = tip
        self.coeffs = list(coeffs) if coeffs is not None else None
        self.scale = scale
        self.center = center
        self.halfwidth = halfwidth
        self.peak = peak
        self.peak_at = peak_at
        self.points = [tuple(p) for p in points] if points else None
        self.clamp_min = clamp_min
        self.clamp_max = clamp_max
        self._spline = None
        if self.kind in ("spline", "table") and self.points:
            self._build_interp()

    # ----------------------------------------------------------------- #
    def _build_interp(self) -> None:
        pts = sorted(self.points, key=lambda p: p[0])
        self._sx = np.array([p[0] for p in pts], dtype=float)
        self._sy = np.array([p[1] for p in pts], dtype=float)
        if self.kind == "spline" and _HAVE_SCIPY and len(pts) >= 3:
            # PCHIP nie daje oscylacji (monotoniczność zachowana lokalnie)
            self._spline = PchipInterpolator(self._sx, self._sy, extrapolate=True)
        else:
            self._spline = None  # użyjemy np.interp

    # ----------------------------------------------------------------- #
    def __call__(self, s) -> np.ndarray:
        return self.evaluate(s)

    def evaluate(self, s) -> np.ndarray:
        """Oblicza rozkład w punktach ``s`` (skalar lub tablica)."""
        s = np.asarray(s, dtype=float)
        k = self.kind
        if k == "constant":
            out = np.full_like(s, float(self.value))
        elif k == "linear":
            root = self.value if self.root is None else self.root
            tip = self.value if self.tip is None else self.tip
            out = root + (tip - root) * s
        elif k == "polynomial":
            coeffs = self.coeffs or [self.value]
            out = np.zeros_like(s)
            for i, c in enumerate(coeffs):
                out = out + c * s**i
        elif k == "elliptical":
            arg = 1.0 - ((s - self.center) / max(self.halfwidth, 1e-9)) ** 2
            out = self.scale * np.sqrt(np.clip(arg, 0.0, None))
        elif k == "parabolic":
            # max = peak w peak_at, schodzi do ~root/tip na końcach
            base = self.value
            out = self.peak - (self.peak - base) * ((s - self.peak_at) / max(
                self.peak_at, 1 - self.peak_at, 1e-9)) ** 2
        elif k in ("spline", "table"):
            if self._spline is not None:
                out = self._spline(s)
            else:
                out = np.interp(s, self._sx, self._sy)
        else:
            raise ValueError(f"Nieznany rodzaj rozkładu: {self.kind!r}")
        out = np.asarray(out, dtype=float)
        if self.clamp_min is not None:
            out = np.maximum(out, self.clamp_min)
        if self.clamp_max is not None:
            out = np.minimum(out, self.clamp_max)
        return out

    # ----------------------------------------------------------------- #
    def to_dict(self) -> dict:
        d = {"kind": self.kind}
        for key in (
            "value", "root", "tip", "coeffs", "scale", "center", "halfwidth",
            "peak", "peak_at", "points", "clamp_min", "clamp_max",
        ):
            v = getattr(self, key)
            if v is not None:
                d[key] = v
        return d

    @classmethod
    def from_dict(cls, d) -> "Distribution":
        if isinstance(d, Distribution):
            return d
        if isinstance(d, (int, float)):
            return cls(kind="constant", value=float(d))
        if d is None:
            return cls(kind="constant", value=0.0)
        d = dict(d)
        return cls(**d)

    def __repr__(self) -> str:  # pragma: no cover
        return f"<Distribution {self.kind} {self.to_dict()}>"


# --------------------------------------------------------------------------- #
# Gotowe konstruktory typowych rozkładów dla śmigieł                          #
# --------------------------------------------------------------------------- #
def constant(value: float) -> Distribution:
    return Distribution("constant", value=value)


def linear(root: float, tip: float) -> Distribution:
    return Distribution("linear", root=root, tip=tip)


def elliptical_chord(c_max: float, root_frac: float = 0.0) -> Distribution:
    """Obrys eliptyczny cięciwy z maksimum bliżej środka.

    ``c_max`` w jednostkach długości; ``root_frac`` przesuwa centrum elipsy.
    """
    return Distribution(
        "elliptical", scale=c_max, center=0.5 + root_frac * 0.0, halfwidth=0.55,
        clamp_min=0.0,
    )


def taper_chord(c_root: float, c_tip: float) -> Distribution:
    return linear(c_root, c_tip)


def thickness_taper(tc_root: float = 0.20, tc_tip: float = 0.08) -> Distribution:
    """Typowy rozkład grubości względnej (gruba nasada → cienki koniec)."""
    return linear(tc_root, tc_tip)


def control_points(points: Sequence[Tuple[float, float]], smooth: bool = True) -> Distribution:
    return Distribution("spline" if smooth else "table", points=list(points))


# --------------------------------------------------------------------------- #
# Skok geometryczny <-> kąt nastawienia łopaty                                #
# --------------------------------------------------------------------------- #
def pitch_to_beta(pitch_length: float, radius: float) -> float:
    """Przelicza skok geometryczny ``P`` (długość/obrót) na kąt ``β`` [rad].

    ``β = atan(P / (2π r))``  — kąt linii cięciwy względem płaszczyzny obrotu.
    """
    if radius <= 1e-9:
        return np.pi / 2
    return float(np.arctan(pitch_length / (2 * np.pi * radius)))


def beta_to_pitch(beta_rad: float, radius: float) -> float:
    """Przelicza kąt ``β`` [rad] na lokalny skok geometryczny w danym promieniu."""
    return float(2 * np.pi * radius * np.tan(beta_rad))


@dataclass
class PitchModel:
    """Model skoku łopaty.

    Dwa tryby:

    * ``mode="geometric"`` — stały skok geometryczny ``pitch`` (np. 4.5 cala
      przy śmigle 10x4.5). Kąt liczony per promień: ``β(r)=atan(P/(2πr))``.
    * ``mode="beta"``      — bezpośredni rozkład kąta ``β`` (w stopniach) wzdłuż
      promienia, zadany przez :class:`Distribution`.

    A blade pitch model with two modes (constant geometric pitch, or a direct
    blade-angle distribution); see Polish docstring.
    """

    mode: str = "geometric"
    pitch: float = 0.0  # długość skoku (jednostki długości jak średnica)
    pitch_dist: Optional[Distribution] = None  # rozkład skoku (mode=geometric)
    beta_dist: Optional[Distribution] = None  # rozkład kąta [deg] (mode=beta)

    def beta_at(self, radius: float, tip_radius: float, hub_radius: float) -> float:
        """Zwraca kąt ``β`` [rad] na zadanym promieniu fizycznym ``radius``."""
        span = max(tip_radius - hub_radius, 1e-9)
        s = (radius - hub_radius) / span
        s = float(np.clip(s, 0.0, 1.0))
        if self.mode == "beta" and self.beta_dist is not None:
            return float(np.radians(self.beta_dist.evaluate(s)))
        # tryb geometryczny
        if self.pitch_dist is not None:
            p = float(self.pitch_dist.evaluate(s))
        else:
            p = self.pitch
        return pitch_to_beta(p, radius)
