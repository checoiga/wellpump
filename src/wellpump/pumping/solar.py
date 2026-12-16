"""Solar well pumping, for sites without a grid connection.

    PV array ──DC──> solar pump drive (VFD with MPPT) ──AC──> submersible pump ──> tank

There is no battery: the tank is the storage. The drive follows the array's
maximum power point and runs the pump as fast as the sun allows, so the flow
changes through the day. The model, step by step over an average day of each
month:

1. **Sun.** The monthly mean daily irradiation on the array plane H (kWh/m²/day,
   from a solar atlas or a tool such as PVGIS or NASA POWER) is spread over the
   day length of that month at the site's latitude as a half-sine:

       G(t) = G_max · sin(π (t − sunrise) / L),   G_max = π·H / (2L)

   so the area under the curve is H. Day length comes from the solar
   declination on the month's representative day (Klein 1977):
   L = (2/15)·arccos(−tan φ · tan δ) hours.

2. **Array.** Each module gives P_stc · G/1000 · (1 + γ·(T_cell − 25)) with the
   cell temperature from the NOCT model, T_cell = T_air + (NOCT − 20)·G/800,
   less the system losses (dust, wiring, mismatch; 10 % by default) and the
   drive's efficiency.

3. **Pump at reduced speed.** For a speed ratio s the affinity laws scale the
   full-speed curve, H_s(Q) = s²·H(Q/s). The operating point is where H_s meets
   the well's system curve (static level, drawdown, elevation, friction).
   Shaft power at full speed is a straight line in the flow, from the rated
   point (60 % of the curve's last flow, at the efficiency you give) down to
   40 % of that power at shut-off, which is how radial pumps behave; at speed s
   it scales as s³·P(Q/s). A pump that barely lifts water therefore still
   draws real power, which is why it starts late in the morning.
   For catalog pumps the published efficiency curve is used instead,
   η_s(Q) = η₁(Q/s), never below the shut-off floor of the linear model.
   Electrical power = shaft power / (η_motor · η_drive).

4. **Balance.** At each step the drive picks the speed whose power equals what
   the array gives, capped at full speed (the extra sun is lost). Below a
   minimum speed (the drive's lowest frequency, or the speed whose shut-off
   head just reaches the static head) the pump stops.

5. **Sizing.** For every candidate pump the array grows one string at a time
   until the worst month delivers the daily volume asked for. The string
   length keeps the voltage inside the drive's MPPT window when the cells are
   hot and under its maximum DC voltage on a cold morning.

6. **Storage.** The tank holds the difference between the daytime pumping and
   the consumption hours, plus the cloudy days of autonomy asked for.

Limits: a mean day per month, not a weather series, so cloudy spells are
covered by the autonomy days and not simulated; constant pump efficiency under
the affinity laws (good near the best-efficiency point, optimistic far below
it); a flat array at a fixed tilt is implied by the irradiation you give.
"""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from wellpump.hydraulics import pumps
from wellpump.units import G, WATER_DENSITY

M_PER_BAR = 1.0 / 0.0979

# Representative day of each month (Klein 1977): its declination equals the
# monthly mean.
REPRESENTATIVE_DAYS = (17, 47, 75, 105, 135, 162, 198, 228, 258, 288, 318, 344)
MONTHS = ("Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec")
STEP_H = 0.1  # simulation step, hours


def declination_deg(day_of_year: int) -> float:
    """Cooper's formula."""
    return 23.45 * math.sin(math.radians(360.0 * (284 + day_of_year) / 365.0))


def day_length_h(latitude_deg: float, day_of_year: int) -> float:
    x = -math.tan(math.radians(latitude_deg)) * math.tan(math.radians(declination_deg(day_of_year)))
    x = max(-1.0, min(1.0, x))
    return 2.0 / 15.0 * math.degrees(math.acos(x))


def irradiance_profile(daily_kwh_m2: float, day_length: float, step_h: float = STEP_H) -> list[tuple[float, float]]:
    """(solar time h, irradiance W/m²) at the middle of each step from sunrise to sunset."""
    if daily_kwh_m2 <= 0 or day_length <= 0:
        return []
    g_max = math.pi * daily_kwh_m2 * 1000.0 / (2.0 * day_length)
    sunrise = 12.0 - day_length / 2.0
    n = max(1, round(day_length / step_h))
    dt = day_length / n
    out = []
    for i in range(n):
        t = sunrise + (i + 0.5) * dt
        out.append((t, g_max * math.sin(math.pi * (t - sunrise) / day_length)))
    return out


