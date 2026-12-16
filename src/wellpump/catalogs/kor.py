"""Altamira KOR submersible pumps (4" to 10"), 60 Hz, 3450 rpm.

Data from the manufacturer's public datasheets ("Ficha técnica Serie KOR 4\"
KOR07 a KOR4.5" and "KOR6 a KOR70"): for every model the nominal motor HP,
the maximum brake horsepower (KOR6 and up), the head at both ends of the
series' operating flow range and the head at best efficiency; for every series
the flow range and the flow at best efficiency.

Each curve is rebuilt through those three points (a parabola: highest head at
the lowest flow of the range, best point, lowest head at the highest flow) and
kept inside the operating range: the datasheet warns that running outside it
wastes energy and damages the pump. Pump efficiency at the best point is
estimated as the hydraulic power there over the maximum BHP where the
datasheet gives it (a lower bound, so the power is not underestimated), and taken as 60 % for the 4" series that do not. Confirm
the final choice on the manufacturer's curve.

One correction: the table lists "KOR70 R200-5-2" with 199 BHP; the dimension
table of the same sheet names it KOR70 R2000-5-2 (200 HP).
"""

from __future__ import annotations

from dataclasses import dataclass

from wellpump.hydraulics.pumps import PumpCurve
from wellpump.units import G, WATER_DENSITY

SERIES = {  # series: (nominal L/s, min L/s, max L/s, flow at best efficiency L/s, pump diameter in)
    "KOR07": (0.7, 0.16, 0.83, 0.6, 4),
    "KOR1.2": (1.2, 0.5, 1.33, 0.96, 4),
    "KOR2": (2, 0.83, 2, 1.4, 4),
    "KOR3": (3, 1, 3.5, 2.5, 4),
    "KOR4.5": (4.5, 2.3, 5.8, 4.16, 4),
    "KOR6": (6, 1.6, 7.3, 5.33, 6),
    "KOR10": (10, 3.3, 13.3, 9.33, 6),
    "KOR15": (15, 4.1, 20, 15.83, 6),
    "KOR20": (20, 6.6, 25, 20, 6),
    "KOR25": (25, 8.3, 33.3, 23.33, 8),
    "KOR32": (32, 13.3, 41.6, 30.83, 8),
    "KOR40": (40, 20, 53.3, 40, 10),
    "KOR53": (53, 26.6, 66.6, 53.33, 10),
    "KOR70": (70, 33.3, 91.6, 75, 10),
}

