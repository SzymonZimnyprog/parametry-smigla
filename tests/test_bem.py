"""Testy analizy BEM i modelu polar (niezależne od CadQuery)."""

import math

import pytest

from propgen import presets
from propgen.bem import BladeElementModel, Polar, polar_for_airfoil


# ----------------------------- polar ----------------------------- #
def test_polar_lift_slope():
    p = Polar(cl_alpha=5.9, alpha0=0.0, cl_max=1.4)
    assert p.cl(math.radians(5)) > p.cl(math.radians(0))


def test_polar_stall_saturation():
    p = Polar(cl_alpha=5.9, alpha0=0.0, cl_max=1.4)
    cl_high = p.cl(math.radians(30))
    assert cl_high <= 1.4 + 1e-6


def test_polar_drag_min_near_clopt():
    p = Polar(cd0=0.01, cd2=0.02, cl_opt=0.4, alpha0=0.0, cl_alpha=5.9)
    a_opt = 0.4 / 5.9
    cd_opt = p.cd(a_opt)
    assert p.cd(a_opt + 0.2) > cd_opt
    assert cd_opt >= 0.01 - 1e-9


def test_polar_for_cambered_airfoil_negative_alpha0():
    pol = polar_for_airfoil("naca4412", thickness_ratio=0.12)
    assert pol.alpha0 < 0.0


# ----------------------------- BEM ----------------------------- #
def test_bem_builds_from_spec():
    spec = presets.build_spec("rc_aircraft_11x7")
    m = BladeElementModel(spec, n_stations=16)
    assert m.B == 2
    assert m.R > 0
    assert len(m.r) == len(m.chord) == len(m.beta)
    # kąt nastawienia maleje od nasady do końca
    assert m.beta[0] > m.beta[-1]


def test_bem_hover_positive_thrust():
    spec = presets.build_spec("rc_aircraft_11x7")
    m = BladeElementModel(spec, n_stations=16)
    pt = m.hover(rpm=10000)
    assert pt.thrust > 0
    assert pt.power > 0


def test_bem_sweep_ct_decreases_with_J():
    spec = presets.build_spec("rc_aircraft_11x7")
    m = BladeElementModel(spec, n_stations=16)
    curve = m.sweep(rpm=10000, j_max=1.0, n_points=9)
    # C_T przy małym J wyraźnie większe niż przy dużym J
    assert curve.points[1].ct > curve.points[-1].ct


def test_bem_peak_efficiency_reasonable():
    spec = presets.build_spec("ul_aircraft")
    m = BladeElementModel(spec, n_stations=18)
    curve = m.sweep(rpm=2700, j_max=1.2, n_points=11)
    be = curve.best_efficiency()
    assert be is not None
    assert 0.4 < be.efficiency < 0.92


def test_bem_static_efficiency_zero():
    spec = presets.build_spec("drone_5045")
    m = BladeElementModel(spec, n_stations=14)
    curve = m.sweep(rpm=20000, j_max=0.6, n_points=7)
    assert curve.points[0].J == 0.0
    assert curve.points[0].efficiency == 0.0


def test_bem_zero_thrust_crossing():
    # ciąg powinien zmienić znak powyżej pewnego J (przelot szybszy niż skok)
    spec = presets.build_spec("rc_aircraft_11x7")
    m = BladeElementModel(spec, n_stations=16)
    curve = m.sweep(rpm=10000, j_max=1.2, n_points=13)
    thrusts = [p.thrust for p in curve.points]
    assert thrusts[0] > 0 and min(thrusts) < 0
