"""Biblioteka profili lotniczych (airfoils) dla sekcji łopaty śmigła.

Każdy profil zwraca zamkniętą pętlę współrzędnych ``(x, y)`` znormalizowanych do
cięciwy = 1.  Konwencja:

* krawędź natarcia (leading edge, LE) w okolicy ``x = 0``,
* krawędź spływu (trailing edge, TE) w okolicy ``x = 1``,
* linia cięciwy wzdłuż osi ``x``,
* punkty ułożone jako jedna zamknięta pętla: TE → górna powierzchnia → LE →
  dolna powierzchnia → TE (kolejność wygodna do tworzenia konturu/wire w CAD).

Profil można przeskalować do zadanej względnej grubości (``thickness_ratio``),
co wykorzystuje generator geometrii przy budowie rozkładu grubości łopaty.

Each airfoil returns a closed loop of ``(x, y)`` coordinates normalised to a
unit chord.  See the Polish docstring above for the ordering convention.
"""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from typing import Dict, Optional, Sequence

import numpy as np

DATA_DIR = os.path.join(os.path.dirname(__file__), "data", "airfoils")


# --------------------------------------------------------------------------- #
# Funkcje pomocnicze                                                          #
# --------------------------------------------------------------------------- #
def cosine_spacing(n: int) -> np.ndarray:
    """Zwraca ``n`` punktów na ``[0, 1]`` zagęszczonych przy 0 i 1 (LE/TE)."""
    beta = np.linspace(0.0, np.pi, n)
    return (1.0 - np.cos(beta)) / 2.0


def _max_thickness(coords: np.ndarray) -> float:
    """Szacuje maksymalną grubość względną zamkniętego konturu profilu."""
    x = coords[:, 0]
    y = coords[:, 1]
    # Dla każdej stacji x bierzemy rozpiętość y (przybliżenie grubości).
    order = np.argsort(x)
    xs = x[order]
    ys = y[order]
    # próbkujemy
    grid = np.linspace(xs.min(), xs.max(), 200)
    top = np.interp(grid, xs, ys)
    # by oszacować grubość rozdzielamy górę i dół — użyj otoczki
    thick = 0.0
    for xc in np.linspace(0.0, 1.0, 100):
        m = np.abs(x - xc) < 0.02
        if np.count_nonzero(m) >= 2:
            thick = max(thick, float(y[m].max() - y[m].min()))
    return thick


def _close_loop(coords: np.ndarray) -> np.ndarray:
    """Zapewnia, że pierwszy i ostatni punkt pokrywają się (zamknięta pętla)."""
    if not np.allclose(coords[0], coords[-1]):
        coords = np.vstack([coords, coords[0]])
    return coords


# --------------------------------------------------------------------------- #
# Klasy profili                                                               #
# --------------------------------------------------------------------------- #
class Airfoil:
    """Abstrakcyjny profil. Podklasy implementują :meth:`_raw_section`."""

    name: str = "airfoil"
    #: bazowa grubość względna kształtu (t/c), wykorzystywana przy skalowaniu
    base_thickness: float = 0.12

    def _raw_section(self, n_points: int, closed_te: bool, cosine: bool) -> np.ndarray:
        raise NotImplementedError

    def section(
        self,
        n_points: int = 120,
        thickness_ratio: Optional[float] = None,
        closed_te: bool = True,
        cosine: bool = True,
    ) -> np.ndarray:
        """Zwraca współrzędne profilu jako tablicę ``(M, 2)`` (zamknięta pętla).

        Parameters
        ----------
        n_points:
            Liczba punktów na powierzchnię (górną/dolną). Wynikowy kontur ma
            ~``2*n_points`` punktów.
        thickness_ratio:
            Docelowa grubość względna ``t/c``. Jeśli ``None`` — kształt bazowy.
        closed_te:
            Czy domknąć krawędź spływu (zerowa grubość na TE).
        cosine:
            Rozkład kosinusowy punktów (zagęszczenie przy LE/TE).
        """
        coords = self._raw_section(n_points, closed_te, cosine)
        coords = self._apply_thickness(coords, thickness_ratio)
        return _close_loop(coords)

    def _apply_thickness(
        self, coords: np.ndarray, thickness_ratio: Optional[float]
    ) -> np.ndarray:
        if thickness_ratio is None:
            return coords
        base = _max_thickness(coords)
        if base <= 1e-9:
            return coords
        scale = float(thickness_ratio) / base
        out = coords.copy()
        # skalujemy tylko grubość względem lokalnej linii szkieletowej:
        # przybliżenie — skalujemy y wokół linii środkowej kształtu.
        # Dla profili o małej krzywiźnie wystarcza skalowanie y wokół 0.
        camber = _camber_line(coords)
        xq = out[:, 0]
        yc = np.interp(xq, camber[:, 0], camber[:, 1])
        out[:, 1] = yc + (out[:, 1] - yc) * scale
        return out

    # wygoda
    def __repr__(self) -> str:  # pragma: no cover - tylko diagnostyka
        return f"<Airfoil {self.name} t/c≈{self.base_thickness:.3f}>"


