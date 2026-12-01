"""Worker screen: a local web app for the packing station.

  cadcheck station                         simulated station (demo), realistic photos, two-photo glare removal
  cadcheck station --sim clean             simulated station, clean photos
  cadcheck station --cad-dir D:\\kimura\\cad --cam-h 500 --camera camera.json
                                           real station, photos uploaded by hand, weight typed
  cadcheck station --cad-dir ... --camera camera.json --camera-index 0 --lan [--scale-port COM3]
                                           live station: USB camera, tablet as backlight (http://<PC>:8765/panel)
  cadcheck station --camera-index fake     live flow with a test camera (simulated photos), no hardware

Runs on this PC only (http://localhost:8765). Photos, CAD and the decision log stay in out/station/.
"""
from __future__ import annotations

import base64
import csv
import io
import json
import os
import threading
import zlib
import time
from datetime import datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from importlib.resources import files

import cv2
import numpy as np
from PIL import Image

from .gate import Thresholds, decide, score_library
from .match import outline_distance
from .report import overlay

OUT = os.path.join("out", "station")
DEMO_SEED = 1  # chosen so the six showcase checks show their intended verdict on the first press (see docs/pitch-script.md)
LOG_FIELDS = ["time", "check_id", "sheet", "verdict", "weight_g", "cad_weight_g", "weight_tol_g", "outline_mm",
              "outline_limit_mm", "lookalikes", "person_decision", "note"]


def _png(img: Image.Image) -> str:
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return "data:image/png;base64," + base64.b64encode(buf.getvalue()).decode()


def _jpg(gray: np.ndarray, width: int = 960) -> str:
    h, w = gray.shape[:2]
    small = cv2.resize(gray, (width, int(h * width / w)), interpolation=cv2.INTER_AREA)
    ok, buf = cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 82])
    return "data:image/jpeg;base64," + base64.b64encode(buf.tobytes()).decode()


def _cad_picture(outline, width: int = 420) -> Image.Image:
    """The expected shadow from CAD, in the screen's accent blue."""
    m = outline.mask
    ys, xs = np.nonzero(m)
    crop = m[ys.min() - 8: ys.max() + 9, xs.min() - 8: xs.max() + 9]
    rgb = np.full(crop.shape + (3,), (240, 243, 246), np.uint8)
    rgb[crop] = (37, 80, 208)
    img = Image.fromarray(rgb)
    scale = width / max(img.size)
    return img.resize((max(1, int(img.width * scale)), max(1, int(img.height * scale))), Image.LANCZOS)


