"""Live station flow without hardware: the test camera follows the panel (white/black) like a real one."""
from cadcheck.camera import Panel, parse_scale_line


def test_scale_line_parsing():
    assert parse_scale_line("ST,+00401.3  g") == ("ST", 401.3)
    assert parse_scale_line("US,+00401.1  g")[0] == "US"      # unstable reading
    assert parse_scale_line("ST,+0.4013 kg") == ("ST", 401.3)
    assert parse_scale_line("garbage") is None


def test_panel_state_and_connection():
    p = Panel()
    assert not p.connected
    assert p.poll() == "white" and p.connected
    p.set("black")
    assert p.poll() == "black"


def test_live_check_with_test_camera():
    from cadcheck.station_app import Station
    st = Station(None, camera_index="fake")
    r = st.check_live("SH-101", placed="SH-101")
    assert r["verdict"] in ("OK", "HOLD")
    assert st.panel.state == "white"            # back to white after the panel-off photo
    r = st.check_live("SH-101", placed="SH-101A")  # aluminium copy
    assert r["verdict"] == "STOP"
    assert st.preview_jpg()[:2] == b"\xff\xd8"  # JPEG preview for the screen
