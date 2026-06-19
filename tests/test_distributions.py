"""Testy rozkładów wzdłuż promienia."""

import math

import numpy as np
import pytest

from propgen import distributions as d


def test_constant():
    f = d.constant(3.0)
    assert float(f.evaluate(0.0)) == 3.0
    assert float(f.evaluate(1.0)) == 3.0


def test_linear():
    f = d.linear(10.0, 2.0)
    assert abs(float(f.evaluate(0.0)) - 10.0) < 1e-9
    assert abs(float(f.evaluate(1.0)) - 2.0) < 1e-9
    assert abs(float(f.evaluate(0.5)) - 6.0) < 1e-9


def test_polynomial():
    f = d.Distribution("polynomial", coeffs=[1.0, 2.0, 3.0])  # 1+2s+3s^2
    assert abs(float(f.evaluate(1.0)) - 6.0) < 1e-9


def test_elliptical_nonneg_and_peak():
    f = d.elliptical_chord(50.0)
    vals = f.evaluate(np.linspace(0, 1, 50))
    assert vals.min() >= 0.0
    assert vals.max() <= 50.0 + 1e-6


def test_spline_through_points():
    pts = [(0.0, 10.0), (0.5, 40.0), (1.0, 5.0)]
    f = d.control_points(pts, smooth=True)
    assert abs(float(f.evaluate(0.0)) - 10.0) < 1.0
    assert abs(float(f.evaluate(1.0)) - 5.0) < 1.0


def test_clamp():
    f = d.Distribution("linear", root=-5, tip=5, clamp_min=0.0)
    assert float(f.evaluate(0.0)) == 0.0


def test_pitch_to_beta():
    # przy r = P/(2π) kąt powinien wynosić 45°
    P = 100.0
    r = P / (2 * math.pi)
    assert abs(math.degrees(d.pitch_to_beta(P, r)) - 45.0) < 1e-6


def test_pitch_model_geometric():
    pm = d.PitchModel(mode="geometric", pitch=114.3)
    b = pm.beta_at(30.0, 127.0, 10.0)
    assert 0 < math.degrees(b) < 90


def test_pitch_model_beta_dist():
    bd = d.Distribution("linear", root=30.0, tip=10.0)
    pm = d.PitchModel(mode="beta", beta_dist=bd)
    b_root = math.degrees(pm.beta_at(10.0, 110.0, 10.0))
    b_tip = math.degrees(pm.beta_at(110.0, 110.0, 10.0))
    assert abs(b_root - 30.0) < 1e-6
    assert abs(b_tip - 10.0) < 1e-6


def test_from_dict_roundtrip():
    f = d.Distribution("spline", points=[(0, 1), (1, 2)])
    f2 = d.Distribution.from_dict(f.to_dict())
    assert f2.kind == "spline"
