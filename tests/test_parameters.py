"""Testy modelu danych i serializacji."""

import pytest

from propgen.parameters import (
    AirfoilSpec,
    BladeSpec,
    HubSpec,
    PropellerSpec,
    unit_scale_mm,
)


def test_unit_scale():
    assert unit_scale_mm("mm") == 1.0
    assert unit_scale_mm("in") == 25.4
    assert unit_scale_mm("m") == 1000.0


def test_radius_and_units():
    spec = PropellerSpec(diameter=10.0, units="in")
    assert abs(spec.diameter_mm - 254.0) < 1e-6
    assert abs(spec.radius_mm - 127.0) < 1e-6


def test_auto_hub_dimensions():
    spec = PropellerSpec(diameter=254.0, units="mm")
    assert spec.hub_diameter_mm() > 0
    assert spec.hub_length_mm() > 0


def test_validation_catches_errors():
    spec = PropellerSpec(diameter=-5.0, num_blades=0)
    issues = spec.validate()
    assert any("diameter" in i for i in issues)
    assert any("num_blades" in i for i in issues)


def test_validation_ok():
    spec = PropellerSpec.from_dict({
        "name": "t", "num_blades": 2, "diameter": 254.0, "units": "mm",
        "hub": {"diameter": 40, "length": 20, "bore_diameter": 6},
    })
    assert spec.validate() == []


def test_yaml_roundtrip(tmp_path):
    spec = PropellerSpec.from_dict({
        "name": "rt", "num_blades": 3, "diameter": 300.0, "units": "mm",
        "blade": {"airfoil": {"kind": "clark_y"},
                  "pitch": {"mode": "geometric", "pitch": 150.0},
                  "chord": {"kind": "spline", "points": [[0, 20], [1, 5]]}},
        "hub": {"diameter": 50, "length": 25, "bore_diameter": 8},
    })
    p = tmp_path / "spec.yaml"
    spec.save(str(p))
    loaded = PropellerSpec.load(str(p))
    assert loaded.num_blades == 3
    assert loaded.diameter == 300.0
    assert loaded.blade.airfoil.kind == "clark_y"


def test_json_roundtrip(tmp_path):
    spec = PropellerSpec(name="j", num_blades=4, diameter=200.0)
    p = tmp_path / "spec.json"
    spec.save(str(p))
    loaded = PropellerSpec.load(str(p))
    assert loaded.num_blades == 4


def test_airfoil_spec_from_string():
    a = AirfoilSpec.from_dict("naca2412")
    assert a.kind == "naca4"
    assert a.code == "2412"
    a5 = AirfoilSpec.from_dict("naca23012")
    assert a5.kind == "naca5"
