"""Wentylator kanałowy (EDF) — złożenie: wirnik + kanał + stojan + kadłub.

Klasa :class:`EDF` korzysta z :class:`propgen.propeller.Propeller` (wirnik) oraz
modułu :mod:`propgen.duct` (kanał, kadłub, kierownice) i składa kompletny model::

    from propgen import presets
    from propgen.edf import EDF
    edf = EDF(presets.build_spec("edf_70mm_full")).build()
    edf.export_step("edf.step")

Eksportowany STEP to **złożenie** (compound) dwóch zespołów: obrotowego
(wirnik) i nieruchomego (kanał + kierownice + kadłub).
"""

from __future__ import annotations

import math
import os
from dataclasses import dataclass
from typing import Dict, List, Optional

from . import duct as duct_mod
from . import geometry
from .parameters import (
    CenterBodySpec,
    DuctSpec,
    PropellerSpec,
    StatorSpec,
    _scaled_distribution,
    as_distribution,
)
from .propeller import Propeller


class EDF:
    """Generator wentylatora kanałowego na bazie :class:`PropellerSpec`."""

    def __init__(self, spec: PropellerSpec):
        self.spec = spec
        # zapewnij komplet specyfikacji EDF (uzupełnij domyślne)
        if spec.duct is None:
            spec.duct = DuctSpec()
        if spec.stator is None:
            spec.stator = StatorSpec()
        if spec.center_body is None:
            spec.center_body = CenterBodySpec()
        self.rotor_prop: Optional[Propeller] = None
        self.rotor = None
        self.duct = None
        self.center_body = None
        self.vanes: List = []
        self.stationary = None
        self.shape = None
        self.r_exit_mm = 0.0
        self.stator_count = 0
        self.stats: Dict[str, float] = {}

    # ------------------------------------------------------------------ #
    @classmethod
    def from_preset(cls, name: str, **overrides) -> "EDF":
        from .presets import build_spec

        return cls(build_spec(name, **overrides))

    @classmethod
    def load(cls, path: str) -> "EDF":
        return cls(PropellerSpec.load(path))

    # ------------------------------------------------------------------ #
    def _geom_params(self) -> Dict[str, float]:
        s = self.spec
        scale = s.scale_mm
        R = s.radius_mm
        d = s.duct
        cb = s.center_body
        st = s.stator

        tip_cl = d.tip_clearance * scale if d.tip_clearance > 0 else d.auto_clearance_frac * R
        wall = d.wall_thickness * scale if d.wall_thickness > 0 else d.auto_wall_frac * R
        Li = d.inlet_length * scale if d.inlet_length > 0 else d.auto_inlet_frac * R
        Le = d.exit_length * scale if d.exit_length > 0 else d.auto_exit_frac * R
        r_fan = R + tip_cl

        r_cb = s.center_body_radius_mm()
        hub_L = s.hub_length_mm()

        chord = st.chord * scale if (as_distribution(st.chord).kind != "constant" or st.chord) else 0.0
        if not chord:
            chord = st.auto_chord_frac * max(r_fan - r_cb, 1.0)
        z_stator = st.axial_offset * scale if st.axial_offset > 0 else st.auto_offset_frac * R
        z_stator = max(z_stator, hub_L * 0.5 + chord * 0.6 + 0.05 * R)

        return dict(scale=scale, R=R, tip_cl=tip_cl, wall=wall, Li=Li, Le=Le,
                    r_fan=r_fan, r_cb=r_cb, hub_L=hub_L, chord=chord, z_stator=z_stator)

    def _resolve_stator_count(self, tip_mach: Optional[float]) -> int:
        st = self.spec.stator
        if st.count and st.count > 0:
            return int(st.count)
        from .selector import select_stator_count

        res = select_stator_count(self.spec.num_blades, tip_mach=tip_mach)
        return res.recommended

    # ------------------------------------------------------------------ #
    def build(self, union_stationary: bool = True, verbose: bool = False) -> "EDF":
        """Buduje kompletny wentylator kanałowy."""
        geometry.require_cadquery()
        import cadquery as cq

        gp = self._geom_params()
        s = self.spec

        # --- wirnik ---
        self.rotor_prop = Propeller(s).build(verbose=verbose)
        self.rotor = self.rotor_prop.shape
        if verbose:
            print("[edf] wirnik gotowy")

        # --- dobór liczby kierownic (jeśli auto) ---
        tip_mach = None
        ap = s.meta.get("rpm")
        if ap:
            from . import aero
            fluid = aero.air_isa()
            tip_mach = aero.tip_mach(ap, gp["R"] * 2 / 1000.0, fluid)
        self.stator_count = self._resolve_stator_count(tip_mach)

        # --- kanał ---
        self.duct, self.r_exit_mm = duct_mod.make_duct(
            r_fan=gp["r_fan"], tip_clearance=gp["tip_cl"], wall=gp["wall"],
            inlet_length=gp["Li"], exit_length=gp["Le"],
            exit_area_ratio=s.duct.exit_area_ratio,
            lip_radius=s.duct.inlet_lip_radius * gp["scale"],
            mouth_extra=(s.duct.inlet_mouth_extra * gp["scale"]) or gp["wall"] * 0.5,
            center_body_radius_fan=gp["r_cb"],
            constant_until=gp["z_stator"] + gp["chord"] * 0.7,
            n_profile=s.duct.n_profile,
        )
        if verbose:
            print(f"[edf] kanał gotowy (r_wylot={self.r_exit_mm:.1f} mm)")

        # --- kołnierz montażowy (opcjonalny) ---
        if s.duct.mount_flange:
            fw = (s.duct.flange_width * gp["scale"]) or gp["wall"] * 1.6
            ft = (s.duct.flange_thickness * gp["scale"]) or gp["wall"] * 0.8
            fz = s.duct.flange_z * gp["scale"]   # 0 => płaszczyzna wirnika
            inner = gp["r_fan"] + gp["wall"] * 0.4
            flange = duct_mod.make_mount_flange(
                inner, gp["r_fan"] + gp["wall"] + fw, fz, ft,
                s.duct.mount_bolt_count, s.duct.mount_bolt_diameter * gp["scale"])
            try:
                self.duct = self.duct.fuse(flange)
                if verbose:
                    print("[edf] kołnierz montażowy dodany")
            except Exception:
                pass

        # --- kadłub centralny ---
        cb = s.center_body
        has_spinner = bool(s.hub.spinner)
        tail_len = cb.tail_length * gp["scale"] if cb.tail_length > 0 else cb.auto_tail_frac * gp["r_cb"]
        cyl_end = gp["z_stator"] + gp["chord"] * 0.6
        self.center_body = duct_mod.make_center_body(
            radius=gp["r_cb"], z_front=-gp["hub_L"] * 0.5, cyl_end=cyl_end,
            tail_tip=cyl_end + tail_len, tail_shape=cb.tail_shape,
            motor_bore=cb.motor_bore * gp["scale"],
            nose_tip=(None if has_spinner else -gp["hub_L"] * 0.5
                      - (cb.nose_length * gp["scale"] if cb.nose_length > 0
                         else cb.auto_nose_frac * gp["r_cb"])),
            nose_shape=("none" if has_spinner else cb.nose_shape),
        )
        if verbose:
            print("[edf] kadłub gotowy")

        # --- kierownice ---
        st = s.stator
        tc = float(as_distribution(st.thickness).evaluate(0.5))
        stagger = float(as_distribution(st.stagger).evaluate(0.5))
        vane = duct_mod.make_stator_vane(
            r_inner=gp["r_cb"], r_outer=gp["r_fan"], chord=gp["chord"],
            thickness_ratio=tc, stagger_deg=stagger, z_center=gp["z_stator"],
            airfoil=st.airfoil, lean_deg=st.lean,
            n_sections=st.n_sections, section_points=st.section_points,
            stack_fraction=st.stack_fraction,
        )
        self.vanes = duct_mod.make_stator_stage(vane, self.stator_count)
        if verbose:
            print(f"[edf] {self.stator_count} kierownic gotowych")

        # --- złożenie części nieruchomej ---
        stat_parts = [self.duct, self.center_body] + self.vanes
        if union_stationary:
            try:
                acc = self.duct
                for p in [self.center_body] + self.vanes:
                    acc = acc.fuse(p)
                try:
                    acc = acc.clean()
                except Exception:
                    pass
                self.stationary = acc
            except Exception:
                self.stationary = cq.Compound.makeCompound(stat_parts)
        else:
            self.stationary = cq.Compound.makeCompound(stat_parts)

        # --- pełny model: wirnik + część nieruchoma ---
        self.shape = cq.Compound.makeCompound([self.rotor, self.stationary])
        self._compute_stats(gp)
        if verbose:
            print("[edf] złożenie kompletne")
        return self

    # ------------------------------------------------------------------ #
    def _compute_stats(self, gp) -> None:
        s = self.spec
        st = self.stats
        R = gp["R"]
        st["fan_diameter_mm"] = 2 * R
        st["duct_inner_diameter_mm"] = 2 * gp["r_fan"]
        st["tip_clearance_mm"] = gp["tip_cl"]
        st["tip_clearance_pct"] = 100.0 * gp["tip_cl"] / R
        st["exit_diameter_mm"] = 2 * self.r_exit_mm
        a_fan = math.pi * (gp["r_fan"] ** 2 - gp["r_cb"] ** 2)
        a_exit = math.pi * self.r_exit_mm ** 2
        st["fan_annulus_area_mm2"] = a_fan
        st["exit_area_mm2"] = a_exit
        st["exit_area_ratio"] = a_exit / a_fan if a_fan > 0 else 0.0
        st["rotor_blades"] = s.num_blades
        st["stator_vanes"] = self.stator_count
        try:
            st["volume_cm3"] = self.shape.Volume() / 1000.0
        except Exception:
            pass

    def is_valid(self) -> bool:
        try:
            return bool(self.shape is not None and self.shape.isValid())
        except Exception:
            return self.shape is not None

    # ------------------------------------------------------------------ #
    def export_step(self, path: str) -> str:
        import cadquery as cq

        if self.shape is None:
            self.build()
        cq.exporters.export(self.shape, path, exportType="STEP")
        return path

    def export_stl(self, path: str, tolerance: float = 0.05, angular: float = 0.25) -> str:
        import cadquery as cq

        if self.shape is None:
            self.build()
        cq.exporters.export(self.shape, path, exportType="STL",
                            tolerance=tolerance, angularTolerance=angular)
        return path

    def export(self, path: str, fmt: str = "auto") -> List[str]:
        if self.shape is None:
            self.build()
        base, ext = os.path.splitext(path)
        if fmt.lower() == "both":
            return [geometry.export_shape(self.shape, base + ".step"),
                    geometry.export_shape(self.shape, base + ".stl")]
        return [geometry.export_shape(self.shape, path, fmt=fmt)]

    def report(self) -> str:
        from .report import edf_report

        return edf_report(self)