# (code, nominal HP, maximum BHP or None, head range at the ends of the flow range m (low, high), head at best efficiency m)
MODELS = [
    ("KOR07 R03-6", 0.33, None, 20, 49, 36),
    ("KOR07 R05-9", 0.5, None, 37, 72, 53),
    ("KOR07 R07-12", 0.75, None, 49, 98, 72),
    ("KOR07 R10-15", 1, None, 63, 122, 94),
    ("KOR07 R15-21", 1.5, None, 88, 170, 129),
    ("KOR07 R20-27", 2, None, 109, 219, 163),
    ("KOR07 R30-34", 3, None, 139, 277, 210),
    ("KOR07 R50-48", 5, None, 171, 400, 297),
    ("KOR07 R50-58", 5, None, 213, 489, 360),
    ("KOR1.2 R05-5", 0.5, None, 18, 39, 31),
    ("KOR1.2 R07-7", 0.75, None, 30, 58, 49),
    ("KOR1.2 R10-9", 1, None, 35, 72, 60),
    ("KOR1.2 R15-13", 1.5, None, 56, 106, 88),
    ("KOR1.2 R20-17", 2, None, 71, 137, 112),
    ("KOR1.2 R30-23", 3, None, 99, 183, 152),
    ("KOR1.2 R50-31", 5, None, 131, 250, 206),
    ("KOR1.2 R50-36", 5, None, 154, 290, 240),
    ("KOR1.2 R75-56", 7.5, None, 239, 460, 378),
    ("KOR2 R05-4", 0.5, None, 14, 31, 26),
    ("KOR2 R07-5", 0.75, None, 20, 41, 33),
    ("KOR2 R10-7", 1, None, 30, 58, 49),
    ("KOR2 R15-9", 1.5, None, 40, 72, 61),
    ("KOR2 R20-11", 2, None, 51, 88, 75),
    ("KOR2 R30-15", 3, None, 73, 121, 104),
    ("KOR2 R50-21", 5, None, 99, 165, 141),
    ("KOR2 R50-26", 5, None, 122, 201, 171),
    ("KOR2 R75-39", 7.5, None, 190, 307, 265),
    ("KOR2 R100-52F", 10, None, 229, 410, 357),
    ("KOR3 R10-4", 1, None, 13, 30, 24),
    ("KOR3 R15-5", 1.5, None, 19, 38, 31),
    ("KOR3 R20-7", 2, None, 28, 53, 44),
    ("KOR3 R30-9", 3, None, 37, 69, 57),
    ("KOR3 R50-12", 5, None, 48, 92, 76),
    ("KOR3 R50-15", 5, None, 62, 114, 94),
    ("KOR3 R75-21", 7.5, None, 86, 160, 132),
    ("KOR3 R75-25", 7.5, None, 100, 190, 156),
    ("KOR3 R100-30", 10, None, 124, 228, 189),
    ("KOR3 R150-37", 15, None, 191, 283, 245),
    ("KOR3 R150-44", 15, None, 224, 338, 289),
    ("KOR3 R200-50F", 20, None, 258, 384, 329),
    ("KOR3 R200-58F", 20, None, 307, 444, 382),
    ("KOR3 R200-66F", 20, None, 333, 496, 422),
    ("KOR4.5 R20-3", 2, None, 14, 27, 22),
    ("KOR4.5 R30-5", 3, None, 24, 45, 38),
    ("KOR4.5 R50-8", 5, None, 42, 72, 61),
    ("KOR4.5 R75-12", 7.5, None, 61, 107, 91),
    ("KOR4.5 R100-16", 10, None, 83, 145, 123),
    ("KOR6 R15-1", 1.5, 1.24, 8, 17, 12),
    ("KOR6 R30-2", 3, 2.6, 17, 32, 23),
    ("KOR6 R50-3", 5, 3.67, 23, 48, 37),
    ("KOR6 R50-4", 5, 4.62, 30, 62, 48),
    ("KOR6 R75-5", 7.5, 6.11, 39, 81, 61),
    ("KOR6 R75-6", 7.5, 7.48, 49, 93, 73),
    ("KOR6 R100-7", 10, 8.71, 57, 110, 86),
    ("KOR6 R100-8", 10, 10.23, 65, 125, 97),
    ("KOR6 R100-9", 10, 10.99, 73, 141, 110),
    ("KOR6 R150-10", 15, 12.68, 82, 157, 122),
    ("KOR6 R150-11", 15, 13.75, 89, 172, 134),
    ("KOR6 R150-12", 15, 15.27, 98, 188, 147),
    ("KOR6 R150-13", 15, 16.31, 105, 202, 157),
    ("KOR6 R200-14", 20, 17.87, 116, 220, 171),
    ("KOR6 R200-15", 20, 19.09, 124, 236, 183),
    ("KOR6 R200-16", 20, 20.32, 131, 252, 197),
    ("KOR6 R200-17", 20, 22.12, 140, 268, 209),
    ("KOR6 R250-18", 25, 22.88, 148, 282, 220),
    ("KOR6 R250-19", 25, 23.98, 157, 295, 234),
    ("KOR6 R250-20", 25, 25.36, 163, 311, 247),
    ("KOR6 R250-21", 25, 26.53, 173, 327, 258),
    ("KOR6 R250-22", 25, 27.7, 180, 340, 270),
    ("KOR6 R300-23", 30, 28.87, 190, 360, 284),
    ("KOR6 R300-24", 30, 30.4, 197, 377, 296),
    ("KOR6 R300-25", 30, 32.24, 209, 392, 309),
    ("KOR6 R300-26", 30, 33.06, 216, 409, 321),
    ("KOR6 R400-27", 40, 35.76, 226, 426, 333),
    ("KOR6 R400-28", 40, 36.21, 232, 440, 345),
    ("KOR6 R400-29", 40, 36.66, 240, 457, 354),
    ("KOR6 R400-30", 40, 38.19, 249, 474, 369),
    ("KOR10 R20-1", 2, 1.84, 6, 16, 11),
    ("KOR10 R50-2", 5, 3.8, 13, 32, 23),
    ("KOR10 R50-3-1A", 5, 4.82, 17, 43, 31),
    ("KOR10 R75-4", 7.5, 7.79, 29, 63, 48),
    ("KOR10 R100-5", 10, 9.67, 36, 79, 60),
    ("KOR10 R150-6", 15, 12.89, 49, 97, 72),
    ("KOR10 R150-7", 15, 15.16, 54, 112, 87),
    ("KOR10 R150-8-2A", 15, 15.27, 60, 122, 93),
    ("KOR10 R200-9", 20, 19.07, 70, 143, 110),
    ("KOR10 R200-10", 20, 19.83, 77, 160, 123),
    ("KOR10 R200-11-3A", 20, 20.96, 85, 169, 129),
    ("KOR10 R200-11", 20, 21.17, 85, 177, 135),
    ("KOR10 R250-12", 25, 24.03, 95, 192, 150),
    ("KOR10 R250-13", 25, 25.5, 100, 208, 161),
    ("KOR10 R250-14-4A", 25, 26.42, 105, 219, 168),
    ("KOR10 R250-14", 25, 27.59, 109, 222, 174),
    ("KOR10 R300-15", 30, 29.38, 120, 243, 189),
    ("KOR10 R300-16", 30, 31.45, 125, 258, 197),
    ("KOR10 R300-17", 30, 33.24, 130, 272, 209),
    ("KOR10 R400-18", 40, 37.34, 139, 289, 218),
    ("KOR10 R400-19", 40, 39.49, 147, 306, 230),
    ("KOR10 R400-20", 40, 41.37, 153, 321, 243),
    ("KOR10 R400-21", 40, 41.7, 162, 338, 254),
    ("KOR10 R400-22", 40, 42.83, 170, 351, 268),
    ("KOR10 R500-23", 50, 45.05, 174, 369, 279),
    ("KOR10 R500-24", 50, 48.2, 190, 389, 299),
    ("KOR10 R500-25", 50, 52.04, 193, 400, 310),
    ("KOR10 R500-26", 50, 52.94, 200, 417, 322),
    ("KOR10 R500-27", 50, 54.12, 210, 431, 330),
    ("KOR10 R600-28", 60, 55.87, 220, 448, 343),
    ("KOR15 R20-1-1B", 2, 2.07, 1, 16, 7),
    ("KOR15 R30-1", 3, 2.63, 4, 20, 10),
    ("KOR15 R50-2-2B", 5, 4.31, 4, 29, 15),
    ("KOR15 R75-2", 7.5, 6.12, 14, 36, 22),
    ("KOR15 R75-3-3B", 7.5, 7.03, 10, 48, 26),
    ("KOR15 R100-3", 10, 9.56, 21, 58, 35),
    ("KOR15 R150-4-BC", 15, 11.79, 19, 69, 38),
    ("KOR15 R150-4", 15, 12.74, 29, 77, 47),
    ("KOR15 R150-5-1C", 15, 15.68, 35, 93, 57),
    ("KOR15 R200-6-2A", 20, 20.09, 43, 104, 62),
    ("KOR15 R200-6", 20, 20.12, 50, 119, 74),
    ("KOR15 R200-7-2C", 20, 22.09, 52, 129, 81),
    ("KOR15 R250-7", 25, 23.53, 58, 138, 88),
    ("KOR15 R250-8", 25, 26.26, 66, 157, 99),
    ("KOR15 R300-9", 30, 30.13, 74, 175, 111),
    ("KOR15 R400-10", 40, 33.45, 82, 197, 123),
    ("KOR15 R400-11", 40, 37.04, 94, 219, 140),
    ("KOR15 R400-12", 40, 40.08, 99, 233, 148),
    ("KOR15 R400-13", 40, 43.51, 106, 252, 161),
    ("KOR15 R500-14", 50, 46.44, 113, 269, 171),
    ("KOR15 R500-15", 50, 50.59, 126, 290, 188),
    ("KOR15 R500-16", 50, 53.89, 133, 304, 200),
    ("KOR15 R600-17", 60, 56.13, 140, 329, 209),
    ("KOR15 R600-18", 60, 60.54, 150, 344, 226),
    ("KOR15 R600-19", 60, 63, 151, 367, 231),
    ("KOR15 R750-20", 75, 66.81, 160, 383, 242),
    ("KOR20 R50-1", 5, 3.72, 3, 19, 8),
    ("KOR20 R50-2-2B", 5, 5.25, 2, 26, 11),
    ("KOR20 R75-2", 7.5, 7.62, 12, 38, 20),
    ("KOR20 R100-3-1A", 10, 10.5, 16, 54, 29),
    ("KOR20 R150-3", 15, 11.75, 20, 59, 32),
    ("KOR20 R150-4", 15, 15.43, 29, 77, 43),
    ("KOR20 R200-5", 20, 19.39, 36, 98, 57),
    ("KOR20 R250-6-1B", 25, 22.3, 37, 108, 60),
    ("KOR20 R250-6", 25, 23.25, 43, 117, 68),
    ("KOR20 R300-7", 30, 26.91, 51, 134, 78),
    ("KOR20 R300-8", 30, 31.81, 61, 157, 90),
    ("KOR20 R400-9", 40, 34.82, 64, 174, 101),
    ("KOR20 R400-10", 40, 38.38, 72, 189, 109),
    ("KOR20 R500-11", 50, 43.92, 84, 213, 125),
    ("KOR20 R500-12", 50, 50.25, 98, 235, 142),
    ("KOR20 R500-13", 50, 51.28, 103, 254, 151),
    ("KOR20 R600-14", 60, 57.38, 110, 272, 163),
    ("KOR20 R600-15", 60, 60.63, 118, 293, 172),
    ("KOR20 R600-16", 60, 62.88, 127, 310, 182),
    ("KOR25 R75-1", 7.5, 7.8, 10, 27, 18),
    ("KOR25 R100-2AB", 10, 10.02, 3, 38, 23),
    ("KOR25 R150-2A", 15, 13.37, 16, 48, 32),
    ("KOR25 R150-2", 15, 16.21, 22, 53, 38),
    ("KOR25 R200-3-2A", 20, 17.99, 17, 64, 43),
    ("KOR25 R200-3-1A", 20, 20.3, 25, 73, 49),
    ("KOR25 R250-3", 25, 24.33, 33, 80, 57),
    ("KOR25 R300-4-1B", 30, 28.67, 32, 98, 65),
    ("KOR25 R300-4", 30, 32.64, 44, 109, 75),
    ("KOR25 R400-5-2B", 40, 33.31, 36, 117, 78),
    ("KOR25 R400-5", 40, 40.83, 57, 134, 94),
    ("KOR25 R400-6-AB", 40, 41.06, 50, 152, 100),
    ("KOR25 R500-6", 50, 49.24, 67, 161, 113),
    ("KOR25 R600-7", 60, 58.51, 80, 190, 132),
    ("KOR25 R600-8-1B", 60, 60.32, 89, 224, 151),
    ("KOR25 R750-9", 75, 71.22, 110, 254, 179),
    ("KOR25 R750-10-1B", 75, 75.66, 116, 281, 190),
    ("KOR25 R1000-11", 100, 97.9, 136, 308, 218),
    ("KOR25 R1000-12", 100, 101.32, 148, 337, 238),
    ("KOR25 R1000-13", 100, 102.54, 153, 357, 250),
    ("KOR32 R75-1A", 7.5, 6.21, 1, 18, 9),
    ("KOR32 R100-1", 10, 9.85, 10, 26, 17),
    ("KOR32 R150-2AB", 15, 12.54, 1, 37, 18),
    ("KOR32 R150-2-1B", 15, 14.89, 7, 43, 26),
    ("KOR32 R200-2", 20, 19.69, 20, 54, 36),
    ("KOR32 R200-3-2B", 20, 21.31, 7, 61, 35),
    ("KOR32 R250-3-1B", 25, 25.53, 18, 71, 44),
    ("KOR32 R300-3", 30, 30.99, 32, 82, 53),
    ("KOR32 R300-4-AB", 30, 31.96, 18, 89, 54),
    ("KOR32 R400-4", 40, 41.58, 40, 108, 71),
    ("KOR32 R500-5-1B", 50, 44.12, 40, 124, 80),
    ("KOR32 R500-5", 50, 49.68, 50, 135, 90),
    ("KOR32 R600-6", 60, 59.09, 59, 160, 105),
    ("KOR32 R600-7-1B", 60, 64.19, 62, 178, 115),
    ("KOR32 R750-8", 75, 78.11, 80, 215, 143),
    ("KOR32 R1000-9", 100, 90.05, 90, 243, 161),
    ("KOR32 R1000-10", 100, 102.55, 102, 273, 180),
    ("KOR32 R1000-11", 100, 106.53, 109, 291, 190),
    ("KOR32 R1250-12", 125, 123.1, 123, 328, 213),
    ("KOR32 R1500-13", 150, 134.15, 133, 353, 233),
    ("KOR40 R150-1A", 15, 12.79, 7, 26, 19),
    ("KOR40 R200-1", 20, 20.45, 19, 38, 29),
    ("KOR40 R300-2-2A", 30, 27.89, 16, 53, 39),
    ("KOR40 R400-2-1A", 40, 37.78, 27, 65, 49),
    ("KOR40 R400-2", 40, 39.92, 38, 76, 59),
    ("KOR40 R500-3-2A", 50, 44.09, 35, 92, 68),
    ("KOR40 R600-3-1A", 60, 56.92, 46, 103, 78),
    ("KOR40 R600-3", 60, 62.43, 60, 116, 91),
    ("KOR40 R750-4-2A", 75, 66.66, 57, 133, 102),
    ("KOR40 R750-4-1A", 75, 74.24, 70, 144, 113),
    ("KOR40 R1000-4", 100, 84.94, 83, 156, 124),
    ("KOR40 R1000-5-2A", 100, 87.12, 80, 172, 134),
    ("KOR40 R1000-5-1A", 100, 96.96, 94, 185, 144),
    ("KOR40 R1250-5", 125, 106.91, 104, 195, 154),
    ("KOR40 R1250-6-2A", 125, 112.16, 100, 211, 163),
    ("KOR40 R1250-6-1A", 125, 116.66, 110, 222, 172),
    ("KOR40 R1250-6", 125, 124.24, 120, 233, 183),
    ("KOR40 R1250-7-2A", 125, 126.51, 116, 248, 192),
    ("KOR40 R1500-7-1A", 150, 152.98, 128, 258, 202),
    ("KOR40 R1500-7", 150, 157.48, 143, 272, 215),
    ("KOR40 R1750-8", 175, 176.27, 171, 315, 251),
    ("KOR40 R2000-9", 200, 195.44, 190, 355, 281),
    ("KOR40 R2500-10", 250, 216.98, 214, 395, 314),
    ("KOR53 R200-1A", 20, 21.85, 8, 26, 18),
    ("KOR53 R250-1", 25, 27.24, 19, 39, 28),
    ("KOR53 R400-2-2A", 40, 33.65, 17, 55, 38),
    ("KOR53 R500-2-1A", 50, 47.37, 30, 68, 48),
    ("KOR53 R500-2", 50, 52.43, 40, 78, 57),
    ("KOR53 R600-3-2A", 60, 59.91, 40, 97, 69),
    ("KOR53 R750-3-1A", 75, 69.47, 53, 108, 79),
    ("KOR53 R1000-3", 100, 83.31, 64, 120, 89),
    ("KOR53 R1000-4-2A", 100, 86.66, 62, 137, 98),
    ("KOR53 R1000-4-1A", 100, 97.54, 74, 148, 109),
    ("KOR53 R1000-4", 100, 106.62, 85, 159, 119),
    ("KOR53 R1250-5-2A", 125, 110.79, 83, 177, 129),
    ("KOR53 R1250-5-1A", 125, 121.93, 94, 187, 138),
    ("KOR53 R1500-5", 150, 136.4, 104, 197, 147),
    ("KOR53 R1750-6", 175, 173.48, 124, 236, 177),
    ("KOR53 R2000-7", 200, 199.04, 150, 279, 210),
    ("KOR53 R2500-8", 250, 220.02, 175, 320, 242),
    ("KOR70 R300-1-1", 30, 27.37, 4, 33, 17),
    ("KOR70 R400-1", 40, 35.31, 17, 46, 31),
    ("KOR70 R600-2-2", 60, 54.28, 19, 71, 43),
    ("KOR70 R750-2-1", 75, 68.09, 32, 84, 58),
    ("KOR70 R1000-2", 100, 90.79, 44, 97, 68),
    ("KOR70 R1000-3-2", 100, 101.06, 47, 122, 83),
    ("KOR70 R1250-3-1", 125, 111.21, 58, 134, 92),
    ("KOR70 R1250-3", 125, 133, 68, 146, 101),
    ("KOR70 R1500-4-2", 150, 141.85, 69, 170, 118),
    ("KOR70 R1500-4-1", 150, 153.2, 80, 183, 126),
    ("KOR70 R1750-4", 175, 173.59, 92, 194, 135),
    ("KOR70 R2000-5-2", 200, 199, 97, 223, 154),
    ("KOR70 R2000-5-1", 200, 203.51, 108, 235, 163),
    ("KOR70 R2500-5", 250, 222.95, 121, 250, 178),
    ("KOR70 R2500-6-2", 250, 236.15, 122, 275, 193),
    ("KOR70 R2500-6-1", 250, 246.38, 138, 287, 202),
    ("KOR70 R2500-6", 250, 260.64, 150, 300, 212),
]