@dataclass
class PVModule:
    """A PV module from its datasheet. Defaults are a generic 550 W mono module."""

    name: str = "generic 550 W module"
    power_w: float = 550.0
    vmp_v: float = 41.9
    voc_v: float = 49.9
    gamma_pmax_per_c: float = -0.0035  # power temperature coefficient, 1/°C
    beta_voc_per_c: float = -0.0028  # voltage temperature coefficient, 1/°C
    noct_c: float = 45.0

    def cell_temp_c(self, irradiance_w_m2: float, air_temp_c: float) -> float:
        return air_temp_c + (self.noct_c - 20.0) * irradiance_w_m2 / 800.0

    def power_at(self, irradiance_w_m2: float, air_temp_c: float) -> float:
        tc = self.cell_temp_c(irradiance_w_m2, air_temp_c)
        return max(0.0, self.power_w * irradiance_w_m2 / 1000.0 * (1.0 + self.gamma_pmax_per_c * (tc - 25.0)))

    def voltage(self, v_stc: float, cell_temp_c: float) -> float:
        return v_stc * (1.0 + self.beta_voc_per_c * (cell_temp_c - 25.0))


@dataclass
class Drive:
    """Solar pump drive: a VFD with maximum power point tracking."""

    name: str = "solar pump drive"
    mppt_min_v: float = 150.0
    mppt_max_v: float = 400.0
    max_dc_v: float = 450.0
    efficiency: float = 0.96
    min_speed: float = 0.5  # lowest useful frequency ÷ rated (30 Hz of 60)


@dataclass
class Strings:
    series: int
    parallel: int

    @property
    def modules(self) -> int:
        return self.series * self.parallel


@dataclass
class SolarSite:
    latitude_deg: float
    daily_irradiation_kwh_m2: list[float]  # on the array plane, 12 months (or 1 for every month)
    air_temp_c: list[float] = field(default_factory=lambda: [25.0])  # daytime mean, 12 months or 1
    coldest_morning_c: float = 0.0  # for the open-circuit voltage check
    hot_cell_c: float = 70.0  # for the MPPT low-voltage check

    def __post_init__(self) -> None:
        if len(self.daily_irradiation_kwh_m2) not in (1, 12):
            raise ValueError("Give one irradiation value or twelve (one per month)")
        if len(self.air_temp_c) not in (1, 12):
            raise ValueError("Give one air temperature or twelve (one per month)")

    def month(self, i: int) -> tuple[float, float, float]:
        """(irradiation kWh/m²/day, air °C, day length h) of month i (0 = January)."""
        h = self.daily_irradiation_kwh_m2[i % len(self.daily_irradiation_kwh_m2)]
        t = self.air_temp_c[i % len(self.air_temp_c)]
        return h, t, day_length_h(self.latitude_deg, REPRESENTATIVE_DAYS[i])


@dataclass
class SolarDesign:
    daily_volume_m3: float  # needed every day, including the worst month
    system_losses: float = 0.10  # dust, wiring, mismatch
    autonomy_days: float = 1.0  # cloudy days the tank must cover
    use_start_h: float = 6.0  # consumption window (solar time)
    use_end_h: float = 22.0
    max_parallel_strings: int = 40


# ---- pump at variable speed ---------------------------------------------------


def _head_at_speed(curve: pumps.PumpCurve, s: float, q: float) -> float:
    return s * s * curve.pressure(q / s) * M_PER_BAR


def operating_point_at_speed(system, curve: pumps.PumpCurve, s: float) -> tuple[float, float]:
    """(flow L/min, head m) of the pump at speed ratio s against the well system."""
    if s <= 0:
        return 0.0, 0.0

    def balance(q: float) -> float:
        return _head_at_speed(curve, s, q) - system.tdh_m(q)

    if balance(0.0) <= 0:
        return 0.0, _head_at_speed(curve, s, 0.0)
    hi = s * curve.max_flow
    if balance(hi) > 0:
        return hi, system.tdh_m(hi)
    q = pumps._bisect(balance, 0.0, hi)
    return q, _head_at_speed(curve, s, q)


