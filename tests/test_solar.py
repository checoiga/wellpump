import math
from pathlib import Path

import pytest

from wellpump import cli
from wellpump.hydraulics import pumps
from wellpump.pumping import solar, well

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "pumping" / "well_solar_off_grid.toml"


def test_declination_and_day_length():
    # Equinox: no declination, 12 h everywhere; solstices at 25° N: 13.5 h and 10.5 h
    assert solar.declination_deg(81) == pytest.approx(0.0, abs=0.5)
    assert solar.day_length_h(25, 81) == pytest.approx(12.0, abs=0.05)
    assert solar.day_length_h(25, 172) == pytest.approx(13.6, abs=0.1)
    assert solar.day_length_h(25, 355) == pytest.approx(10.4, abs=0.1)
    assert solar.day_length_h(0, 172) == pytest.approx(12.0, abs=1e-6)


def test_irradiance_profile_integrates_to_the_daily_total():
    prof = solar.irradiance_profile(6.0, 12.0)
    dt = 12.0 / len(prof)
    assert sum(g for _, g in prof) * dt / 1000 == pytest.approx(6.0, rel=1e-3)
    # Peak π·H/(2L) = 785 W/m² at solar noon
    assert max(g for _, g in prof) == pytest.approx(math.pi * 6000 / 24, rel=1e-3)


def test_module_temperature_derating():
    m = solar.PVModule()
    assert m.power_at(1000, 25 - 31.25) == pytest.approx(550, rel=1e-6)  # cell at 25 °C
    # Cell 31.25 K above air at 1000 W/m²; at 30 °C air the cell is 61.25 °C
    assert m.power_at(1000, 30) == pytest.approx(550 * (1 - 0.0035 * 36.25), rel=1e-6)
    assert m.power_at(0, 30) == 0


def test_string_length_respects_the_voltage_window():
    m, d = solar.PVModule(), solar.Drive(mppt_min_v=150, mppt_max_v=400, max_dc_v=450)
    site = solar.SolarSite(25, [6.0], coldest_morning_c=-2)
    ns = solar.string_length(m, d, site)
    assert ns == 5
    assert ns * m.voltage(m.vmp_v, site.hot_cell_c) >= d.mppt_min_v
    assert ns * m.voltage(m.voc_v, site.coldest_morning_c) <= d.max_dc_v
    # A drive whose window is too narrow for any string
    assert solar.string_length(m, solar.Drive(mppt_min_v=150, mppt_max_v=160, max_dc_v=170), site) is None


def test_affinity_operating_point_and_power_rise_with_speed():
    s = well.load(EXAMPLE)
    curve, eff, _ = s.pump_candidates[1]
    q1, h1 = solar.operating_point_at_speed(s, curve, 1.0)
    assert (q1, h1) == pytest.approx(well.operating_point(s, curve), rel=1e-3)
    q8, _ = solar.operating_point_at_speed(s, curve, 0.8)
    assert 0 < q8 < q1
    powers = [solar.electrical_kw(s, curve, eff, x) for x in (0.75, 0.85, 0.95, 1.0)]
    assert powers == sorted(powers)
    # Below the shut-off speed the pump cannot lift the water
    s0 = solar.shutoff_speed(s, curve)
    assert solar.operating_point_at_speed(s, curve, s0 * 0.98)[0] == 0


def test_pump_flow_follows_the_available_power():
    s = well.load(EXAMPLE)
    curve, eff, _ = s.pump_candidates[0]
    p = solar.PumpAtSpeed(s, curve, eff, solar.Drive())
    assert p.flow_for(p.start_kw * 0.9) == (0.0, 0.0)
    q_half, s_half = p.flow_for((p.start_kw + p.full_kw) / 2)
    q_full, s_full = p.flow_for(p.full_kw * 2)  # extra sun is clipped
    assert 0 < q_half < q_full and s_full == 1.0
    assert q_full == pytest.approx(solar.operating_point_at_speed(s, curve, 1.0)[0], rel=1e-3)


def test_example_sizing():
    s = well.load(EXAMPLE)
    r = well.solar_result(s)
    b = r.best
    assert b is not None
    assert b.worst.month == "Dec"  # least sun in this made-up site
    assert b.worst.volume_m3 >= r.design.daily_volume_m3
    # One string less would not be enough
    fewer = solar.Strings(b.strings.series, b.strings.parallel - 1)
    pump = solar.PumpAtSpeed(s, *next((c, e) for c, e, hp in s.pump_candidates if c.name == b.pump_name), r.drive)
    if fewer.parallel:
        worst = min(solar.simulate_day(pump, r.module, fewer, r.site, r.design, m).volume_m3 for m in range(12))
        assert worst < r.design.daily_volume_m3
    # Every month at least the worst one, and never more than full speed all day long
    for m in b.months:
        assert m.volume_m3 >= b.worst.volume_m3
        assert m.volume_m3 <= m.peak_flow_lpm * 0.06 * m.day_length_h + 1e-9
    # Tank: the day-to-night shift plus one day of autonomy
    assert r.tank_m3 == pytest.approx(r.shift_m3 + r.design.daily_volume_m3)
    assert 0 < r.shift_m3 < r.design.daily_volume_m3


def test_storage_when_use_matches_pumping_hours_is_small():
    s = well.load(EXAMPLE)
    r = well.solar_result(s)
    day = r.best.worst
    sunrise = 12 - day.day_length_h / 2
    same = solar.SolarDesign(r.design.daily_volume_m3, use_start_h=sunrise, use_end_h=24 - sunrise, autonomy_days=0)
    night = solar.SolarDesign(r.design.daily_volume_m3, use_start_h=0.0, use_end_h=24.0, autonomy_days=0)
    assert solar.storage_m3(day, same)[0] < solar.storage_m3(day, night)[0]


def test_bad_inputs():
    with pytest.raises(ValueError):
        solar.SolarSite(25, [5.0, 6.0])
    cfg = {"site": {"latitude_deg": 25, "daily_irradiation_kwh_m2": "5, 6, 7"}, "design": {"daily_volume_m3": 10}}
    with pytest.raises(ValueError):
        solar.from_dict(cfg)
    one = {"site": {"latitude_deg": 25, "daily_irradiation_kwh_m2": "5.5"}, "design": {"daily_volume_m3": 10}}
    assert solar.from_dict(one)[2].daily_irradiation_kwh_m2 == [5.5]


def test_cli(capsys):
    assert cli.main(["well", "report", str(EXAMPLE)]) == 0
    assert "Solar pumping" in capsys.readouterr().out
    assert cli.main(["solar", "day", str(EXAMPLE), "--month", "6"]) == 0
    assert "mean day of Jun" in capsys.readouterr().out