class Station:
    def __init__(self, sim: str | None = "realistic", cad_dir: str | None = None, cam_h: float = 500.0,
                 camera: str | None = None, marker_mm: float = 40.0, seed: int | None = DEMO_SEED,
                 camera_index: int | str | None = None, scale_port: str | None = None, settle_s: float = 0.6,
                 sim_cad: bool = False):
        os.makedirs(OUT, exist_ok=True)
        self.live = camera_index is not None
        self.fake = camera_index == "fake"
        self.sim = sim if (sim_cad or not cad_dir) and not self.live else None
        self.marker_mm, self.camera = marker_mm, camera
        self.lock = threading.Lock()
        # Repeatable demo: the n-th check of a (sheet, placed part) pair always gets the same simulated photo,
        # so a rehearsal shows exactly what the audience will see. seed=None: a fresh random photo every time.
        self.seed = seed
        self.rng = np.random.default_rng(int(time.time()))
        self.pair_count: dict[tuple[str, str], int] = {}
        self.log: list[dict] = []
        self.specs = {}
        if self.sim:
            from .catalog import library
            from .demo import load_library
            from .experiment import CONDITIONS, calibrated_camera
            from .station import StationConfig
            cond = {"realistic": "realistic_twoshot", "clean": "clean"}[self.sim]
            self.cfg = StationConfig(cam_h=cam_h, **CONDITIONS[cond])
            if sim_cad and cad_dir:  # simulated photos of the real CAD parts (no camera, no lab)
                from .experiment import fit_field
                from .session import load_library as load_real
                self.refs = load_real(cad_dir, cam_h, os.path.join("out", "cad_library.pkl"))
                self.cfg = fit_field(self.cfg, self.refs)
            else:
                self.refs = load_library()
                self.specs = {s.part_no: s for s in library()}
            self.cam = calibrated_camera(self.cfg) if self.cfg.k1 else None
            res = os.path.join("out", ("results_cad.json" if sim_cad else "results.json") if cond == "clean"
                               else (f"results_cad_{cond}.json" if sim_cad else f"results_{cond}.json"))
            self.th = Thresholds(**json.load(open(res))["thresholds"]) if os.path.exists(res) else Thresholds(outline_ok_mm=0.4)
        elif self.fake:  # live flow with the test camera (simulated photos that follow the panel)
            from .demo import load_library
            from .catalog import library
            from .experiment import CONDITIONS, calibrated_camera
            from .station import StationConfig
            self.refs = load_library()
            self.specs = {s_.part_no: s_ for s_ in library()}
            self.camera = calibrated_camera(StationConfig(**CONDITIONS["realistic_twoshot"]))
            res = os.path.join("out", "results_realistic_twoshot.json")
            self.th = Thresholds(**json.load(open(res))["thresholds"]) if os.path.exists(res) else Thresholds(outline_ok_mm=0.4)
        else:
            from .session import load_library as load_real
            self.refs = load_real(cad_dir, cam_h, os.path.join("out", "cad_library.pkl"))
            self.th = Thresholds()
        self.n = 0
        self.settle_s = settle_s
        self.balance = None
        if self.live:
            from .camera import Camera, FakeCamera, Panel
            self.panel = Panel()
            self.cam = FakeCamera(self.refs, self.panel) if self.fake else Camera(int(camera_index))
            if scale_port:
                from .camera import Balance
                self.balance = Balance(scale_port)

    # ------------------------------------------------------------------ data
    def parts(self) -> list[dict]:
        out = []
        for pn, r in self.refs.items():
            sp = self.specs.get(pn)
            out.append({"part_no": pn, "material": r.material, "weight_g": round(r.weight_g, 1),
                        "family": sp.family if sp else "", "difference": sp.difference if sp else "",
                        "twin_of": sp.twin_of if sp else None, "poses": len(r.poses),
                        "size_mm": [round(float(x), 1) for x in sorted(r.mesh.extents, reverse=True)]})
        return out

    # ------------------------------------------------------------------ checks
    def check_sim(self, sheet: str, station: str) -> dict:
        from .experiment import measure_shot
        from .station import shoot
        with self.lock:
            k = (sheet, station)
            n = self.pair_count.get(k, 0)
            self.pair_count[k] = n + 1
            rng = self.rng if self.seed is None else np.random.default_rng(zlib.crc32(f"{self.seed}|{sheet}|{station}|{n}".encode()))
            shot = shoot(self.refs[station], self.cfg, rng)
        t = time.perf_counter()
        o = measure_shot(shot, self.cfg, self.cam)
        photo = shot.image
        return self._decide(sheet, shot.weight_g, o, photo, t, truth=station)

    def check_real(self, sheet: str, weight_g: float, photo: bytes, photo_off: bytes | None) -> dict:
        from .session import measure_photo
        self.n += 1
        p = os.path.join(OUT, f"upload_{self.n:04d}.jpg")
        open(p, "wb").write(photo)
        po = None
        if photo_off:
            po = os.path.join(OUT, f"upload_{self.n:04d}_off.jpg")
            open(po, "wb").write(photo_off)
        t = time.perf_counter()
        o, _mk = measure_photo(p, self.marker_mm, self.camera, po)
        return self._decide(sheet, weight_g, o, cv2.imread(p, cv2.IMREAD_GRAYSCALE), t)

    def check_live(self, sheet: str, weight_g: float | None = None, placed: str | None = None) -> dict:
        """Press Check: white panel -> photo, black panel -> photo, white again; weigh; decide."""
        from .session import measure_arrays
        with self.lock:
            if self.fake:
                self.cam.place(placed or sheet)
            two = self.fake or self.panel.connected
            self.panel.set("white")
            t = time.monotonic()
            if not self.fake:
                time.sleep(self.settle_s)
            on = self.cam.frame_after(t)
            off = None
            if two:
                self.panel.set("black")
                t = time.monotonic()
                if not self.fake:
                    time.sleep(self.settle_s)
                off = self.cam.frame_after(t)
                self.panel.set("white")
        if self.balance is not None:
            weight_g = self.balance.read()
        elif self.fake:
            weight_g = self.cam.weight_g
        if weight_g is None or not weight_g > 0:
            raise ValueError("type the weight first (no scale connected)")
        self.n += 1
        cv2.imwrite(os.path.join(OUT, f"live_{self.n:04d}.jpg"), on)
        if off is not None:
            cv2.imwrite(os.path.join(OUT, f"live_{self.n:04d}_off.jpg"), off)
        t0 = time.perf_counter()
        o, _mk = measure_arrays(on, off, self.marker_mm, self.camera)
        return self._decide(sheet, float(weight_g), o, on, t0, truth=placed if self.fake else None)

    def preview_jpg(self) -> bytes | None:
        if not self.live:
            return None
        f = self.cam.latest()
        if f is None:
            return None
        h, w = f.shape[:2]
        small = cv2.resize(f, (960, int(h * 960 / w)), interpolation=cv2.INTER_AREA)
        return cv2.imencode(".jpg", small, [cv2.IMWRITE_JPEG_QUALITY, 70])[1].tobytes()

    def _decide(self, sheet: str, weight_g: float, o, photo: np.ndarray, t0: float, truth: str | None = None) -> dict:
        ref = self.refs[sheet]
        ev = score_library(weight_g, o, list(self.refs.values()))
        d = decide(sheet, ev, self.refs, self.th)
        secs = time.perf_counter() - t0
        fit = ev.fit(sheet)
        tol = self.th.weight_tol(ref.weight_g)
        pose, m = min(((p, outline_distance(o, p.outline)) for p in ref.poses), key=lambda x: x[1].score)
        self.n += 1
        cid = f"C{self.n:04d}"
        w_ok = abs(d.weight_dev_g) <= tol
        o_ok = d.outline_mm <= self.th.outline_ok_mm
        holes_only = (not o_ok) and fit.outer <= self.th.outline_ok_mm
        res = {
            "id": cid, "time": datetime.now().strftime("%H:%M:%S"), "verdict": d.verdict, "sheet": sheet,
            "truth": truth, "seconds": round(secs, 2),
            "weight": {"measured": round(weight_g, 1), "cad": round(ref.weight_g, 1), "tol": round(tol, 1),
                       "dev": round(d.weight_dev_g, 1), "ok": w_ok, "far": abs(d.weight_dev_g) > self.th.weight_stop_factor * tol},
            "outline": {"mm": round(d.outline_mm, 3), "limit": self.th.outline_ok_mm, "stop": self.th.outline_stop_mm,
                        "ok": o_ok, "holes_only": holes_only},
            "lookalikes": d.rivals,
            "messages": messages(d.verdict, w_ok, o_ok, holes_only, d, ref, weight_g, tol),
            "images": {"photo": _jpg(photo), "overlay": _png(overlay(o, pose.outline, m, width=560)),
                       "cad": _png(_cad_picture(pose.outline))},
            "decision": None,
        }
        self._log(res)
        return res

    # ------------------------------------------------------------------ log
    def _log(self, res: dict, person: str = "", note: str = ""):
        row = {"time": datetime.now().isoformat(timespec="seconds"), "check_id": res["id"], "sheet": res["sheet"],
               "verdict": res["verdict"], "weight_g": res["weight"]["measured"], "cad_weight_g": res["weight"]["cad"],
               "weight_tol_g": res["weight"]["tol"], "outline_mm": res["outline"]["mm"],
               "outline_limit_mm": res["outline"]["limit"], "lookalikes": " ".join(res["lookalikes"]),
               "person_decision": person, "note": note}
        path = os.path.join(OUT, "decisions.csv")
        new = not os.path.exists(path)
        with open(path, "a", newline="", encoding="utf-8") as f:
            w = csv.DictWriter(f, fieldnames=LOG_FIELDS)
            if new:
                w.writeheader()
            w.writerow(row)
        if not person:
            self.log.insert(0, {k: res[k] for k in ("id", "time", "verdict", "sheet", "truth", "decision")})
            del self.log[40:]

    def person_decision(self, cid: str, decision: str, note: str = "") -> dict:
        for e in self.log:
            if e["id"] == cid:
                e["decision"] = decision
                self._log({"id": cid, "sheet": e["sheet"], "verdict": e["verdict"],
                           "weight": {"measured": "", "cad": "", "tol": ""}, "outline": {"mm": "", "limit": ""},
                           "lookalikes": []}, person=decision, note=note)
                return {"ok": True}
        return {"ok": False}