RATED_FLOW_FRACTION = 0.6  # rated point at 60 % of the curve's last flow
SHUTOFF_POWER_FRACTION = 0.4  # shaft power at zero flow ÷ rated shaft power


def shaft_kw_full_speed(curve: pumps.PumpCurve, pump_eff: float, q: float) -> float:
    """Shaft power at full speed: linear from shut-off to the rated point."""
    q_r = RATED_FLOW_FRACTION * curve.max_flow
    h_r = curve.pressure(q_r) * M_PER_BAR
    p_r = WATER_DENSITY * G * q_r / 60000.0 * h_r / 1000.0 / pump_eff
    p_z = SHUTOFF_POWER_FRACTION * p_r
    return p_z + (p_r - p_z) * q / q_r


def electrical_kw(system, curve: pumps.PumpCurve, pump_eff: float, s: float, drive_eff: float = 1.0) -> float:
    """Power the drive takes from the array with the pump at speed ratio s."""
    q, h = operating_point_at_speed(system, curve, s)
    model = getattr(system, "pump_models", {}).get(curve.name)
    if model is not None:
        # Published efficiency curve, moved along the affinity parabola: η_s(Q) = η₁(Q/s).
        # Near shut-off it keeps the shaft power at the linear model's floor.
        eta = model.efficiency_at(q / s)
        hyd = WATER_DENSITY * G * q / 60000.0 * h / 1000.0
        floor = s**3 * SHUTOFF_POWER_FRACTION * shaft_kw_full_speed(curve, model.efficiency, RATED_FLOW_FRACTION
                                                                    * curve.max_flow)
        shaft = max(hyd / eta if eta > 0.05 else 0.0, floor)
    else:
        shaft = s**3 * shaft_kw_full_speed(curve, pump_eff, q / s)
    return shaft / system.motor_efficiency / drive_eff


def shutoff_speed(system, curve: pumps.PumpCurve) -> float:
    """Speed whose shut-off head just equals the head at zero flow."""
    return math.sqrt(max(system.tdh_m(0.0), 0.0) / (curve.pressure(0.0) * M_PER_BAR))


@dataclass
class PumpAtSpeed:
    """Flow for a given DC power, tabulated once per pump (power rises with speed)."""

    system: object
    curve: pumps.PumpCurve
    pump_eff: float
    drive: Drive
    table: list[tuple[float, float, float]] = field(init=False)  # (dc kW, speed, flow L/min)

    def __post_init__(self) -> None:
        s0 = max(self.drive.min_speed, shutoff_speed(self.system, self.curve) * 1.01)
        self.table = []
        if s0 >= 1.0:
            return
        n = 60
        for i in range(n + 1):
            s = s0 + (1.0 - s0) * i / n
            q, _ = operating_point_at_speed(self.system, self.curve, s)
            p = electrical_kw(self.system, self.curve, self.pump_eff, s, self.drive.efficiency)
            self.table.append((p, s, q))

    @property
    def start_kw(self) -> float:
        return self.table[0][0] if self.table else math.inf

    @property
    def full_kw(self) -> float:
        return self.table[-1][0] if self.table else math.inf

    def flow_for(self, dc_kw: float) -> tuple[float, float]:
        """(flow L/min, speed) the drive reaches with dc_kw from the array."""
        t = self.table
        if not t or dc_kw < t[0][0]:
            return 0.0, 0.0
        if dc_kw >= t[-1][0]:
            return t[-1][2], 1.0
        for (p0, s0, q0), (p1, s1, q1) in zip(t, t[1:]):
            if p0 <= dc_kw <= p1:
                f = (dc_kw - p0) / (p1 - p0) if p1 > p0 else 0.0
                return q0 + f * (q1 - q0), s0 + f * (s1 - s0)
        return t[-1][2], 1.0


# ---- day simulation -----------------------------------------------------------


@dataclass
class Day:
    month: str
    irradiation: float
    day_length_h: float
    volume_m3: float
    pumping_hours: float
    full_speed_hours: float
    peak_flow_lpm: float
    array_kwh: float
    used_kwh: float
    hourly: list[tuple[float, float]]  # (solar time h, flow L/min)


