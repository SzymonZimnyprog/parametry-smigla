"""Klasa :class:`Propeller` — budowa kompletnej geometrii i eksport STEP/STL.

Spina parametry (:class:`propgen.parameters.PropellerSpec`), profile, rozkłady i
silnik geometrii (:mod:`propgen.geometry`) w jeden, łatwy w użyciu obiekt::

    from propgen import PropellerSpec, Propeller
    spec = PropellerSpec.load("prop.yaml")
    Propeller(spec).build().export_step("prop.step")
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Dict, List, Optional, Tuple

import numpy as np

from . import geometry
from .airfoils import Airfoil, make_airfoil
from .parameters import PropellerSpec, _scaled_distribution, as_distribution

#: gęstości materiałów [g/cm³] do orientacyjnego oszacowania masy
MATERIAL_DENSITY = {
    "aluminium": 2.70, "aluminum": 2.70, "stal": 7.85, "steel": 7.85,
    "drewno": 0.65, "wood": 0.65, "carbon": 1.55, "kompozyt": 1.55,
    "nylon": 1.14, "petg": 1.27, "abs": 1.04, "pla": 1.24, "brass": 8.5,
}


@dataclass
class BladeStation:
    s: float            # znormalizowany promień [0..1]
    radius: float       # [mm]
    chord: float        # [mm]
    beta_deg: float     # kąt nastawienia [°]
    thickness_ratio: float
    rake: float
    skew: float
    embed: bool = False


class Propeller:
    """Generator geometrii śmigła na podstawie :class:`PropellerSpec`."""

    def __init__(self, spec: PropellerSpec):
        self.spec = spec
        self.shape = None          # wynikowy kształt CAD (Shape/Compound)
        self.blade = None          # bryła pojedynczej łopaty
        self.hub = None            # bryła piasty
        self.single_solid = None   # czy wynik to jedna bryła
        self.stations: List[BladeStation] = []
        self.stats: Dict[str, float] = {}

    # ------------------------------------------------------------------ #
    @classmethod
    def from_preset(cls, name: str, **overrides) -> "Propeller":
        from .presets import build_spec

        return cls(build_spec(name, **overrides))

    @classmethod
    def load(cls, path: str) -> "Propeller":
        return cls(PropellerSpec.load(path))

    # ------------------------------------------------------------------ #
    def _airfoils(self) -> Tuple[Airfoil, Optional[Airfoil]]:
        root = make_airfoil(self.spec.blade.airfoil)
        tip = make_airfoil(self.spec.blade.airfoil_tip) if self.spec.blade.airfoil_tip else None
        return root, tip

    def _compute_stations(self) -> List[BladeStation]:
        spec = self.spec
        scale = spec.scale_mm
        R = spec.radius_mm
        r_root = spec.root_radius_mm()
        hub_R = spec.hub_diameter_mm() / 2.0

        chord_dist = spec.blade.resolve_chord(R, scale)
        thickness_dist = as_distribution(spec.blade.thickness)
        rake_dist = _scaled_distribution(as_distribution(spec.blade.rake), scale)
        skew_dist = _scaled_distribution(as_distribution(spec.blade.skew), scale)
        pitch_model = spec.blade.pitch_model(scale)

        n = max(3, spec.blade.n_sections)
        tcf = spec.blade.tip_chord_frac
        s_tip0 = 0.90

        def tip_factor(s: float) -> float:
            if s <= s_tip0:
                return 1.0
            f = (1.0 - s) / (1.0 - s_tip0)
            return tcf + (1.0 - tcf) * f

        stations: List[BladeStation] = []

        # --- przekroje wpuszczone w piastę (dla sumy logicznej) ---
        beta_root = pitch_model.beta_at(r_root, R, r_root)
        c_root = float(chord_dist.evaluate(0.0))
        tc_root = float(thickness_dist.evaluate(0.0))
        for rf in (0.62, 0.86):
            r_em = hub_R * rf
            if r_em < r_root:
                stations.append(BladeStation(
                    s=0.0, radius=r_em, chord=c_root, beta_deg=math.degrees(beta_root),
                    thickness_ratio=tc_root, rake=float(rake_dist.evaluate(0.0)),
                    skew=float(skew_dist.evaluate(0.0)), embed=True,
                ))

        # --- przekroje aerodynamiczne root → tip ---
        s_vals = np.linspace(0.0, 1.0, n)
        for s in s_vals:
            r = r_root + (R - r_root) * s
            c = float(chord_dist.evaluate(s)) * tip_factor(s)
            c = max(c, 1e-3)
            beta = pitch_model.beta_at(r, R, r_root)
            tc = float(thickness_dist.evaluate(s))
            stations.append(BladeStation(
                s=float(s), radius=r, chord=c, beta_deg=math.degrees(beta),
                thickness_ratio=tc, rake=float(rake_dist.evaluate(s)),
                skew=float(skew_dist.evaluate(s)), embed=False,
            ))
        return stations

    def _blade_wires(self) -> List[object]:
        geometry.require_cadquery()
        spec = self.spec
        root_af, tip_af = self._airfoils()
        M = max(40, spec.blade.section_points)
        hand = -1.0 if spec.hand in ("left", "ccw") else 1.0
        stack = spec.blade.stack_fraction

        wires = []
        for st in self.stations:
            tc = max(0.02, st.thickness_ratio)
            base = root_af.section(n_points=max(60, M // 2), thickness_ratio=tc)
            if tip_af is not None and not st.embed:
                tipc = tip_af.section(n_points=max(60, M // 2), thickness_ratio=tc)
                base_r = geometry.resample_loop(base, M)
                tip_r = geometry.resample_loop(tipc, M)
                coords = (1 - st.s) * base_r + st.s * tip_r
            else:
                coords = geometry.resample_loop(base, M)
            pts3d = geometry.place_section(
                coords, st.radius, st.chord, math.radians(st.beta_deg),
                rake=st.rake, skew=st.skew, stack_fraction=stack, hand_sign=hand,
            )
            wires.append(geometry.section_wire(pts3d))
        return wires

    # ------------------------------------------------------------------ #
    def build_blade(self):
        """Buduje i zwraca bryłę pojedynczej łopaty."""
        if not self.stations:
            self.stations = self._compute_stations()
        wires = self._blade_wires()
        self.blade = geometry.loft_blade(wires, ruled=False)
        return self.blade

    def build_hub(self):
        """Buduje i zwraca bryłę piasty."""
        spec = self.spec
        scale = spec.scale_mm
        h = spec.hub
        self.hub = geometry.make_hub(
            diameter=spec.hub_diameter_mm(),
            length=spec.hub_length_mm(),
            bore_diameter=h.bore_diameter * scale,
            bore_type=h.bore_type,
            bore_front_diameter=h.bore_front_diameter * scale,
            bore_back_diameter=h.bore_back_diameter * scale,
            key_width=h.key_width * scale,
            key_depth=h.key_depth * scale,
            bolt_circle_diameter=h.bolt_circle_diameter * scale,
            bolt_count=h.bolt_count,
            bolt_diameter=h.bolt_diameter * scale,
            spinner=h.spinner,
            spinner_height=h.spinner_height * scale,
        )
        return self.hub

    def build(self, union: bool = True, verbose: bool = False) -> "Propeller":
        """Buduje kompletną geometrię śmigła (łopaty + piasta)."""
        geometry.require_cadquery()
        issues = self.spec.validate()
        if issues:
            crit = [i for i in issues if "musi" in i or "niemożliwa" in i or ">=" in i]
            if crit:
                raise ValueError("Błędy specyfikacji:\n  - " + "\n  - ".join(crit))
        self.stations = self._compute_stations()
        if verbose:
            print(f"[propgen] przekrojów: {len(self.stations)} "
                  f"(w tym wpuszczone: {sum(s.embed for s in self.stations)})")
        self.build_blade()
        if verbose:
            print("[propgen] łopata zloftowana")
        self.build_hub()
        if verbose:
            print("[propgen] piasta gotowa")
        blades = geometry.pattern_blades(self.blade, self.spec.num_blades)
        fillet = self.spec.hub.fillet * self.spec.scale_mm
        self.shape, self.single_solid = geometry.assemble(
            blades, self.hub, union=union, fillet=fillet
        )
        if verbose:
            print(f"[propgen] montaż: {'jedna bryła' if self.single_solid else 'złożenie (compound)'}")
        self._compute_stats()
        return self

    # ------------------------------------------------------------------ #
    def _compute_stats(self) -> None:
        spec = self.spec
        R = spec.radius_mm
        st = self.stats
        st["diameter_mm"] = spec.diameter_mm
        st["radius_mm"] = R
        st["num_blades"] = spec.num_blades
        st["hub_diameter_mm"] = spec.hub_diameter_mm()
        st["hub_length_mm"] = spec.hub_length_mm()
        st["disk_area_mm2"] = math.pi * R * R
        st["root_radius_mm"] = spec.root_radius_mm()
        if self.stations:
            aero_st = [s for s in self.stations if not s.embed]
            st["chord_root_mm"] = aero_st[0].chord
            st["chord_max_mm"] = max(s.chord for s in aero_st)
            st["beta_root_deg"] = aero_st[0].beta_deg
            st["beta_tip_deg"] = aero_st[-1].beta_deg
            # skok geometryczny w 0.75R
            r075 = spec.root_radius_mm() + 0.75 * (R - spec.root_radius_mm())
            pm = spec.blade.pitch_model(spec.scale_mm)
            b075 = pm.beta_at(r075, R, spec.root_radius_mm())
            st["pitch_at_075R_mm"] = 2 * math.pi * r075 * math.tan(b075)
        try:
            if self.shape is not None:
                vol = self.shape.Volume()  # mm³
                st["volume_mm3"] = vol
                st["volume_cm3"] = vol / 1000.0
                for mat, dens in (("aluminium", 2.70), ("drewno", 0.65),
                                  ("carbon", 1.55), ("nylon", 1.14)):
                    st[f"mass_{mat}_g"] = vol / 1000.0 * dens
        except Exception:
            pass

    def mass_estimate(self, material: str = "aluminium") -> float:
        """Orientacyjna masa [g] dla materiału (po :meth:`build`)."""
        dens = MATERIAL_DENSITY.get(material.lower(), 2.70)
        vol_cm3 = self.stats.get("volume_cm3")
        if vol_cm3 is None:
            return float("nan")
        return vol_cm3 * dens

    def is_valid(self) -> bool:
        try:
            return bool(self.shape is not None and self.shape.isValid())
        except Exception:
            return self.shape is not None

    # ------------------------------------------------------------------ #
    def export_step(self, path: str) -> str:
        """Eksportuje geometrię do pliku STEP."""
        import cadquery as cq

        if self.shape is None:
            self.build()
        cq.exporters.export(self.shape, path, exportType="STEP")
        return path

    def export_stl(self, path: str, tolerance: float = 0.05, angular: float = 0.2) -> str:
        """Eksportuje geometrię do pliku STL (siatka)."""
        import cadquery as cq

        if self.shape is None:
            self.build()
        cq.exporters.export(
            self.shape, path, exportType="STL", tolerance=tolerance, angularTolerance=angular
        )
        return path

    def export(self, path: str, fmt: str = "auto") -> List[str]:
        """Eksportuje wg rozszerzenia lub ``fmt``.

        ``fmt``: ``auto`` | ``both`` (STEP+STL) | ``step`` | ``stl`` | ``3mf`` |
        ``amf`` | ``gltf`` | ``brep`` | ``vrml``.
        """
        if self.shape is None:
            self.build()
        base, ext = os.path.splitext(path)
        if fmt.lower() == "both":
            return [geometry.export_shape(self.shape, base + ".step"),
                    geometry.export_shape(self.shape, base + ".stl")]
        return [geometry.export_shape(self.shape, path, fmt=fmt)]

    # ------------------------------------------------------------------ #
    def report(self) -> str:
        """Tekstowy raport geometrii (po :meth:`build`)."""
        from .report import geometry_report

        return geometry_report(self)

    # ---------------- analiza osiągów (BEM) ---------------- #
    def bem_model(self, n_stations: int = 24):
        """Zwraca model BEM (:class:`propgen.bem.BladeElementModel`) tej łopaty."""
        from .bem import BladeElementModel

        return BladeElementModel(self.spec, n_stations=n_stations)

    def analyze(self, rpm: float, speed_ms: float = 0.0, fluid=None, n_stations: int = 24):
        """Analiza BEM w punkcie pracy (ciąg, moment, moc, sprawność)."""
        return self.bem_model(n_stations).analyze(rpm, speed_ms, fluid)

    def performance(self, rpm: float, j_max: float = 1.2, n_points: int = 13,
                    fluid=None, n_stations: int = 24):
        """Charakterystyka BEM w zakresie J (:class:`propgen.bem.BEMCurve`)."""
        return self.bem_model(n_stations).sweep(rpm, j_max, n_points, fluid)

    def plot_performance(self, rpm: float, path: str = "", j_max: float = 1.2,
                         fluid=None) -> Optional[str]:
        """Rysuje charakterystykę C_T/C_P/η w funkcji J (wymaga matplotlib)."""
        from .bem import plot_curve

        curve = self.performance(rpm, j_max=j_max, fluid=fluid)
        return plot_curve(curve, path or f"{self.spec.name}_performance.png",
                          title=f"{self.spec.name} @ {rpm:.0f} rpm")

    def plot_blade(self, path: str = "") -> Optional[str]:
        """Wykres obrysu, rozkładu kąta i grubości (wymaga matplotlib)."""
        try:
            import matplotlib

            matplotlib.use("Agg")
            import matplotlib.pyplot as plt
        except Exception:  # pragma: no cover
            return None
        if not self.stations:
            self.stations = self._compute_stations()
        aero = [s for s in self.stations if not s.embed]
        r = [s.radius for s in aero]
        c = [s.chord for s in aero]
        beta = [s.beta_deg for s in aero]
        tc = [s.thickness_ratio for s in aero]
        stack = self.spec.blade.stack_fraction

        fig, ax = plt.subplots(1, 3, figsize=(13, 4))
        le = [+stack * cc for cc in c]
        te = [-(1 - stack) * cc for cc in c]
        ax[0].plot(le, r, "b"); ax[0].plot(te, r, "b")
        ax[0].fill_betweenx(r, te, le, alpha=0.25)
        ax[0].set_title("Obrys łopaty (planform)"); ax[0].set_xlabel("cięciwa [mm]")
        ax[0].set_ylabel("promień [mm]"); ax[0].axis("equal"); ax[0].grid(True, alpha=0.3)
        ax[1].plot(r, beta, "r"); ax[1].set_title("Kąt nastawienia β")
        ax[1].set_xlabel("promień [mm]"); ax[1].set_ylabel("β [°]"); ax[1].grid(True, alpha=0.3)
        ax[2].plot(r, tc, "g"); ax[2].set_title("Grubość względna t/c")
        ax[2].set_xlabel("promień [mm]"); ax[2].set_ylabel("t/c"); ax[2].grid(True, alpha=0.3)
        fig.suptitle(f"{self.spec.name}  —  Ø{self.spec.diameter_mm:.0f} mm, {self.spec.num_blades} łopat")
        fig.tight_layout()
        if not path:
            path = f"{self.spec.name}_blade.png"
        fig.savefig(path, dpi=110)
        plt.close(fig)
        return path


def load_propeller(path: str) -> Propeller:
    """Wczytuje specyfikację z pliku i zwraca :class:`Propeller`."""
    return Propeller.load(path)
