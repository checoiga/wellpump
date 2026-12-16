"""Altamira F-DRIVE SOLAR pump drives (public datasheet "F-Drive Solar").

A VFD with maximum power point tracking that runs a three-phase pump from a PV
array (MP models also from the grid or a generator). Selection as the
datasheet says: the drive's maximum output current must cover the motor's
current at service factor × 1.05; each PV string's Vmp must be at least
1.37 × the motor's rated voltage (> 315 V DC for 230 V motors, > 630 V DC for
460 V) for full speed; the open-circuit voltage must stay inside the DC input
range (120–650 V for the 212 model, 170–850 V for the others).
"""

from __future__ import annotations

from dataclasses import dataclass

# (code, max output A, typical motor HP at 3×230 V, at 3×460 V, DC min V, DC max V)
DRIVES = [
    ("F-DRIVESOLAR 212", 12, 3, None, 120, 650),
    ("F-DRIVESOLAR 2415", 15, 4, 7.5, 170, 850),
    ("F-DRIVESOLAR 2418", 18, 5, 10, 170, 850),
    ("F-DRIVESOLAR 2425", 25, 7.5, 15, 170, 850),
    ("F-DRIVESOLAR 2430", 30, 10, 20, 170, 850),
    ("F-DRIVESOLAR 2438", 38, 12.5, 25, 170, 850),
    ("F-DRIVESOLAR 2448", 48, 15, 30, 170, 850),
    ("F-DRIVESOLAR 2465", 65, 20, 40, 170, 850),
    ("F-DRIVESOLAR 2485", 85, 25, 50, 170, 850),
    ("F-DRIVESOLAR 24100", 100, 30, 60, 170, 850),
    ("F-DRIVESOLAR 24118", 118, 40, 75, 170, 850),
    ("F-DRIVESOLAR 24158", 158, 50, 100, 170, 850),
    ("F-DRIVESOLAR 24198", 198, 60, 125, 170, 850),
]
CURRENT_MARGIN = 1.05
VMP_PER_MOTOR_VOLT = 1.37


@dataclass(frozen=True)
class FDrive:
    code: str
    max_amps: float
    dc_min_v: float
    dc_max_v: float
    motor_volts: int

    @property
    def full_speed_vmp_v(self) -> float:
        return VMP_PER_MOTOR_VOLT * self.motor_volts


def select(motor_amps_sf: float, motor_volts: int = 230) -> FDrive | None:
    need = motor_amps_sf * CURRENT_MARGIN
    for code, amps, hp230, hp460, vmin, vmax in DRIVES:
        if motor_volts == 460 and hp460 is None:
            continue
        if amps >= need:
            return FDrive(code, amps, vmin, vmax, motor_volts)
    return None