def simulate_day(pump: PumpAtSpeed, module: PVModule, strings: Strings, site: SolarSite,
                 design: SolarDesign, month: int) -> Day:
    h, air, length = site.month(month)
    prof = irradiance_profile(h, length)
    dt = length / len(prof) if prof else 0.0
    vol = hours = full = peak = arr = used = 0.0
    hourly = []
    for t, g in prof:
        dc = strings.modules * module.power_at(g, air) * (1.0 - design.system_losses) / 1000.0
        q, s = pump.flow_for(dc)
        arr += dc * dt
        if q > 0:
            vol += q * 60.0 * dt / 1000.0
            hours += dt
            used += min(dc, pump.full_kw) * dt
            if s >= 0.999:
                full += dt
        peak = max(peak, q)
        hourly.append((t, q))
    return Day(MONTHS[month], h, length, vol, hours, full, peak, arr, used, hourly)


def string_length(module: PVModule, drive: Drive, site: SolarSite) -> int | None:
    """Fewest modules in series that keep the hot Vmp above the MPPT minimum,
    if that string stays below the MPPT maximum at 25 °C and below the drive's
    maximum DC voltage on a cold morning."""
    v_hot = module.voltage(module.vmp_v, site.hot_cell_c)
    v_cold = module.voltage(module.voc_v, site.coldest_morning_c)
    ns = max(1, math.ceil(drive.mppt_min_v / v_hot))
    if ns * module.vmp_v > drive.mppt_max_v or ns * v_cold > drive.max_dc_v:
        return None
    return ns


@dataclass
class SolarOption:
    pump_name: str
    motor_hp: float
    strings: Strings | None
    worst: Day | None
    months: list[Day]
    full_speed_kw: float
    note: str = ""
    drive: "Drive | None" = None
    motor_name: str = ""

    @property
    def modules(self) -> int:
        return 0 if self.strings is None else self.strings.modules


def size_for_pump(system, curve, eff, hp, module, drive, site, design) -> SolarOption:
    ns = string_length(module, drive, site)
    pump = PumpAtSpeed(system, curve, eff, drive)
    if ns is None:
        return SolarOption(curve.name, hp, None, None, [], pump.full_kw,
                           "no string length fits the drive's voltage window")
    if not pump.table:
        return SolarOption(curve.name, hp, None, None, [], pump.full_kw,
                           "the pump cannot lift the water even at full speed")
    for npar in range(1, design.max_parallel_strings + 1):
        st = Strings(ns, npar)
        days = [simulate_day(pump, module, st, site, design, m) for m in range(12)]
        worst = min(days, key=lambda d: d.volume_m3)
        if worst.volume_m3 >= design.daily_volume_m3:
            return SolarOption(curve.name, hp, st, worst, days, pump.full_kw)
        if worst.full_speed_hours > 0.6 * worst.pumping_hours and npar > 1:
            # The pump already runs flat out most of the day: more panels only clip.
            return SolarOption(curve.name, hp, None, worst, days, pump.full_kw,
                               f"too small: {worst.volume_m3:.1f} m³/day in {worst.month} at full speed")
    return SolarOption(curve.name, hp, None, None, [], pump.full_kw,
                       f"needs more than {design.max_parallel_strings} strings")


def storage_m3(day: Day, design: SolarDesign) -> tuple[float, float]:
    """(day-to-night storage, total tank with autonomy), with the pumping
    scaled to equal the daily need and use spread over the consumption window."""
    need = design.daily_volume_m3
    if day.volume_m3 <= 0:
        return math.inf, math.inf
    scale = need / day.volume_m3
    use_rate = need / (design.use_end_h - design.use_start_h)  # m³/h
    sunrise = 12.0 - day.day_length_h / 2.0
    dt_sun = day.day_length_h / len(day.hourly)

    def inflow(t: float) -> float:  # m³/h
        j = math.floor((t - sunrise) / dt_sun)
        return day.hourly[j][1] * 0.06 * scale if 0 <= j < len(day.hourly) else 0.0

    # Balance over 24 h, twice, so the level at midnight carries into the morning.
    dt = STEP_H
    level = 0.0
    lo = hi = 0.0
    for rep in range(2):
        for i in range(round(24.0 / dt)):
            t = (i + 0.5) * dt
            out = use_rate if design.use_start_h <= t < design.use_end_h else 0.0
            level += (inflow(t) - out) * dt
            if rep:
                lo, hi = min(lo, level), max(hi, level)
    shift = hi - lo
    return shift, shift + design.autonomy_days * need


