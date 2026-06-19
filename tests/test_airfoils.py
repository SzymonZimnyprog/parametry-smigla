"""Testy profili lotniczych."""

import numpy as np
import pytest

from propgen import airfoils as af


def test_naca0012_thickness():
    a = af.NACA4.from_code("0012")
    c = a.section(120)
    assert abs(af._max_thickness(c) - 0.12) < 0.01
    # symetryczny: brak strzałki ugięcia
    cam = af._camber_line(c)
    assert abs(cam[:, 1].mean()) < 0.01


def test_naca_closed_loop():
    c = af.NACA4.from_code("2412").section(100)
    assert np.allclose(c[0], c[-1]), "kontur musi być zamknięty"
    assert c.shape[1] == 2


def test_naca_from_code_parsing():
    a = af.NACA4.from_code("4412")
    assert abs(a.m - 0.04) < 1e-9
    assert abs(a.p - 0.4) < 1e-9
    assert abs(a.t - 0.12) < 1e-9


def test_thickness_scaling():
    a = af.NACA4.from_code("2415")
    c = a.section(120, thickness_ratio=0.08)
    assert abs(af._max_thickness(c) - 0.08) < 0.012


def test_naca5():
    a = af.NACA5("23012")
    c = a.section(120)
    assert abs(af._max_thickness(c) - 0.12) < 0.015


def test_clark_y_loads():
    a = af.make_airfoil("clark_y")
    c = a.section(100)
    assert c.shape[0] > 50
    assert 0.08 < af._max_thickness(c) < 0.14


def test_make_airfoil_shortcuts():
    assert af.make_airfoil("naca2412").name.startswith("naca")
    assert af.make_airfoil({"kind": "flat", "t": 0.05}).base_thickness == 0.05
    assert isinstance(af.make_airfoil("clark_y"), af.Airfoil)


def test_dat_roundtrip(tmp_path):
    a = af.NACA4.from_code("2412")
    coords = a.section(80)
    p = tmp_path / "test.dat"
    with open(p, "w") as fh:
        fh.write("test\n")
        for x, y in coords:
            fh.write(f"{x:.6f} {y:.6f}\n")
    loaded = af.DatAirfoil(str(p))
    c2 = loaded.section(80)
    assert c2.shape[1] == 2
    assert abs(loaded.base_thickness - 0.12) < 0.02


def test_available_airfoils():
    names = af.available_airfoils()
    assert "clark_y" in names
