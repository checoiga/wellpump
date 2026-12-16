"""Local web interface for wellpump.

    wellpump gui            # opens http://localhost:8765 in the browser

Standard library only: an HTTP server on the local machine serves one page
(static/index.html) and a small JSON API. Nothing leaves the computer.

API
---
GET  /                          the page
GET  /api/examples              {module: [example names]}
GET  /api/example/<module>/<n>  the example's configuration as JSON
POST /api/<module>              configuration JSON → {summary, warnings, report}
                                or 400 {error}
"""

from __future__ import annotations

import json
import re
import threading
import tomllib
import webbrowser
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib import resources
from pathlib import Path

from wellpump import __version__
from wellpump.pumping import well

EXAMPLES_DIR = Path(__file__).resolve().parents[3] / "examples"
EXAMPLE_FOLDERS = {"well": "pumping"}


# ---- calculations: configuration dict → result dict ------------------------------


def _card(label: str, value: str, status: str = "") -> dict:
    return {"label": label, "value": value, "status": status}


def calc_well(cfg: dict) -> dict:
    s = well.from_dict(cfg)
    q = s.design_flow_lpm
    best = well.recommend(s) if s.pump_candidates else None
    cards = [
        _card("Design flow", f"{q:.0f} L/min ({q / 60:.2f} L/s)"),
        _card("Total dynamic head", f"{s.tdh_m(q):.1f} m"),
        _card("Pumping level", f"{s.well.pumping_level_m(q):.1f} m"),
    ]
    if s.pump_candidates:
        cards.append(
            _card("Pump on the grid", best.name, "ok") if best else _card("Pump on the grid", "none fits", "bad")
        )
    warnings = []
    for curve, eff, hp in s.pump_candidates:
        c = well.check_pump(s, curve, eff, hp)
        warnings += [f"{c.name}: {w}" for w in c.warnings]
    r = well.solar_result(s)
    if r is not None:
        b = r.best
        if b is None:
            cards.append(_card("Solar", "no candidate reaches the volume", "bad"))
        else:
            kwp = b.strings.modules * r.module.power_w / 1000
            w = b.worst
            cards += [
                _card("Solar pump", f"{b.pump_name}", "ok"),
                _card("PV array", f"{b.strings.modules} × {r.module.power_w:g} W = {kwp:.1f} kWp "
                                  f"({b.strings.series} in series × {b.strings.parallel})"),
                _card(f"Worst month ({w.month})", f"{w.volume_m3:.1f} m³/day in {w.pumping_hours:.1f} h",
                      "ok" if w.volume_m3 >= r.design.daily_volume_m3 else "bad"),
                _card("Storage tank", f"{r.tank_m3:.0f} m³ ({r.design.autonomy_days:g} day autonomy)"),
            ]
    return {"summary": cards, "warnings": warnings, "report": well.render(s)}


CALCULATORS = {"well": calc_well}


def calculate(module: str, cfg: dict) -> tuple[int, dict]:
    """(HTTP status, body). Input mistakes come back as 400 with a readable message."""
    if module not in CALCULATORS:
        return HTTPStatus.NOT_FOUND, {"error": f"Unknown module {module!r}"}
    try:
        return HTTPStatus.OK, CALCULATORS[module](cfg)
    except KeyError as exc:
        return HTTPStatus.BAD_REQUEST, {"error": f"Missing value: {exc.args[0]}"}
    except TypeError as exc:
        missing = re.findall(r"'(\w+)'", str(exc)) if "missing" in str(exc) else []
        unexpected = re.search(r"unexpected keyword argument '(\w+)'", str(exc))
        if missing:
            return HTTPStatus.BAD_REQUEST, {"error": "Missing values: " + ", ".join(missing)}
        if unexpected:
            return HTTPStatus.BAD_REQUEST, {"error": f"Unknown input: {unexpected.group(1)}"}
        return HTTPStatus.BAD_REQUEST, {"error": str(exc)}
    except (ValueError, ZeroDivisionError) as exc:
        return HTTPStatus.BAD_REQUEST, {"error": str(exc) or exc.__class__.__name__}


def list_examples() -> dict[str, list[str]]:
    out = {}
    for module, folder in EXAMPLE_FOLDERS.items():
        d = EXAMPLES_DIR / folder
        out[module] = sorted(p.stem for p in d.glob("*.toml")) if d.is_dir() else []
    return out


def load_example(module: str, name: str) -> dict | None:
    folder = EXAMPLE_FOLDERS.get(module)
    if folder is None or not name.replace("_", "").isalnum():
        return None
    path = EXAMPLES_DIR / folder / f"{name}.toml"
    if not path.is_file():
        return None
    with open(path, "rb") as fh:
        return tomllib.load(fh)


# ---- HTTP ---------------------------------------------------------------------------


class Handler(BaseHTTPRequestHandler):
    server_version = "wellpump"

    def log_message(self, fmt: str, *args) -> None:  # keep the terminal quiet
        pass

    def _send(self, status: int, body: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(body)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(body)

    def _json(self, status: int, data: dict) -> None:
        self._send(status, json.dumps(data).encode("utf-8"), "application/json; charset=utf-8")

    def do_GET(self) -> None:  # noqa: N802
        path = self.path.split("?")[0]
        if path in ("/", "/index.html"):
            page = resources.files("wellpump.gui").joinpath("static/index.html").read_bytes()
            page = page.replace(b"__VERSION__", __version__.encode())
            self._send(HTTPStatus.OK, page, "text/html; charset=utf-8")
        elif path == "/api/examples":
            self._json(HTTPStatus.OK, list_examples())
        elif path.startswith("/api/example/"):
            parts = path.split("/")
            cfg = load_example(parts[3], parts[4]) if len(parts) == 5 else None
            if cfg is None:
                self._json(HTTPStatus.NOT_FOUND, {"error": "No such example"})
            else:
                self._json(HTTPStatus.OK, cfg)
        else:
            self._json(HTTPStatus.NOT_FOUND, {"error": "Not found"})

    def do_POST(self) -> None:  # noqa: N802
        path = self.path.split("?")[0]
        if not path.startswith("/api/"):
            self._json(HTTPStatus.NOT_FOUND, {"error": "Not found"})
            return
        length = int(self.headers.get("Content-Length", "0"))
        if length > 1_000_000:
            self._json(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, {"error": "Input too large"})
            return
        try:
            cfg = json.loads(self.rfile.read(length) or b"{}")
        except json.JSONDecodeError:
            self._json(HTTPStatus.BAD_REQUEST, {"error": "Body is not valid JSON"})
            return
        status, body = calculate(path[len("/api/"):], cfg)
        self._json(status, body)


def make_server(port: int = 8765) -> ThreadingHTTPServer:
    # Bind to localhost only: the tool is for the person at this computer.
    return ThreadingHTTPServer(("127.0.0.1", port), Handler)


def run(port: int = 8765, open_browser: bool = True) -> None:
    httpd = make_server(port)
    url = f"http://localhost:{httpd.server_address[1]}"
    print(f"wellpump is running at {url}  (Ctrl+C to stop)")
    if open_browser:
        threading.Timer(0.5, webbrowser.open, args=(url,)).start()
    try:
        httpd.serve_forever()
    except KeyboardInterrupt:
        print("\nStopped.")
    finally:
        httpd.server_close()
