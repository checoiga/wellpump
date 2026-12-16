"""wellpump command line.

    wellpump well report examples/pumping/well_to_tank.toml
    wellpump well report examples/pumping/well_solar_off_grid.toml   # adds the solar sizing
    wellpump solar day examples/pumping/well_solar_off_grid.toml --month 12
    wellpump well lateral --flow 20 --pressure 3 --count 10 --spacing 12 --diameters 32 40 50 63
    wellpump pump npsh --altitude 1600 --static -3 --loss 0.8 --temp 25 --npshr 4
    wellpump gui            # all of the above in the browser
"""

from __future__ import annotations

import argparse
import sys

from wellpump.hydraulics import pumps
from wellpump.pumping import irrigation, solar, well


def _pump_npsh(args: argparse.Namespace) -> int:
    p_atm = pumps.atmospheric_pressure_bar(args.altitude)
    a = pumps.npsh_available_m(p_atm, args.static, args.loss, args.temp)
    print(f"Atmospheric pressure at {args.altitude:g} m: {p_atm:.3f} bar")
    print(f"NPSH available: {a:.2f} m")
    if args.npshr is not None:
        m = pumps.cavitation_margin_m(a, args.npshr)
        print(f"Margin over NPSHr + 0.5 m: {m:+.2f} m → {'OK' if m >= 0 else 'CAVITATION RISK'}")
        return 0 if m >= 0 else 1
    return 0


def _well_report(args: argparse.Namespace) -> int:
    print(well.render(well.load(args.file)))
    return 0


def _well_lateral(args: argparse.Namespace) -> int:
    spr = irrigation.Sprinkler("sprinkler", args.flow, args.pressure)
    d, res = irrigation.smallest_diameter(spr, args.count, args.spacing, args.diameters,
                                          elevation_change_m=args.slope)
    print(f"Smallest diameter meeting the 20 % rule: {d:g} mm")
    print(f"Flow {res.flow_lpm:.0f} L/min, friction {res.friction_m:.2f} m, inlet {res.inlet_pressure_bar:.2f} bar, "
          f"variation {res.pressure_variation:.0%}, velocity {res.velocity_m_s:.2f} m/s")
    return 0


def _solar_day(args: argparse.Namespace) -> int:
    """Hour by hour flow of the recommended solar system on the mean day of one month."""
    s = well.load(args.file)
    r = well.solar_result(s)
    if r is None:
        print("The file has no [solar] section.")
        return 1
    if r.best is None:
        print(solar.render(r))
        return 1
    day = r.best.months[args.month - 1]
    print(f"{r.best.pump_name}, {r.best.strings.modules} modules — mean day of {day.month}: "
          f"{day.irradiation:g} kWh/m², {day.day_length_h:.1f} h of daylight, {day.volume_m3:.1f} m³")
    print("solar time  flow L/min")
    last = -1
    for t, q in day.hourly:
        if int(t * 2) != last:  # one line every half hour
            last = int(t * 2)
            print(f"{int(t):02d}:{int(t % 1 * 60):02d}       {q:6.0f}  " + "#" * round(q / max(day.peak_flow_lpm, 1) * 40))
    return 0


def _gui(args: argparse.Namespace) -> int:
    from wellpump.gui import server

    server.run(port=args.port, open_browser=not args.no_browser)
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="wellpump", description=__doc__,
                                     formatter_class=argparse.RawDescriptionHelpFormatter)
    top = parser.add_subparsers(dest="area", required=True)

    wl = top.add_parser("well", help="well pumping and irrigation").add_subparsers(dest="cmd", required=True)
    p = wl.add_parser("report", help="TDH, pipes, irrigation, pump candidates and solar sizing from a TOML file")
    p.add_argument("file")
    p.set_defaults(func=_well_report)
    p = wl.add_parser("lateral", help="smallest lateral diameter for a row of sprinklers")
    p.add_argument("--flow", type=float, required=True, help="L/min per sprinkler")
    p.add_argument("--pressure", type=float, required=True, help="sprinkler pressure, bar")
    p.add_argument("--count", type=int, required=True)
    p.add_argument("--spacing", type=float, required=True, help="m")
    p.add_argument("--slope", type=float, default=0.0, help="elevation change along the lateral, m (+ uphill)")
    p.add_argument("--diameters", type=float, nargs="+", default=[26.6, 35.1, 40.9, 52.5, 62.7],
                   help="internal diameters to try, mm")
    p.set_defaults(func=_well_lateral)

    so = top.add_parser("solar", help="solar pumping without a grid").add_subparsers(dest="cmd", required=True)
    p = so.add_parser("day", help="flow through the mean day of one month for the recommended system")
    p.add_argument("file")
    p.add_argument("--month", type=int, default=12, choices=range(1, 13), help="1 = January")
    p.set_defaults(func=_solar_day)

    pump = top.add_parser("pump", help="pump checks").add_subparsers(dest="cmd", required=True)
    p = pump.add_parser("npsh", help="NPSH available and cavitation margin")
    p.add_argument("--altitude", type=float, default=0.0, help="m above sea level (open tank)")
    p.add_argument("--static", type=float, required=True, help="liquid level above pump inlet, m (negative = lift)")
    p.add_argument("--loss", type=float, default=0.0, help="suction line losses, m")
    p.add_argument("--temp", type=float, default=20.0, help="°C")
    p.add_argument("--npshr", type=float, help="NPSH required by the pump, m")
    p.set_defaults(func=_pump_npsh)

    g = top.add_parser("gui", help="open the calculators in the browser")
    g.add_argument("--port", type=int, default=8765)
    g.add_argument("--no-browser", action="store_true")
    g.set_defaults(func=_gui)

    args = parser.parse_args(argv)
    return args.func(args)


if __name__ == "__main__":
    sys.exit(main())
