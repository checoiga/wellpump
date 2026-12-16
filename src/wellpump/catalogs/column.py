"""Altamira COLUMNA uPVC drop pipe for submersible pumps (public datasheet
"Tubo para columna Serie 150 y Serie 250").

Two series by the total dynamic head they hold: 150 m and 250 m. The inside
diameter is the outside diameter less twice the average wall at the middle of
the pipe. Maximum fluid temperature 40 °C.
"""

from __future__ import annotations

from dataclasses import dataclass

# (series, nominal in, outside diameter mm, wall at the centre min, max mm)
PIPES = [
    (150, "1.25", 42.0, 2.85, 3.95), (150, "1.5", 47.5, 3.25, 3.95), (150, "2", 59.8, 3.4, 4.2),
    (150, "3", 87.7, 5.0, 6.4), (150, "4", 112.7, 5.7, 7.2), (150, "6", 164.8, 13.8, 14.5),
    (250, "1.25", 41.8, 4.55, 5.45), (250, "1.5", 47.5, 5.2, 6.1), (250, "2", 59.5, 5.3, 6.6),
    (250, "3", 87.8, 7.3, 9.0), (250, "4", 112.8, 9.4, 11.5),
]


@dataclass(frozen=True)
class ColumnPipe:
    series: int
    nominal_in: str
    od_mm: float
    wall_mm: float

    @property
    def id_mm(self) -> float:
        return self.od_mm - 2 * self.wall_mm

    @property
    def code(self) -> str:
        return f"TUBOA{self.series} {self.nominal_in}\""


def pipes() -> list[ColumnPipe]:
    return [ColumnPipe(s, n, od, (a + b) / 2) for s, n, od, a, b in PIPES]


def select(flow_lpm: float, max_head_m: float, max_velocity_m_s: float = 1.5) -> ColumnPipe:
    """Lightest series that holds the head, smallest size under the velocity limit."""
    series = 150 if max_head_m <= 150 else 250
    if max_head_m > 250:
        raise ValueError(f"{max_head_m:.0f} m is above the 250 m series: use steel column")
    for p in pipes():
        if p.series != series:
            continue
        v = flow_lpm / 60000.0 / (3.14159265 * (p.id_mm / 1000) ** 2 / 4)
        if v <= max_velocity_m_s:
            return p
    raise ValueError(f"{flow_lpm:.0f} L/min is too much for the {series} m column series")
