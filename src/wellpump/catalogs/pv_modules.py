"""PV modules from public datasheets.

Connera BFC (bifacial n-type): STC and NOCT values as published. The NOCT
cell temperature is not printed; it follows from the sheet's own numbers
(NOCT power = STC power × 0.8 × (1 + γ·(T_NOCT − 25))): about 44 °C.
"""

from __future__ import annotations

# name: (Pmax W, Vmp V, Voc V, γ Pmax 1/°C, β Voc 1/°C, NOCT °C)
MODULES = {
    "CONNERA-630BFC": (630.0, 41.02, 49.48, -0.00290, -0.00250, 44.0),
    "CONNERA-645BFC": (645.0, 40.96, 49.25, -0.002482, -0.00259, 44.0),
}


def module_kwargs(name: str) -> dict:
    key = name.strip().upper()
    if key not in MODULES:
        raise ValueError(f"Unknown module {name!r}; known: {', '.join(MODULES)}")
    p, vmp, voc, g, b, noct = MODULES[key]
    return dict(name=key, power_w=p, vmp_v=vmp, voc_v=voc, gamma_pmax_per_c=g, beta_voc_per_c=b, noct_c=noct)