@dataclass
class SolarResult:
    module: PVModule
    drive: Drive
    site: SolarSite
    design: SolarDesign
    options: list[SolarOption]
    best: SolarOption | None
    shift_m3: float = 0.0
    tank_m3: float = 0.0


AUTO = "auto"


def auto_drive(system, curve, hp: float, volts: int, template: Drive | None = None) -> tuple[Drive | None, str, str]:
    """F-DRIVE SOLAR for the pump's TRUST motor: (drive, motor name, note)."""
    from wellpump.catalogs import fdrive, trust

    motor = system.motors.get(curve.name) or trust.for_pump(hp, volts, 4 if hp <= 7.5 else 6)
    if motor is None:
        return None, "", f"no TRUST {volts} V motor of {hp:g} HP"
    fd = fdrive.select(motor.amps_sf, volts)
    if fd is None:
        return None, motor.name, f"no F-DRIVE SOLAR for {motor.amps_sf:g} A"
    t = template or Drive()
    d = Drive(name=fd.code, mppt_min_v=fd.full_speed_vmp_v, mppt_max_v=fd.dc_max_v, max_dc_v=fd.dc_max_v,
              efficiency=t.efficiency, min_speed=t.min_speed)
    return d, motor.name, ""


def design_solar(system, module: PVModule, drive: Drive | None, site: SolarSite, design: SolarDesign,
                 motor_volts: int = 230) -> SolarResult:
    """drive None or named "auto": pick an F-DRIVE SOLAR for each candidate pump's motor."""
    template = drive if drive is not None else Drive()
    if drive is not None and drive.name == AUTO:
        drive = None
    if not system.pump_candidates:
        raise ValueError("Solar sizing needs pump candidates (curves or design.catalog) to try")
    opts = []
    for c, e, hp in system.pump_candidates:
        d, motor_name, note = (drive, "", "") if drive is not None else auto_drive(system, c, hp, motor_volts, template)
        if d is None:
            pump = PumpAtSpeed(system, c, e, Drive())
            opts.append(SolarOption(c.name, hp, None, None, [], pump.full_kw, note, None, motor_name))
            continue
        o = size_for_pump(system, c, e, hp, module, d, site, design)
        o.drive, o.motor_name = d, motor_name
        opts.append(o)
    good = [o for o in opts if o.strings is not None]
    best = min(good, key=lambda o: (o.strings.modules, o.motor_hp)) if good else None
    res = SolarResult(module, drive or (best.drive if best else template), site, design, opts, best)
    if best:
        res.shift_m3, res.tank_m3 = storage_m3(best.worst, design)
    return res


def from_dict(cfg: dict) -> tuple[PVModule, Drive, SolarSite, SolarDesign, int]:
    def _list(v, default):
        if v is None:
            return default
        if isinstance(v, str):
            v = [x for x in v.replace(";", ",").replace(" ", ",").split(",") if x]
        if isinstance(v, (int, float)):
            v = [v]
        return [float(x) for x in v]

    site_cfg = dict(cfg["site"])
    site = SolarSite(
        latitude_deg=float(site_cfg["latitude_deg"]),
        daily_irradiation_kwh_m2=_list(site_cfg["daily_irradiation_kwh_m2"], None),
        air_temp_c=_list(site_cfg.get("air_temp_c"), [25.0]),
        coldest_morning_c=float(site_cfg.get("coldest_morning_c", 0.0)),
        hot_cell_c=float(site_cfg.get("hot_cell_c", 70.0)),
    )
    mod_cfg = dict(cfg.get("module", {}))
    if mod_cfg.get("model") in ("custom", ""):
        mod_cfg.pop("model")
    if "model" in mod_cfg:
        from wellpump.catalogs import pv_modules

        mod_cfg = {**pv_modules.module_kwargs(mod_cfg.pop("model")), **mod_cfg}
    module = PVModule(**mod_cfg)
    drv_cfg = dict(cfg.get("drive", {}))
    volts = int(drv_cfg.pop("motor_volts", 230))
    if str(drv_cfg.get("model", "")).lower() == "auto":
        drv_cfg.pop("model")
        keep = {k: drv_cfg[k] for k in ("efficiency", "min_speed") if k in drv_cfg}
        drive = Drive(name=AUTO, **keep)
    else:
        drv_cfg.pop("model", None)
        drive = Drive(**drv_cfg)
    design = SolarDesign(**cfg["design"])
    return module, drive, site, design, volts


