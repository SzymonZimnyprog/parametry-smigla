"""Testy silnika doboru liczby łopat."""

import pytest

from propgen.selector import resolve_application, select_blade_count


def test_aircraft_typical_two_or_three():
    r = select_blade_count("aircraft", power_kw=110, rpm=2700, diameter_m=1.9,
                           forward_speed_ms=60)
    assert r.recommended in (2, 3)


def test_high_power_needs_more_blades():
    r = select_blade_count("turboprop", power_kw=1500, rpm=1200, diameter_m=3.0,
                           forward_speed_ms=120)
    assert r.recommended >= 4


def test_drone_two_blades():
    r = select_blade_count("uav", power_kw=0.5, rpm=8000, diameter_m=0.30)
    assert r.recommended in (2, 3)


def test_marine_three_or_four():
    r = select_blade_count("marine", power_kw=37, rpm=2500, diameter_m=0.33,
                           forward_speed_ms=8)
    assert r.recommended in (3, 4)


def test_wind_standard_three():
    r = select_blade_count("wind", tsr=7.0)
    assert r.recommended == 3


def test_wind_low_tsr_many_blades():
    r = select_blade_count("wind", tsr=1.5)
    assert r.recommended >= 5


def test_priority_quiet_increases_blades():
    base = select_blade_count("marine", power_kw=37, rpm=2500, diameter_m=0.33,
                              priority="balanced").recommended
    quiet = select_blade_count("marine", power_kw=37, rpm=2500, diameter_m=0.33,
                               priority="quiet").recommended
    assert quiet >= base


def test_priority_efficiency_not_more_than_balanced():
    eff = select_blade_count("aircraft", power_kw=110, rpm=2700, diameter_m=1.9,
                             priority="efficiency").recommended
    bal = select_blade_count("aircraft", power_kw=110, rpm=2700, diameter_m=1.9,
                             priority="balanced").recommended
    assert eff <= bal + 1


def test_diameter_auto_sizing():
    r = select_blade_count("aircraft", power_kw=75, rpm=2700)
    assert r.sized_diameter
    assert r.diameter_m > 0


def test_cavitation_warning_marine():
    r = select_blade_count("marine", power_kw=80, rpm=4000, diameter_m=0.30)
    assert any("kawitac" in w.lower() for w in r.warnings)


def test_tip_mach_warning():
    r = select_blade_count("aircraft", power_kw=100, rpm=6000, diameter_m=2.0)
    assert any("Mach" in w or "Ma " in w for w in r.warnings)


def test_result_table_renders():
    r = select_blade_count("aircraft", power_kw=110, rpm=2700, diameter_m=1.9)
    assert "C_P/B" in r.table()
    assert str(r.recommended) in r.summary()


def test_aliases():
    assert resolve_application("drone").key == "uav"
    assert resolve_application("boat").key == "marine"
    assert resolve_application("wiatrak").key == "wind"


def test_blade_range_override():
    r = select_blade_count("generic", power_kw=50, rpm=3000, diameter_m=1.0,
                           blade_min=2, blade_max=4)
    assert all(2 <= c.blades <= 4 for c in r.candidates)
