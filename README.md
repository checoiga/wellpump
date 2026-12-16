# wellpump

Size the pumping of a water well: on the grid, or with solar panels where there is no grid.

You describe the well (static level, pumping test, pump depth), the pipes and where the water goes (a tank or sprinkler laterals). wellpump builds the system curve, finds where each candidate pump really operates, checks submergence, motor cooling and motor load, and recommends the smallest pump that delivers. Add a `[solar]` section and it also sizes the PV array, the string layout for the solar pump drive and the storage tank, month by month. It can pick real pumps, motors, drop pipe, solar drives and PV modules from public catalogs.

Python 3.11+, standard library only. A local web interface runs in the browser; nothing leaves the computer. All examples use made-up data.

## Install

```
python -m pip install .
wellpump gui            # or: python -m wellpump.cli gui
```

Tests: `python -m pip install ".[dev]"` then `pytest -q`.

## Command line

```
wellpump well report examples/pumping/well_to_tank.toml
wellpump well report examples/pumping/well_to_sprinklers.toml
wellpump well report examples/pumping/well_solar_off_grid.toml
wellpump well report examples/pumping/well_solar_catalog.toml
wellpump solar day examples/pumping/well_solar_off_grid.toml --month 12
wellpump well lateral --flow 20 --pressure 3 --count 10 --spacing 12 --diameters 32 40 50 63
wellpump pump npsh --altitude 1600 --static -3 --loss 0.8 --temp 25 --npshr 4
```

## How it works

### The well system curve

Total dynamic head at a flow Q:

    TDH(Q) = static level + drawdown(Q) + elevation to the discharge
           + friction in the column and the line + pressure needed at the discharge

- Drawdown grows linearly with the flow through the well's specific capacity (L/s per metre, from a pumping test).
- Pipe friction by Hazen-Williams (or Darcy-Weisbach), plus fittings as a sum of K.
- For sprinklers the inlet pressure of a lateral follows Christiansen's factor and the Keller–Bliesner rule (P_inlet = P_avg + ¾ h_f + ½ Δz), with the 20 % pressure-variation limit; sprinklers behave as orifices, so the whole irrigation demand scales as (Q/Q_design)².

### Pump checks (grid)

For each candidate curve the operating point is where it meets the system curve. A candidate passes when it meets the design flow and

- the intake stays at least 3 m below the pumping level,
- water passes the motor at ≥ 0.08 m/s (otherwise: use a flow sleeve),
- the shaft power stays inside the motor's nameplate × service factor.

The report gives the TDH breakdown, pipe velocities, energy per m³ and, with an energy price, the monthly cost.

### Catalogs

With `design.catalog = "altamira"` wellpump tries real equipment instead of curves you type, all from the manufacturers' public datasheets:

| Catalog | What | Used for |
|---|---|---|
| Altamira KOR (4" to 10") | 249 submersible pumps, KOR07 to KOR70: HP, maximum BHP, operating range, full head curve and shut-off, efficiency curve of each series | candidate pumps: every model whose range covers the flow and whose curve reaches the TDH, smallest motor first, that fits the casing |
| Altamira TRUST | three-phase submersible motors 4" (0.5–7.5 HP) and 6" (7.5–50 HP), 230 / 460 V: current, current at service factor, service factor | motor of each pump: service factor in the load check, its own minimum cooling velocity (0.08 m/s 4", 0.16 m/s 6") and whether it fits the casing |
| Altamira COLUMNA | uPVC drop pipe, series 150 m and 250 m | `column.diameter_mm = "auto"`: lightest series that holds the shut-off head, smallest size at ≤ 1.5 m/s |
| Altamira F-DRIVE SOLAR | solar pump drives 12–198 A | `solar.drive.model = "auto"`: output current ≥ motor current at service factor × 1.05; full speed needs string Vmp ≥ 1.37 × motor voltage (315 V DC for 230 V, 630 V DC for 460 V); Voc below the DC input maximum |
| Connera BFC | 630 W and 645 W bifacial modules | `solar.module.model = "CONNERA-630BFC"`: STC values and temperature coefficients (bifacial gain not counted) |