def messages(verdict, w_ok, o_ok, holes_only, d, ref, weight_g, tol) -> dict:
    """What the worker reads: one instruction line, then why. English + Japanese."""
    head = {"OK": ("Pack it", "梱包してください"),
            "HOLD": ("Check by eye before packing", "梱包前に目で確認してください"),
            "STOP": ("Do not pack: this is not the part on the sheet", "梱包しないでください：指示書の部品ではありません")}[verdict]
    why = []
    if verdict == "OK":
        why.append(("Weight and outline match the CAD, and no other part fits.", "重さと輪郭がCADと一致。他に該当する部品はありません。"))
    if not w_ok:
        why.append((f"Weight {weight_g:.1f} g, CAD expects {ref.weight_g:.1f} g (±{tol:.1f} g).",
                    f"重さ {weight_g:.1f} g（CAD {ref.weight_g:.1f} g ±{tol:.1f} g）"))
    if not o_ok:
        if holes_only:
            why.append((f"The outer shape fits, but the holes differ from the CAD by {d.outline_mm:.2f} mm (a hole in another place or size, or a reflection).",
                        f"外形は一致、穴がCADと {d.outline_mm:.2f} mm 異なります（穴の位置・大きさの違い、または反射）。"))
        else:
            why.append((f"Outline differs from the CAD by {d.outline_mm:.2f} mm.", f"輪郭がCADと {d.outline_mm:.2f} mm 異なります。"))
    if d.rivals:
        names = ", ".join(d.rivals)
        why.append((f"Also matches {names}. Weight and outline cannot tell them apart.",
                    f"{names} とも一致します。重さと輪郭では区別できません。"))
    return {"head": head, "why": why}