def _camber_line(coords: np.ndarray, n: int = 60) -> np.ndarray:
    """Szacuje linię szkieletową (mean camber line) z konturu profilu."""
    x = coords[:, 0]
    y = coords[:, 1]
    grid = np.linspace(x.min(), x.max(), n)
    mids = []
    for xc in grid:
        m = np.abs(x - xc) < (1.5 / n)
        if np.count_nonzero(m) >= 1:
            mids.append((xc, float(y[m].mean())))
    if not mids:
        return np.column_stack([grid, np.zeros_like(grid)])
    return np.asarray(mids)


class NACA4(Airfoil):
    """Profil NACA 4-cyfrowy (np. ``2412``).

    ``m`` — maksymalna strzałka ugięcia (camber) jako ułamek cięciwy,
    ``p`` — położenie maks. strzałki, ``t`` — maksymalna grubość względna.
    """

    def __init__(self, m: float = 0.0, p: float = 0.0, t: float = 0.12, name: str = ""):
        self.m = float(m)
        self.p = float(p)
        self.t = float(t)
        self.base_thickness = self.t
        self.name = name or f"naca{self._digits()}"

    @classmethod
    def from_code(cls, code: str) -> "NACA4":
        code = str(code).strip().lower().replace("naca", "").strip()
        if len(code) != 4 or not code.isdigit():
            raise ValueError(f"Niepoprawny kod NACA 4-cyfrowy: {code!r}")
        m = int(code[0]) / 100.0
        p = int(code[1]) / 10.0
        t = int(code[2:]) / 100.0
        return cls(m, p, t, name=f"naca{code}")

    def _digits(self) -> str:
        return f"{int(round(self.m*100))}{int(round(self.p*10))}{int(round(self.t*100)):02d}"

    def _raw_section(self, n_points, closed_te, cosine) -> np.ndarray:
        x = cosine_spacing(n_points) if cosine else np.linspace(0, 1, n_points)
        a4 = 0.1015 if not closed_te else 0.1036
        yt = (
            5
            * self.t
            * (
                0.2969 * np.sqrt(x)
                - 0.1260 * x
                - 0.3516 * x**2
                + 0.2843 * x**3
                - a4 * x**4
            )
        )
        if self.m > 0 and 0 < self.p < 1:
            yc = np.where(
                x < self.p,
                self.m / self.p**2 * (2 * self.p * x - x**2),
                self.m / (1 - self.p) ** 2 * ((1 - 2 * self.p) + 2 * self.p * x - x**2),
            )
            dyc = np.where(
                x < self.p,
                2 * self.m / self.p**2 * (self.p - x),
                2 * self.m / (1 - self.p) ** 2 * (self.p - x),
            )
        else:
            yc = np.zeros_like(x)
            dyc = np.zeros_like(x)
        theta = np.arctan(dyc)
        xu = x - yt * np.sin(theta)
        yu = yc + yt * np.cos(theta)
        xl = x + yt * np.sin(theta)
        yl = yc - yt * np.cos(theta)
        # TE -> LE po górnej, LE -> TE po dolnej
        upper = np.column_stack([xu[::-1], yu[::-1]])
        lower = np.column_stack([xl[1:], yl[1:]])
        return np.vstack([upper, lower])


