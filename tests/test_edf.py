"""Testy doboru kierownic, aerodynamiki kanałowej i geometrii EDF."""

import math

import pytest

from propgen import aero, geometry
from propgen.parameters import PropellerSpec
from propgen.selector import select_stator_count


# ----------------------- dobór kierownic (Tyler–Sofrin) ----------------------- #
def test_stator_avoids_equal_count():
    r = select_stator_count(5, tip_mach=0.7)
    assert r.recommended != 5


def test_stator_coprime_preferred():
    r = select_stator_count(6, tip_mach=0.7)
    # gcd(6, V) == 1 dla rekomendacji
    assert math.gcd(6, r.recommended) == 1


def test_stator_count_in_range():
    r = select_stator_count(4, tip_mach=0.7)
    assert 3 <= r.recommended <= 12


def test_stator_quiet_not_fewer_than_balanced():
    bal = select_stator_count(5, tip_mach=0.8, priority="balanced").recommended
    quiet = select_stator_count(5, tip_mach=0.8, priority="quiet").recommended
    assert quiet >= bal


def test_stator_table_renders():
    r = select_stator_count(7, tip_mach=0.7)
    assert "mod BPF" in r.table()


# ----------------------- aerodynamika kanałowa ----------------------- #
def test_edf_exit_velocity_positive():
    f = aero.air_isa()
    v = aero.edf_exit_velocity(2500.0, 0.0029, f)
    assert v > 0


def test_edf_static_thrust_consistency():
    f = aero.air_isa()
    A_e = 0.0029
    v = aero.edf_exit_velocity(2500.0, A_e, f)
    T = aero.edf_static_thrust(2500.0, A_e, f)
    assert abs(T - f.density * A_e * v ** 2) < 1e-6


def test_duct_augmentation_above_one():
    # dla typowej dyszy (A_e bliskie polu tarczy) zysk > 1
    aug = aero.duct_thrust_augmentation(0.0029, 0.0038)
    assert aug > 1.0


def test_analyse_edf_report():
    rep = aero.analyse_edf(2500.0, 0.0029, 0.0038, rpm=33000, fan_diameter_m=0.07)
    assert rep.static_thrust > 0
    assert rep.exit_velocity > 0
    assert not math.isnan(rep.tip_mach)


# ----------------------- geometria EDF (slow) ----------------------- #
cq_available = geometry._HAVE_CQ
slow = pytest.mark.skipif(not cq_available, reason="brak cadquery")


def _edf_spec():
    return PropellerSpec.from_dict({
        "name": "edf_t", "num_blades": 5, "units": "mm", "diameter": 70.0,
        "blade": {"airfoil": {"kind": "naca4", "code": "0010"},
                  "chord": {"kind": "spline", "points": [[0, 9], [0.5, 14], [1, 8]]},
                  "pitch": {"mode": "geometric", "pitch": 95.0},
                  "thickness": {"kind": "linear", "root": 0.10, "tip": 0.05},
                  "n_sections": 8, "section_points": 50, "tip_chord_frac": 0.85},
        "hub": {"diameter": 28, "length": 20, "spinner": True, "spinner_height": 18},
        "duct": {"exit_area_ratio": 0.86},
        "stator": {"count": 0, "stagger": 22},
        "center_body": {"tail_shape": "ogive", "motor_bore": 6},
        "meta": {"application": "ducted", "power_kw": 2.5, "rpm": 33000},
    })


def test_spec_is_edf():
    assert _edf_spec().is_edf()


@slow
@pytest.mark.slow
def test_edf_builds_valid():
    from propgen.edf import EDF

    edf = EDF(_edf_spec()).build()
    assert edf.is_valid()
    assert edf.stator_count >= 3
    assert edf.stator_count != edf.spec.num_blades
    assert edf.stats["volume_cm3"] > 0


@slow
@pytest.mark.slow
def test_edf_export_step(tmp_path):
    from propgen.edf import EDF

    out = tmp_path / "edf.step"
    EDF(_edf_spec()).build().export_step(str(out))
    assert out.exists() and out.stat().st_size > 5000


@slow
@pytest.mark.slow
def test_edf_forced_stator_count():
    from propgen.edf import EDF

    spec = _edf_spec()
    spec.stator.count = 8
    edf = EDF(spec).build()
    assert edf.stator_count == 8


@slow
@pytest.mark.slow
def test_edf_mount_flange_builds():
    from propgen.edf import EDF

    spec = _edf_spec()
    spec.duct.mount_flange = True
    spec.duct.mount_bolt_count = 6
    spec.duct.mount_bolt_diameter = 4
    spec.duct.flange_width = 8
    edf = EDF(spec).build()
    assert edf.is_valid()