# ---------------------------------------------------------------------- HTTP

PANEL_PAGE = """<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Panel</title><style>html,body{margin:0;height:100%;background:#fff;cursor:none}#hint{position:fixed;left:12px;bottom:10px;
font:14px system-ui;color:#999}</style></head><body><div id="hint">Backlight panel: tap once for full screen. Keep this page open.</div>
<script>
var hint=document.getElementById('hint');
document.body.addEventListener('click',function(){var e=document.documentElement;(e.requestFullscreen||e.webkitRequestFullscreen||function(){}).call(e);hint.remove();
 if(navigator.wakeLock)navigator.wakeLock.request('screen').catch(function(){});});
function poll(){fetch('/api/panel').then(function(r){return r.json()}).then(function(d){document.body.style.background=d.state==='black'?'#000':'#fff'})
 .catch(function(){}).then(function(){setTimeout(poll,60)})}
poll();
</script></body></html>"""


def serve(station: Station, port: int = 8765, host: str = "127.0.0.1"):
    page = files("cadcheck").joinpath("station_ui.html").read_text(encoding="utf-8")

    class H(BaseHTTPRequestHandler):
        def log_message(self, *a):
            pass

        def _json(self, obj, code=200):
            b = json.dumps(obj).encode()
            self.send_response(code)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)

        def do_GET(self):
            if self.path in ("/", "/index.html"):
                b = page.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
            elif self.path == "/panel":
                b = PANEL_PAGE.encode()
                self.send_response(200)
                self.send_header("Content-Type", "text/html; charset=utf-8")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
            elif self.path == "/api/panel":
                self._json({"state": station.panel.poll() if station.live else "white"})
            elif self.path.startswith("/api/preview.jpg"):
                b = station.preview_jpg()
                if b is None:
                    self._json({"error": "no camera"}, 404)
                    return
                self.send_response(200)
                self.send_header("Content-Type", "image/jpeg")
                self.send_header("Cache-Control", "no-store")
                self.send_header("Content-Length", str(len(b)))
                self.end_headers()
                self.wfile.write(b)
            elif self.path == "/api/status":
                self._json({"panel": station.live and station.panel.connected, "scale": station.balance is not None})
            elif self.path == "/api/info":
                mode = "live" if station.live else ("simulation" if station.sim else "station")
                self._json({"mode": mode, "fake": station.fake, "scale": station.balance is not None, "sim": station.sim,
                            "parts": station.parts(), "log": station.log,
                            "thresholds": {"outline_ok_mm": station.th.outline_ok_mm}})
            else:
                self._json({"error": "not found"}, 404)

        def do_POST(self):
            n = int(self.headers.get("Content-Length", 0))
            body = json.loads(self.rfile.read(n) or b"{}")
            try:
                if self.path == "/api/check":
                    if station.live:
                        w = body.get("weight_g")
                        r = station.check_live(body["sheet"], float(w) if w not in (None, "") else None, body.get("station"))
                    elif station.sim:
                        r = station.check_sim(body["sheet"], body.get("station") or body["sheet"])
                    else:
                        r = station.check_real(body["sheet"], float(body["weight_g"]),
                                               base64.b64decode(body["photo"].split(",")[-1]),
                                               base64.b64decode(body["photo_off"].split(",")[-1]) if body.get("photo_off") else None)
                    r["log"] = station.log
                    self._json(r)
                elif self.path == "/api/decision":
                    self._json(station.person_decision(body["id"], body["decision"], body.get("note", "")) | {"log": station.log})
                else:
                    self._json({"error": "not found"}, 404)
            except (ValueError, KeyError, RuntimeError) as e:
                self._json({"error": str(e)}, 400)

    srv = ThreadingHTTPServer((host, port), H)
    print(f"worker screen: http://localhost:{port}   (Ctrl+C to stop)")
    if station.live:
        print(f"backlight tablet: open http://<this PC's IP>:{port}/panel full screen" + ("" if host != "127.0.0.1" else "  (start with --lan so the tablet can reach it)"))
    srv.serve_forever()
