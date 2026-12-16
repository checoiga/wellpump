from pathlib import Path

import pytest

from wellpump.catalogs import column, fdrive, kor, pv_modules, trust
from wellpump.pumping import solar, well

EXAMPLE = Path(__file__).resolve().parent.parent / "examples" / "pumping" / "well_solar_catalog.toml"


def test_kor_catalog_size_and_digitized_curves_match_the_tables():
    ms = kor.models()
    assert len(ms) == 249
    m = kor.find("KOR6 R100-8")
    assert (m.hp, m.bhp_max, m.head_low_m, m.head_high_m, m.head_bep_m) == (10, 10.23, 65, 125, 97)
    checked = 0
    for m in ms:
        lo, hi = m.points[1][0], m.points[-1][0]
        for q, h in ((m.q_min_lpm, m.head_high_m), (m.q_bep_lpm, m.head_bep_m), (m.q_max_lpm, m.head_low_m)):
            if lo - 1 <= q <= hi + 1:
                assert m.head_m(q) == pytest.approx(h, abs=6.5), (m.code, q)
                checked += 1
        heads = [p for _, p in m.points]
        assert heads == sorted(heads, reverse=True)
        assert m.shutoff_m >= m.head_high_m - 6.5
        assert 0.45 <= m.efficiency <= 0.86
    assert checked > 500


def test_series_efficiency_curve():
    m = kor.find("KOR6 R100-8")
    assert m.efficiency == pytest.approx(0.738, abs=0.01)  # top of the published curve
    assert m.efficiency_at(0) == 0
    assert m.efficiency_at(300) == pytest.approx(0.73, abs=0.02)


def test_kor_fractional_horsepower_and_datasheet_fix():
    assert kor.find("KOR07 R03-6").hp == pytest.approx(0.33)
    assert kor.find("KOR1.2 R07-7").hp == 0.75
    assert kor.find("KOR70 R2000-5-2").hp == 200


def test_kor_select_respects_range_and_head():
    for m in kor.select(100, 45):
        assert m.q_min_lpm <= 100 <= m.q_max_lpm and m.head_m(100) >= 45
    assert all(m.diameter_in <= 4 for m in kor.select(300, 60, max_diameter_in=4))
    hps = [m.hp for m in kor.select(100, 45)]
    assert hps == sorted(hps)


def test_trust_motor_for_pump():
    m = trust.for_pump(3, 230)
    assert m.code == "MSAT4 33230" and m.amps_sf == 10.6
    assert trust.for_pump(10, 460).diameter_in == 6
    assert trust.for_pump(40, 230) is None  # 40 HP only at 460 V
    assert trust.for_pump(5, 230).cooling_velocity_m_s == 0.08


def test_fdrive_selection_follows_the_datasheet_example():
    # Datasheet example: a 12 A motor at 3×230 V × 1.05 = 12.6 A → F-DRIVESOLAR 2415, not the 212
    assert fdrive.select(12, 230).code == "F-DRIVESOLAR 2415"
    d = fdrive.select(10.6, 230)
    assert d.code == "F-DRIVESOLAR 212" and d.dc_max_v == 650
    assert d.full_speed_vmp_v == pytest.approx(315.1)
    assert fdrive.select(15.9, 460).full_speed_vmp_v == pytest.approx(630.2)
    assert fdrive.select(500, 460) is None


def test_column_pipe():
    c = column.select(120, 60)
    assert c.code == 'TUBOA150 2"' and c.id_mm == pytest.approx(59.8 - 2 * 3.8)
    assert column.select(120, 200).series == 250
    with pytest.raises(ValueError):
        column.select(120, 300)


def test_module_noct_matches_its_datasheet():
    kw = pv_modules.module_kwargs("connera-630bfc")
    m = solar.PVModule(**kw)
    # Published NOCT power 477 W (800 W/m², 20 °C air)
    assert m.power_at(800, 20) == pytest.approx(477, rel=0.01)


def test_catalog_example_end_to_end():
    s = well.load(EXAMPLE)
    assert s.column_pipe is not None and s.pump_candidates
    assert all(c.name.startswith("Altamira KOR") for c, _, _ in s.pump_candidates)
    best = well.recommend(s)
    assert best is not None and best.flow_lpm >= s.design_flow_lpm
    r = well.solar_result(s)
    b = r.best
    assert b.drive.name.startswith("F-DRIVESOLAR")
    hot_vmp = b.strings.series * r.module.voltage(r.module.vmp_v, r.site.hot_cell_c)
    cold_voc = b.strings.series * r.module.voltage(r.module.voc_v, r.site.coldest_morning_c)
    assert hot_vmp >= b.drive.mppt_min_v and cold_voc <= b.drive.max_dc_v
    assert b.worst.volume_m3 >= r.design.daily_volume_m3
