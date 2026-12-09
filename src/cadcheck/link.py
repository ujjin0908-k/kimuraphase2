"""Weight-only link to Fuke's recognition (works before the LED panel arrives).

Fuke's camera names the part; this checks it against the instruction sheet and the scale, using the CAD
weight of the sheet's part. Two ways to call it, both local (no cloud):

  HTTP:  cadcheck link --cad-dir <CAD> [--step-g 10] [--scale-port COM3] [--port 8770]
         POST http://localhost:8770/check  {"sheet": "PN", "recognized": "PN", "weight_g": 401.3}
         (weight_g optional when the scale is connected) -> JSON verdict
  CLI:   cadcheck weigh --cad-dir <CAD> --sheet PN --recognized PN (--weight 401.3 | --scale-port COM3)

Rule (same spirit as the station gate; unsure -> HOLD, never a guess):
  camera's part != sheet's part                       -> STOP
  sheet's part has no CAD                             -> HOLD
  weight off by more than 5 x tolerance               -> STOP
  weight off by more than tolerance                   -> HOLD (oil, material, a near-twin?)
  weight fits, but another CAD's weight fits too      -> HOLD (only the outline / a person can tell)
  weight fits and no other CAD does                   -> OK
Tolerance = max(0.6 g, scale step) + 0.5 % of the CAD weight (density spread, oil).
Every check is appended to out/link_log.csv (part numbers: stays on this PC).
"""
from __future__ import annotations

import csv
import datetime as dt
import json
import os
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

from .weights import cad_weights, tolerance

LOG = os.path.join("out", "link_log.csv")


class WeightLink:
    def __init__(self, cad_dir: str, step_g: float = 10.0, scale_port: str | None = None, weights: dict | None = None):
        self.step_g = step_g
        self.w = weights if weights is not None else self._load(cad_dir)
        self.scale = None
        if scale_port:
            from .camera import Balance
            self.scale = Balance(scale_port)
        self.lock = threading.Lock()

    @staticmethod
    def _load(cad_dir: str) -> dict[str, float]:
        """CAD weight per part, cached per folder contents (out/link_weights.json)."""
        from .session import _signature
        os.makedirs("out", exist_ok=True)
        cache = os.path.join("out", "link_weights.json")
        sig = json.dumps(_signature(cad_dir, 0.0), ensure_ascii=False)
        if os.path.exists(cache):
            try:
                d = json.load(open(cache, encoding="utf-8"))
                if d.get("signature") == sig:
                    return d["weights"]
            except Exception:
                pass
        w = {pn: g for pn, (g, _mat, _ext) in cad_weights(cad_dir).items()}
        json.dump({"signature": sig, "weights": w}, open(cache, "w", encoding="utf-8"), ensure_ascii=False)
        return w

    def check(self, sheet: str, recognized: str | None, weight_g: float | None = None) -> dict:
        sheet = (sheet or "").strip()
        recognized = (recognized or "").strip() or None
        if weight_g is None:
            if self.scale is None:
                raise ValueError("no weight given and no scale connected")
            with self.lock:
                weight_g = self.scale.read()
        r = {"sheet": sheet, "recognized": recognized, "weight_g": round(float(weight_g), 1),
             "expected_g": None, "tolerance_g": None, "deviation_g": None, "also_fits": [], "reasons": []}
        if recognized and recognized != sheet:
            r["verdict"] = "STOP"
            r["reasons"].append(f"camera named {recognized}, the sheet says {sheet}")
        if sheet not in self.w:
            r.setdefault("verdict", "HOLD")
            r["reasons"].append(f"no CAD for {sheet}: a person checks")
            return self._log(r)
        exp = self.w[sheet]
        tol = tolerance(self.step_g, exp)
        dev = weight_g - exp
        r.update(expected_g=round(exp, 1), tolerance_g=round(tol, 1), deviation_g=round(dev, 1))
        if abs(dev) > 5 * tol:
            r["verdict"] = "STOP"
            r["reasons"].append(f"weight {weight_g:.1f} g, CAD {exp:.1f} g (off by {dev:+.1f} g, more than 5x the ±{tol:.1f} g tolerance)")
        elif abs(dev) > tol:
            r.setdefault("verdict", "HOLD")
            r["reasons"].append(f"weight off by {dev:+.1f} g (tolerance ±{tol:.1f} g): oil, material or a near-twin?")
        else:
            others = sorted(pn for pn, g in self.w.items() if pn != sheet and abs(weight_g - g) <= tolerance(self.step_g, g))
            r["also_fits"] = others
            if others:
                r.setdefault("verdict", "HOLD")
                r["reasons"].append(f"weight fits {sheet}, but also {', '.join(others[:3])}" + (" …" if len(others) > 3 else "")
                                    + ": the outline (LED panel) or a person decides")
            else:
                r.setdefault("verdict", "OK")
                r["reasons"].append(f"weight fits the CAD ({dev:+.1f} g, tolerance ±{tol:.1f} g) and no other CAD")
        return self._log(r)

    def _log(self, r: dict) -> dict:
        r["time"] = dt.datetime.now().isoformat(timespec="seconds")
        os.makedirs("out", exist_ok=True)
        new = not os.path.exists(LOG)
        with self.lock, open(LOG, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)
            if new:
                w.writerow(["time", "sheet", "recognized", "weight_g", "expected_g", "tolerance_g", "deviation_g", "verdict", "reasons"])
            w.writerow([r["time"], r["sheet"], r["recognized"] or "", r["weight_g"], r["expected_g"], r["tolerance_g"],
                        r["deviation_g"], r["verdict"], " | ".join(r["reasons"])])
        return r


def serve(link: WeightLink, port: int = 8770, host: str = "127.0.0.1"):
    class H(BaseHTTPRequestHandler):
        def _send(self, code: int, obj: dict):
            b = json.dumps(obj, ensure_ascii=False).encode("utf-8")
            self.send_response(code); self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)

        def do_GET(self):
            if self.path.startswith("/health"):
                return self._send(200, {"ok": True, "parts": len(link.w), "scale": link.scale is not None, "step_g": link.step_g})
            self._send(404, {"error": "use POST /check or GET /health"})

        def do_POST(self):
            if not self.path.startswith("/check"):
                return self._send(404, {"error": "use POST /check"})
            try:
                body = json.loads(self.rfile.read(int(self.headers.get("Content-Length") or 0)) or b"{}")
                w = body.get("weight_g")
                self._send(200, link.check(body.get("sheet", ""), body.get("recognized"), None if w in (None, "") else float(w)))
            except Exception as e:
                self._send(400, {"error": str(e)})

        def log_message(self, *a):
            pass

    srv = ThreadingHTTPServer((host, port), H)
    print(f"weight link: http://{host}:{port}/check  ({len(link.w)} CAD parts, scale {'on' if link.scale else 'off'}, step {link.step_g:g} g)")
    srv.serve_forever()