DEFAULT_EFFICIENCY_4IN = 0.60


@dataclass(frozen=True)
class Model:
    code: str
    series: str
    hp: float
    bhp_max: float | None
    head_low_m: float  # at the highest flow of the range
    head_high_m: float  # at the lowest flow of the range
    head_bep_m: float
    q_min_lpm: float
    q_max_lpm: float
    q_bep_lpm: float
    diameter_in: int

    @property
    def name(self) -> str:
        return f"Altamira {self.code}"

    def _parabola(self) -> tuple[float, float, float]:
        (x0, y0), (x1, y1), (x2, y2) = ((self.q_min_lpm, self.head_high_m), (self.q_bep_lpm, self.head_bep_m),
                                        (self.q_max_lpm, self.head_low_m))
        d = (x0 - x1) * (x0 - x2) * (x1 - x2)
        a = (x2 * (y1 - y0) + x1 * (y0 - y2) + x0 * (y2 - y1)) / d
        b = (x2 * x2 * (y0 - y1) + x1 * x1 * (y2 - y0) + x0 * x0 * (y1 - y2)) / d
        c = (x1 * x2 * (x1 - x2) * y0 + x2 * x0 * (x2 - x0) * y1 + x0 * x1 * (x0 - x1) * y2) / d
        return a, b, c

    def head_m(self, q_lpm: float) -> float:
        a, b, c = self._parabola()
        return a * q_lpm * q_lpm + b * q_lpm + c

    def curve(self, points: int = 12) -> PumpCurve:
        """Head curve from zero flow to the end of the operating range. Below the
        range the head is held at the range's top head (a conservative shut-off:
        the real one is higher)."""
        pts = []
        top = self.head_high_m
        last = top
        for i in range(points + 1):
            q = self.q_max_lpm * i / points
            h = top if q <= self.q_min_lpm else min(self.head_m(q), last)
            last = h
            pts.append((q, max(h, 0.0)))
        return PumpCurve.from_head(self.name, pts)

    @property
    def efficiency(self) -> float:
        if self.bhp_max is None:
            return DEFAULT_EFFICIENCY_4IN
        hyd_kw = WATER_DENSITY * G * self.q_bep_lpm / 60000.0 * self.head_bep_m / 1000.0
        return max(0.4, min(0.80, hyd_kw / (self.bhp_max * 0.7457)))


def models() -> list[Model]:
    out = []
    for code, hp, bhp, lo, hi, bep in MODELS:
        s = code.split()[0]
        _, qmin, qmax, qbep, diam = SERIES[s]
        out.append(Model(code, s, hp, bhp, lo, hi, bep, qmin * 60, qmax * 60, qbep * 60, diam))
    return out


def find(code: str) -> Model:
    key = code.replace("Altamira", "").strip().upper()
    for m in models():
        if m.code.upper() == key:
            return m
    raise ValueError(f"No KOR model {code!r}")


def select(flow_lpm: float, head_m: float, count: int = 4, max_diameter_in: int | None = None) -> list[Model]:
    """Models whose operating range covers the flow and whose curve reaches the
    head there, smallest motor first, then the least excess head."""
    out = []
    for m in models():
        if not m.q_min_lpm <= flow_lpm <= m.q_max_lpm:
            continue
        if max_diameter_in is not None and m.diameter_in > max_diameter_in:
            continue
        if m.head_m(flow_lpm) < head_m:
            continue
        out.append(m)
    out.sort(key=lambda m: (m.hp, m.head_m(flow_lpm) - head_m))
    return out[:count]
