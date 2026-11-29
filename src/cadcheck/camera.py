"""Live station hardware: USB camera, the backlight panel (a tablet showing a page served by this PC),
and an optional USB/serial scale.

Camera   : OpenCV VideoCapture. A background thread keeps the newest frame, so a capture is never an old
           buffered picture. Focus and exposure are locked so the panel-on and panel-off photos match and
           the lens calibration stays valid.
Panel    : the tablet opens http://<this PC>:8765/panel full screen. The station sets it white or black; the
           tablet polls the state. Two photos (panel on, panel off) need no hand on the station.
Balance  : A&D EK-i style scales send lines like "ST,+00401.3  g" over USB serial; optional (pyserial).
FakeCamera: renders simulated station photos that follow the panel state, to test the live flow anywhere.
"""
from __future__ import annotations

import re
import threading
import time

import cv2
import numpy as np


class Panel:
    """Backlight state shared with the tablet page."""

    def __init__(self):
        self.state = "white"
        self.changed = time.monotonic()
        self.seen = float("-inf")  # last time the tablet asked: is a panel connected at all?

    def set(self, state: str):
        if state != self.state:
            self.state = state
            self.changed = time.monotonic()

    def poll(self) -> str:
        self.seen = time.monotonic()
        return self.state

    @property
    def connected(self) -> bool:
        return time.monotonic() - self.seen < 2.0


class Camera:
    def __init__(self, index: int = 0, width: int = 1920, height: int = 1080, exposure: float | None = None):
        backend = cv2.CAP_DSHOW if hasattr(cv2, "CAP_DSHOW") and __import__("os").name == "nt" else cv2.CAP_ANY
        self.cap = cv2.VideoCapture(index, backend)
        if not self.cap.isOpened():
            raise RuntimeError(f"camera {index} not found; check the USB cable or try --camera-index 1")
        self.cap.set(cv2.CAP_PROP_FRAME_WIDTH, width)
        self.cap.set(cv2.CAP_PROP_FRAME_HEIGHT, height)
        self.cap.set(cv2.CAP_PROP_AUTOFOCUS, 0)
        if exposure is not None:
            # manual exposure: DirectShow uses 0.25 = manual, V4L2 uses 1 = manual
            self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25 if backend == getattr(cv2, "CAP_DSHOW", -1) else 1)
            self.cap.set(cv2.CAP_PROP_EXPOSURE, exposure)
        self.frame, self.t = None, 0.0
        self.lock = threading.Lock()
        self.running = True
        threading.Thread(target=self._loop, daemon=True).start()

    def _loop(self):
        while self.running:
            ok, f = self.cap.read()
            if ok:
                with self.lock:
                    self.frame, self.t = f, time.monotonic()
            else:
                time.sleep(0.05)

    def latest(self) -> np.ndarray | None:
        with self.lock:
            return None if self.frame is None else self.frame.copy()

    def frame_after(self, t0: float, timeout: float = 3.0) -> np.ndarray:
        """The first frame exposed after t0 (e.g. after the panel changed), in greyscale."""
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            with self.lock:
                if self.frame is not None and self.t > t0:
                    return cv2.cvtColor(self.frame, cv2.COLOR_BGR2GRAY)
            time.sleep(0.01)
        raise RuntimeError("camera gave no new picture; is it still connected?")

    def lock_settings(self):
        """Freeze auto exposure/white balance at their current values (call once the white panel is on)."""
        exp = self.cap.get(cv2.CAP_PROP_EXPOSURE)
        self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 0.25)
        self.cap.set(cv2.CAP_PROP_AUTO_EXPOSURE, 1)
        self.cap.set(cv2.CAP_PROP_EXPOSURE, exp)
        self.cap.set(cv2.CAP_PROP_AUTO_WB, 0)

    def close(self):
        self.running = False
        self.cap.release()


class FakeCamera:
    """Simulated camera that follows the panel: white panel -> backlit photo, black panel -> room light only.
    `place(part_no)` puts a part on the simulated station."""

    def __init__(self, refs: dict, panel: Panel, seed: int = 1):
        from .experiment import CONDITIONS
        from .station import StationConfig
        self.refs, self.panel = refs, panel
        self.cfg = StationConfig(**CONDITIONS["realistic_twoshot"])
        self.rng = np.random.default_rng(seed)
        self.shot = None
        self.placed = None

    def place(self, part_no: str):
        from .station import shoot
        self.placed = part_no
        self.shot = shoot(self.refs[part_no], self.cfg, self.rng)

    def _img(self) -> np.ndarray:
        if self.shot is None:
            h, w = self.cfg.size_px
            return np.full((h, w), 225 if self.panel.state == "white" else 35, np.uint8)
        return self.shot.image if self.panel.state == "white" else self.shot.image_off

    def latest(self) -> np.ndarray:
        return cv2.cvtColor(self._img(), cv2.COLOR_GRAY2BGR)

    def frame_after(self, t0: float, timeout: float = 3.0) -> np.ndarray:
        return self._img().copy()

    @property
    def weight_g(self) -> float | None:
        return None if self.shot is None else self.shot.weight_g

    def close(self):
        pass


class Balance:
    """Reads a stable weight from an A&D-style scale over serial ('Q' = send weight now)."""

    LINE = re.compile(r"^(ST|US|OL),\s*([+-]?\d+(?:\.\d+)?)\s*(g|kg)?")

    def __init__(self, port: str, baud: int = 2400):
        import serial  # pyserial, only needed with a scale on USB
        self.ser = serial.Serial(port, baud, bytesize=7, parity="E", stopbits=1, timeout=1)

    def read(self, timeout: float = 3.0) -> float:
        end = time.monotonic() + timeout
        while time.monotonic() < end:
            self.ser.write(b"Q\r\n")
            m = self.LINE.match(self.ser.readline().decode(errors="ignore").strip())
            if m and m.group(1) == "ST":
                v = float(m.group(2))
                return v * 1000 if m.group(3) == "kg" else v
            time.sleep(0.2)
        raise RuntimeError("scale gave no stable weight; is the part still moving?")


def parse_scale_line(line: str) -> tuple[str, float] | None:
    m = Balance.LINE.match(line.strip())
    if not m:
        return None
    v = float(m.group(2))
    return m.group(1), v * 1000 if m.group(3) == "kg" else v