def render(r: SolarResult) -> str:
    d = r.design
    lines = [
        "## Solar pumping (no grid)",
        "",
        f"Need {d.daily_volume_m3:g} m³ every day; site at latitude {r.site.latitude_deg:g}°; "
        f"{r.module.name} ({r.module.power_w:g} W); {r.drive.name} "
        f"(full speed from {r.drive.mppt_min_v:g} V, up to {r.drive.mppt_max_v:g} V, max {r.drive.max_dc_v:g} V DC).",
        "",
        "| Pump | Motor | Drive | Array | Worst month | m³/day there | Note |",
        "|---|---|---|---|---|---|---|",
    ]
    for o in r.options:
        arr = (f"{o.strings.modules} modules ({o.strings.series} × {o.strings.parallel}), "
               f"{o.strings.modules * r.module.power_w / 1000:.1f} kWp") if o.strings else "–"
        wm = o.worst.month if o.worst else "–"
        wv = f"{o.worst.volume_m3:.1f}" if o.worst else "–"
        motor = o.motor_name or f"{o.motor_hp:g} HP"
        drv = o.drive.name if o.drive else "–"
        lines.append(f"| {o.pump_name} | {motor} | {drv} | {arr} | {wm} | {wv} | {o.note or 'ok'} |")
    b = r.best
    if not b:
        lines += ["", "**No candidate pump reaches the daily volume** with the arrays tried: "
                  "add a larger pump, lower the daily volume or check the irradiation."]
        return "\n".join(lines)
    kwp = b.strings.modules * r.module.power_w / 1000
    w = b.worst
    lines += [
        "",
        f"**Recommended:** {b.pump_name} ({b.motor_name or f'{b.motor_hp:g} HP'})"
        + (f" on an {b.drive.name}" if b.drive else "")
        + f" with {b.strings.modules} modules, "
        f"{b.strings.series} in series × {b.strings.parallel} strings = {kwp:.1f} kWp "
        f"({kwp / b.full_speed_kw:.2f} × the {b.full_speed_kw:.2f} kW the pump draws at full speed).",
        f"- string voltage: Vmp {b.strings.series * r.module.vmp_v:.0f} V at 25 °C, "
        f"{b.strings.series * r.module.voltage(r.module.vmp_v, r.site.hot_cell_c):.0f} V hot; "
        f"Voc {b.strings.series * r.module.voltage(r.module.voc_v, r.site.coldest_morning_c):.0f} V on a "
        f"{r.site.coldest_morning_c:g} °C morning",
        f"- worst month {w.month}: {w.volume_m3:.1f} m³ in {w.pumping_hours:.1f} h of pumping "
        f"({w.full_speed_hours:.1f} h at full speed), peak {w.peak_flow_lpm:.0f} L/min",
        f"- tank: {r.shift_m3:.1f} m³ to carry daytime pumping into the use hours "
        f"({d.use_start_h:g}–{d.use_end_h:g} h) + {d.autonomy_days:g} day(s) of autonomy "
        f"= **{r.tank_m3:.0f} m³**",
        "",
        "| Month | kWh/m²/day | Day length h | Pumping h | m³/day | Peak L/min | Array used |",
        "|---|---|---|---|---|---|---|",
    ]
    for m in b.months:
        use = m.used_kwh / m.array_kwh if m.array_kwh else 0
        lines.append(
            f"| {m.month} | {m.irradiation:.1f} | {m.day_length_h:.1f} | {m.pumping_hours:.1f} | "
            f"{m.volume_m3:.1f} | {m.peak_flow_lpm:.0f} | {use:.0%} |"
        )
    lines += [
        "",
        "Array used: share of the array's energy the pump can take; the rest is lost when the "
        "pump already runs at full speed. Mean day per month: cloudy spells are covered by the tank's "
        "autonomy days, not simulated.",
    ]
    return "\n".join(lines)