class NACA5(Airfoil):
    """Profil NACA 5-cyfrowy (standardowy, nie-refleksyjny), np. ``23012``."""

    # tabela: p -> (m, k1) dla standardowej serii
    _TABLE: Dict[int, "tuple[float, float]"] = {
        210: (0.0580, 361.4),
        220: (0.1260, 51.64),
        230: (0.2025, 15.957),
        240: (0.2900, 6.643),
        250: (0.3910, 3.230),
    }

    def __init__(self, code: str):
        code = str(code).strip().lower().replace("naca", "")
        if len(code) != 5 or not code.isdigit():
            raise ValueError(f"Niepoprawny kod NACA 5-cyfrowy: {code!r}")
        self.cl = int(code[0]) * 0.15
        self.pcode = int(code[1:3])
        self.t = int(code[3:]) / 100.0
        self.base_thickness = self.t
        self.name = f"naca{code}"
        key = self.pcode * 10
        if key not in self._TABLE:
            # najbliższy znany
            key = min(self._TABLE, key=lambda k: abs(k - key))
        self.m_const, self.k1 = self._TABLE[key]
        self.p = (self.pcode / 2.0) / 100.0

    def _raw_section(self, n_points, closed_te, cosine) -> np.ndarray:
        x = cosine_spacing(n_points) if cosine else np.linspace(0, 1, n_points)
        a4 = 0.1015 if not closed_te else 0.1036
        yt = (
            5
            * self.t
            * (
                0.2969 * np.sqrt(x)
                - 0.1260 * x
                - 0.3516 * x**2
                + 0.2843 * x**3
                - a4 * x**4
            )
        )
        m = self.m_const
        k1 = self.k1
        yc = np.where(
            x < m,
            k1 / 6 * (x**3 - 3 * m * x**2 + m**2 * (3 - m) * x),
            k1 * m**3 / 6 * (1 - x),
        )
        dyc = np.where(
            x < m,
            k1 / 6 * (3 * x**2 - 6 * m * x + m**2 * (3 - m)),
            -k1 * m**3 / 6,
        )
        theta = np.arctan(dyc)
        xu = x - yt * np.sin(theta)
        yu = yc + yt * np.cos(theta)
        xl = x + yt * np.sin(theta)
        yl = yc - yt * np.cos(theta)
        upper = np.column_stack([xu[::-1], yu[::-1]])
        lower = np.column_stack([xl[1:], yl[1:]])
        return np.vstack([upper, lower])


class FlatPlate(Airfoil):
    """Cienka płyta o zaokrąglonych krawędziach (profil zastępczy)."""

    def __init__(self, t: float = 0.04, name: str = "flat_plate"):
        self.t = float(t)
        self.base_thickness = self.t
        self.name = name

    def _raw_section(self, n_points, closed_te, cosine) -> np.ndarray:
        x = cosine_spacing(n_points) if cosine else np.linspace(0, 1, n_points)
        r = self.t / 2.0
        # elipsoidalna grubość -> zaokrąglone końce
        yt = r * np.sqrt(np.clip(1 - (2 * x - 1) ** 2, 0, 1))
        upper = np.column_stack([x[::-1], yt[::-1]])
        lower = np.column_stack([x[1:], -yt[1:]])
        return np.vstack([upper, lower])


class Ellipse(Airfoil):
    """Profil eliptyczny (np. do prostych wentylatorów / studiów)."""

    def __init__(self, t: float = 0.12, name: str = "ellipse"):
        self.t = float(t)
        self.base_thickness = self.t
        self.name = name

    def _raw_section(self, n_points, closed_te, cosine) -> np.ndarray:
        x = cosine_spacing(n_points) if cosine else np.linspace(0, 1, n_points)
        yt = (self.t / 2.0) * np.sqrt(np.clip(1 - (2 * x - 1) ** 2, 0, 1))
        upper = np.column_stack([x[::-1], yt[::-1]])
        lower = np.column_stack([x[1:], -yt[1:]])
        return np.vstack([upper, lower])


class DatAirfoil(Airfoil):
    """Profil wczytany z pliku ``.dat`` (format Selig lub Lednicer)."""

    def __init__(self, path: str, name: str = ""):
        self.path = path
        self.name = name or os.path.splitext(os.path.basename(path))[0]
        self._coords = load_dat(path)
        self.base_thickness = _max_thickness(self._coords)

    def _raw_section(self, n_points, closed_te, cosine) -> np.ndarray:
        # Resampling konturu wzdłuż długości łuku do ~2*n_points punktów.
        coords = self._coords
        d = np.r_[0.0, np.cumsum(np.hypot(np.diff(coords[:, 0]), np.diff(coords[:, 1])))]
        if d[-1] <= 0:
            return coords
        u = d / d[-1]
        target = np.linspace(0, 1, 2 * n_points)
        xr = np.interp(target, u, coords[:, 0])
        yr = np.interp(target, u, coords[:, 1])
        return np.column_stack([xr, yr])


