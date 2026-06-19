"""Testy geometrii i eksportu (wymagają cadquery; oznaczone jako slow)."""

import os

import numpy as np
import pytest

from propgen import geometry
from propgen.parameters import PropellerSpec

cq_available = geometry._HAVE_CQ
pytestmark = pytest.mark.skipif(not cq_available, reason="brak cadquery")


def _small_spec(num_blades=2):
    return PropellerSpec.from_dict({
        "name": "test", "num_blades": num_blades, "units": "mm", "diameter": 200.0,
        "blade": {
            "airfoil": {"kind": "naca4", "code": "2412"},
            "chord": {"kind": "spline", "points": [[0, 14], [0.5, 24], [1.0, 6]]},
            "pitch": {"mode": "geometric", "pitch": 120.0},
            "thickness": {"kind": "linear", "root": 0.14, "tip": 0.08},
            "n_sections": 10, "section_points": 60,
        },
        "hub": {"diameter": 36, "length": 20, "bore_diameter": 6},
    })


# ---- testy jednostkowe nie wymagające budowy pełnej bryły ----
def test_resample_loop_count():
    coords = np.column_stack([np.cos(np.linspace(0, 2 * np.pi, 50)),
                              np.sin(np.linspace(0, 2 * np.pi, 50))])
    out = geometry.resample_loop(coords, 80)
    assert out.shape == (80, 2)


def test_place_section_radius():
    coords = np.array([[0.0, 0.0], [0.5, 0.1], [1.0, 0.0]])
    pts = geometry.place_section(coords, radius=50.0, chord=20.0, beta=0.3)
    assert np.allclose(pts[:, 1], 50.0)  # wszystkie na promieniu Y=50


def test_place_section_hand_mirror():
    coords = np.array([[0.0, 0.0], [1.0, 0.0]])
    r = geometry.place_section(coords, 10, 10, 0.2, hand_sign=1.0)
    l = geometry.place_section(coords, 10, 10, 0.2, hand_sign=-1.0)
    assert np.allclose(r[:, 0], -l[:, 0])


@pytest.mark.slow
def test_build_two_blade_valid():
    from propgen.propeller import Propeller

    prop = Propeller(_small_spec(2)).build()
    assert prop.is_valid()
    assert prop.stats["volume_cm3"] > 0


@pytest.mark.slow
def test_export_step(tmp_path):
    from propgen.propeller import Propeller

    prop = Propeller(_small_spec(2)).build()
    out = tmp_path / "p.step"
    prop.export_step(str(out))
    assert out.exists() and out.stat().st_size > 1000


@pytest.mark.slow
def test_export_stl(tmp_path):
    from propgen.propeller import Propeller

    prop = Propeller(_small_spec(2)).build()
    out = tmp_path / "p.stl"
    prop.export_stl(str(out))
    assert out.exists() and out.stat().st_size > 1000


@pytest.mark.slow
def test_left_hand_builds():
    from propgen.propeller import Propeller

    spec = _small_spec(2)
    spec.hand = "left"
    prop = Propeller(spec).build()
    assert prop.is_valid()


@pytest.mark.slow
@pytest.mark.parametrize("fmt", ["3mf", "amf", "brep", "vrml"])
def test_export_extra_formats(tmp_path, fmt):
    from propgen.propeller import Propeller

    prop = Propeller(_small_spec(2)).build()
    out = tmp_path / f"p.{fmt}"
    prop.export(str(out), fmt=fmt)
    assert out.exists() and out.stat().st_size > 100


def test_export_formats_map():
    assert "step" in geometry.EXPORT_FORMATS
    assert "3mf" in geometry.EXPORT_FORMATS
    assert geometry.EXPORT_FORMATS["3mf"] == "3MF"