The KOR head curves and the efficiency curve of each series were **digitized from the datasheet charts** (they are vector drawings: every curve was read from the PDF's own path, with the axes calibrated from the printed tick labels) and checked against the tables: median difference 0.9 m, at most 6.2 m. A pump is used only where its curve is drawn, inside the operating range the datasheet asks for; one that would run past the end of its range is flagged. Shaft power uses the series' published efficiency at the operating flow, and in the solar model the efficiency moves along the affinity parabola, η_s(Q) = η₁(Q/s). Confirm the final choice on the manufacturer's curves.

### Solar pumping without a grid

The PV array feeds a solar pump drive (a VFD with maximum power point tracking) and the drive runs the pump as fast as the sun allows. There is no battery: the tank is the storage.

1. **Sun.** The mean daily irradiation of each month on the array plane is spread over that month's day length at the site latitude as a half-sine, G(t) = G_max·sin(π(t − sunrise)/L), with G_max = πH/(2L). Day length from the solar declination on the month's representative day (Klein).
2. **Array.** Each module gives P_stc·G/1000·(1 + γ(T_cell − 25)), cell temperature from the NOCT model, less system losses (10 %) and the drive's efficiency.
3. **Pump at reduced speed.** Affinity laws, H_s(Q) = s²·H(Q/s), against the same well system curve. Shaft power at full speed rises linearly from 40 % of the rated power at shut-off to the rated point, and scales as s³ with speed, so a pump that barely lifts water still draws real power.
4. **Balance.** Every 6 minutes the drive picks the speed whose power equals what the array gives, capped at full speed; below the drive's lowest speed or the shut-off speed the pump stops.
5. **Sizing.** For every candidate pump the array grows one string at a time until the worst month delivers the daily volume. The string length keeps the hot-cell Vmp above the drive's MPPT minimum, the 25 °C Vmp below its MPPT maximum and the cold-morning Voc below its maximum DC voltage. The pump that needs the fewest modules wins (ties: smaller motor).
6. **Tank.** Day-to-night shift (daytime pumping against the consumption hours) plus the cloudy days of autonomy asked for.

The report gives the array (modules, series × parallel, kWp and its ratio to the pump's power), string voltages, the tank and a month-by-month table of pumping hours, volume, peak flow and the share of the array's energy the pump can use. `wellpump solar day` prints the flow through one day.

### Limits

- A mean day per month, not a weather series; cloudy spells are covered by the tank's autonomy days, not simulated.
- The shaft-power line is a typical shape, not the pump's own power curve; use the maker's curve when it is published.
- Linear drawdown; use the pumping test's own curve for wells that are not well developed.

## Input file

See `examples/pumping/`. The `[solar]` section:

```toml
[solar.site]
latitude_deg = 25
daily_irradiation_kwh_m2 = [4.6, 5.4, 6.2, 6.8, 7.0, 6.6, 6.0, 5.9, 5.6, 5.3, 4.8, 4.3]  # on the array, Jan…Dec
air_temp_c = [18, 20, 24, 28, 31, 33, 32, 31, 30, 27, 22, 18]
coldest_morning_c = -2

[solar.module]       # datasheet values
power_w = 550
vmp_v = 41.9
voc_v = 49.9

[solar.drive]        # solar pump drive
mppt_min_v = 150
mppt_max_v = 400
max_dc_v = 450
min_speed = 0.5      # lowest frequency ÷ rated

[solar.design]
daily_volume_m3 = 50
autonomy_days = 1
use_start_h = 6
use_end_h = 22
```

Irradiation on a tilted plane can come from PVGIS, NASA POWER or a national solar atlas.

## Roadmap

- Hourly weather years (TMY) instead of a mean day, to size autonomy from real cloudy spells.
- More PV module and drive catalogs.
- Hybrid supply: grid or generator backup when the tank runs low.
- Array tilt and orientation from horizontal irradiation (transposition model).
- Cable sizing from the array to the drive and from the drive down the well (voltage drop).

## Data and privacy

All sites, wells and demands in the examples are made up; the curves in `well_to_tank`, `well_to_sprinklers` and `well_solar_off_grid` are illustrative, not real products. Catalog values come from the manufacturers' public datasheets (the PDFs are not part of this repository); check the current datasheet before buying.

## License

Apache-2.0
