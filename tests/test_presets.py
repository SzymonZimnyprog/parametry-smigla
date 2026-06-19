"""Testy gotowych rozwiązań (presetów)."""

import pytest

from propgen import presets
from propgen.parameters import PropellerSpec


@pytest.mark.parametrize("name", presets.list_presets())
def test_build_spec_valid(name):
    spec = presets.build_spec(name)
    assert isinstance(spec, PropellerSpec)
    # brak błędów krytycznych
    crit = [i for i in spec.validate() if "musi" in i or "niemożliwa" in i]
    assert crit == [], f"{name}: {crit}"


@pytest.mark.parametrize("name", presets.list_presets())
def test_recommend_runs(name):
    res = presets.recommend_blades(name)
    assert res.recommended >= 1


def test_aliases():
    assert presets.get_preset_dict("5045")["name"] == "drone_5045"
    assert presets.get_preset_dict("marine")["name"] == "marine_outboard"


def test_overrides_merge():
    spec = presets.build_spec("drone_5045", blades=3, diameter=6.0)
    assert spec.num_blades == 3
    assert spec.diameter == 6.0
    # zachowanie zagnieżdżonych wartości
    assert spec.blade.airfoil.kind == "clark_y"


def test_auto_blades():
    spec = presets.build_spec("marine_outboard", auto_blades=True, priority="quiet")
    assert spec.num_blades >= 3
    assert "blade_selection" in spec.meta


def test_unknown_preset():
    with pytest.raises(KeyError):
        presets.build_spec("nieistnieje")