def load_dat(path: str) -> np.ndarray:
    """Wczytuje współrzędne profilu z pliku ``.dat``.

    Obsługuje format Selig (jedna pętla TE→góra→LE→dół→TE) oraz Lednicer
    (dwa bloki: góra i dół, poprzedzone licznikami punktów).
    """
    rows = []
    with open(path, "r", encoding="utf-8", errors="ignore") as fh:
        for line in fh:
            parts = line.split()
            if len(parts) < 2:
                continue
            try:
                a, b = float(parts[0]), float(parts[1])
            except ValueError:
                continue  # nagłówek / nazwa
            rows.append((a, b))
    arr = np.asarray(rows, dtype=float)
    if arr.size == 0:
        raise ValueError(f"Brak współrzędnych w pliku: {path}")
    # Wykryj format Lednicer: pierwsza linia to dwie liczby ~ liczby punktów (>1)
    if arr[0, 0] > 1.5 and arr[0, 1] > 1.5:
        n_top = int(round(arr[0, 0]))
        body = arr[1:]
        top = body[:n_top]
        bot = body[n_top:]
        # top: LE->TE, bot: LE->TE  =>  zbuduj TE->LE(top reversed)+LE->TE(bot)
        coords = np.vstack([top[::-1], bot[1:]])
    else:
        coords = arr
    # normalizacja do cięciwy = 1, LE w x=0
    xmin = coords[:, 0].min()
    coords[:, 0] -= xmin
    chord = coords[:, 0].max()
    if chord > 0:
        coords /= chord
    return coords


# --------------------------------------------------------------------------- #
# Fabryka                                                                     #
# --------------------------------------------------------------------------- #
@dataclass
class AirfoilDescriptor:
    """Lekki opis profilu (do serializacji); patrz też ``parameters.AirfoilSpec``."""

    kind: str = "naca4"
    code: str = "2412"
    t: float = 0.12
    path: str = ""
    name: str = ""
    extra: Dict[str, float] = field(default_factory=dict)


def make_airfoil(spec) -> Airfoil:
    """Tworzy obiekt :class:`Airfoil` z opisu (dict, AirfoilSpec lub Airfoil)."""
    if isinstance(spec, Airfoil):
        return spec
    # akceptuj dataclass parameters.AirfoilSpec lub dict
    if hasattr(spec, "kind"):
        kind = spec.kind
        code = getattr(spec, "code", "")
        t = getattr(spec, "t", 0.12)
        path = getattr(spec, "path", "")
        name = getattr(spec, "name", "")
    elif isinstance(spec, dict):
        kind = spec.get("kind", "naca4")
        code = spec.get("code", "")
        t = spec.get("t", 0.12)
        path = spec.get("path", "")
        name = spec.get("name", "")
    elif isinstance(spec, str):
        # skrót: "naca2412", "clark_y", ścieżka do .dat
        s = spec.strip().lower()
        if s.endswith(".dat"):
            return DatAirfoil(spec)
        if s.startswith("naca"):
            digits = s.replace("naca", "")
            return NACA5(digits) if len(digits) == 5 else NACA4.from_code(digits)
        if s in _BUILTIN:
            return _BUILTIN[s]()
        raise ValueError(f"Nieznany skrót profilu: {spec!r}")
    else:
        raise TypeError(f"Nieobsługiwany typ opisu profilu: {type(spec)!r}")

    kind = (kind or "naca4").lower()
    if kind == "naca4":
        return NACA4.from_code(code) if code else NACA4(t=t)
    if kind == "naca5":
        return NACA5(code)
    if kind in ("flat", "flat_plate", "plate"):
        return FlatPlate(t=t)
    if kind in ("ellipse", "elliptic"):
        return Ellipse(t=t)
    if kind in ("dat", "file"):
        return DatAirfoil(path, name=name)
    if kind in _BUILTIN:
        return _BUILTIN[kind]()
    raise ValueError(f"Nieznany rodzaj profilu: {kind!r}")


def _clark_y() -> Airfoil:
    path = os.path.join(DATA_DIR, "clark_y.dat")
    if os.path.exists(path):
        return DatAirfoil(path, name="clark_y")
    # awaryjnie: NACA o zbliżonej grubości
    return NACA4(m=0.034, p=0.42, t=0.117, name="clark_y_approx")


def _e63() -> Airfoil:
    path = os.path.join(DATA_DIR, "eppler_e63.dat")
    if os.path.exists(path):
        return DatAirfoil(path, name="eppler_e63")
    return NACA4(m=0.05, p=0.45, t=0.06, name="e63_approx")


#: wbudowane profile dostępne po nazwie
_BUILTIN = {
    "clark_y": _clark_y,
    "clarky": _clark_y,
    "e63": _e63,
    "eppler_e63": _e63,
}


def available_airfoils() -> Sequence[str]:
    """Lista nazw wbudowanych profili + przykłady kodów NACA."""
    return sorted(set(_BUILTIN) | {"naca0012", "naca2412", "naca4412", "naca23012"})
