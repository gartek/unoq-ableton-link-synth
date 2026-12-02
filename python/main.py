# python/main.py
# Web Synthesizer Bridge — controls Pure Data via UDP from a full interactive Web UI
# (replaces physical Modulino buttons, knob, distance sensor, and IMU; remains compatible
# if physical Modulinos are ever connected).

import asyncio
import json
import os
import socket
import threading
import time

from fastapi import WebSocket, WebSocketDisconnect
from arduino.app_utils import App, Bridge
from arduino.app_bricks.web_ui import WebUI

_ui_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "ui")
ui = WebUI(assets_dir_path=_ui_dir)

# ── Config persistence ────────────────────────────────────────────────────────
_CONFIG_FILE = os.path.join(os.path.dirname(os.path.abspath(__file__)), "config.json")


def _default_udp_host() -> str:
    env_host = os.environ.get("HOST_IP")
    if env_host:
        return env_host
    if os.path.exists("/.dockerenv"):
        return "172.17.0.1"
    return "127.0.0.1"


_DEFAULT_CONFIG = {
    "udpHost":    _default_udp_host(),
    "udpPort":    7400,
    "udpEnabled": True,
}
config = dict(_DEFAULT_CONFIG)


def _load_config():
    try:
        with open(_CONFIG_FILE) as f:
            data = json.load(f)
        for k in _DEFAULT_CONFIG:
            if k in data and data[k] is not None:
                config[k] = data[k]
    except FileNotFoundError:
        pass
    except Exception as e:
        print(f"[config] load error: {e}", flush=True)


def _save_config():
    try:
        with open(_CONFIG_FILE, "w") as f:
            json.dump(config, f, indent=2)
    except Exception as e:
        print(f"[config] save error: {e}", flush=True)


_load_config()

# ── UDP sender ────────────────────────────────────────────────────────────────
_udp = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
_udp_lock = threading.Lock()


def _send_pd(msg: str):
    if not config.get("udpEnabled", True):
        return
    try:
        with _udp_lock:
            _udp.sendto((msg + "\n").encode(), (config["udpHost"], int(config["udpPort"])))
    except Exception as e:
        print(f"[udp] send error: {e}", flush=True)


# ── Synthesizer state ─────────────────────────────────────────────────────────
DRUM_TRACKS = ("kick", "snare", "hat", "clap")

PRESETS = {
    "house": {
        "kick":  [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0],
        "snare": [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0],
        "hat":   [1,0,1,0, 1,0,1,0, 1,0,1,0, 1,0,1,0],
        "clap":  [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0],
    },
    "techno": {
        "kick":  [1,0,0,0, 1,0,0,0, 1,0,0,0, 1,0,0,0],
        "snare": [0,0,0,0, 0,0,0,0, 0,0,0,0, 1,0,0,1],
        "hat":   [0,0,1,0, 0,0,1,0, 0,0,1,0, 0,0,1,1],
        "clap":  [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0],
    },
    "breakbeat": {
        "kick":  [1,0,0,0, 0,0,1,0, 0,0,1,0, 0,0,0,0],
        "snare": [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,1],
        "hat":   [1,1,1,0, 1,0,1,1, 1,0,1,0, 1,1,1,0],
        "clap":  [0,0,0,0, 0,0,0,0, 0,1,0,0, 1,0,0,0],
    },
    "hiphop": {
        "kick":  [1,0,0,0, 0,0,0,1, 1,0,1,0, 0,0,0,0],
        "snare": [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0],
        "hat":   [1,0,1,0, 1,0,1,1, 1,0,1,0, 1,0,1,0],
        "clap":  [0,0,0,0, 1,0,0,0, 0,0,0,0, 1,0,0,0],
    },
    "clear": {
        "kick":  [0]*16,
        "snare": [0]*16,
        "hat":   [0]*16,
        "clap":  [0]*16,
    },
}

def _load_link_conf() -> tuple[str, str]:
    peer, channel = "UNO-Q", "DIY-Synth"
    conf_path = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "link.conf")
    try:
        with open(conf_path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#") or "=" not in line:
                    continue
                k, v = line.split("=", 1)
                v = v.strip().strip('"').strip("'").replace(" ", "-")
                if k.strip() == "LINK_PEER" and v:
                    peer = v
                elif k.strip() == "LINK_CHANNEL" and v:
                    channel = v
    except FileNotFoundError:
        pass
    return peer, channel


_INIT_PEER, _INIT_CHANNEL = _load_link_conf()

synth_state = {
    "dsp": True,
    "playing": False,
    "tempo": 120.0,
    "link_enabled": True,
    "link_peers": 0,
    "link_publishing": True,
    "link_peer_name": _INIT_PEER,
    "link_channel": _INIT_CHANNEL,
    "current_step": -1,
    "mutes": {"kick": False, "snare": False, "hat": False, "clap": False},
    "patterns": {k: list(v) for k, v in PRESETS["house"].items()},
    "wave": 1,              # 0=sine, 1=saw, 2=square, 3=noise
    "cutoff": 1400.0,       # 200..6000 Hz
    "reso": 8.0,            # 1..25 Q
    "synth_vol": 0.45,      # 0..1
    "dist_mm": 380.0,       # 40..400 (> dist_thresh = silent)
    "dist_thresh": 345.0,   # 40..400 mm
    "master_vol": 0.45,     # 0..1 (perceptual taper in PD)
    "master_filter": 0.5,   # 0..1 (0.5 = flat)
    "xfx": 0,               # 0=wah freq, 1=wah Q, 2=master filter, 3=level, 4=off
    "yfx": 1,
    "xy": {"x": 0.0, "y": 0.0},
}

_state_lock = threading.Lock()
_TELEMETRY_PORT = 7401
_main_loop: asyncio.AbstractEventLoop | None = None
_last_telemetry_ts = 0.0


def _get_local_ip() -> str:
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect((config["udpHost"], int(config["udpPort"])))
        ip = s.getsockname()[0]
        s.close()
        return ip
    except Exception:
        return "127.0.0.1"


def _register_telemetry():
    ip = _get_local_ip()
    _send_pd(f"telemetry {ip} {_TELEMETRY_PORT}")


def _notify_mcu_led(playing: bool, tempo: int):
    try:
        Bridge.notify("set_led_state", bool(playing), int(round(tempo)))
    except Exception:
        pass


def sync_all_to_pd():
    with _state_lock:
        s = json.loads(json.dumps(synth_state))
    _register_telemetry()
    _send_pd(f"audio {1 if s['dsp'] else 0}")
    _send_pd(f"link_enable {1 if s.get('link_enabled', True) else 0}")
    _send_pd(f"wave {s['wave']}")
    _send_pd(f"cutoff {s['cutoff']:.1f}")
    _send_pd(f"reso {s['reso']:.2f}")
    _send_pd(f"synth_vol {s['synth_vol']:.3f}")
    _send_pd(f"dist_thresh {s['dist_thresh']:.1f}")
    _send_pd(f"dist 41 {s['dist_mm']:.1f}")
    _send_pd(f"master_vol {s['master_vol']:.3f}")
    _send_pd(f"master_filter {s['master_filter']:.3f}")
    _send_pd(f"xfx {s['xfx']}")
    _send_pd(f"yfx {s['yfx']}")
    for track in DRUM_TRACKS:
        _send_pd(f"mute {track} {1 if s['mutes'][track] else 0}")
        for idx, val in enumerate(s["patterns"][track]):
            _send_pd(f"pat {track} {idx} {int(val)}")
    _notify_mcu_led(s["playing"], s["tempo"])


def apply_synth_command(body: dict) -> dict:
    """Apply partial state updates or one-shot actions and forward them via UDP to Pure Data."""
    if not isinstance(body, dict):
        return {"ok": False, "error": "invalid payload"}

    led_changed = False

    with _state_lock:
        if "dsp" in body:
            val = bool(body["dsp"])
            synth_state["dsp"] = val
            _send_pd(f"audio {1 if val else 0}")

        if "link_enabled" in body:
            val = bool(body["link_enabled"])
            synth_state["link_enabled"] = val
            _send_pd(f"link_enable {1 if val else 0}")

        # Transport (playing) & tempo are controlled strictly by central Ableton Live via Link.

        if "mute" in body and isinstance(body["mute"], dict):
            for track, muted in body["mute"].items():
                if track in DRUM_TRACKS:
                    m = bool(muted)
                    synth_state["mutes"][track] = m
                    _send_pd(f"mute {track} {1 if m else 0}")

        if "step" in body and isinstance(body["step"], dict):
            track = body["step"].get("track")
            index = body["step"].get("index")
            val = body["step"].get("value")
            if track in DRUM_TRACKS and index is not None and 0 <= int(index) < 16:
                idx = int(index)
                v = 1 if val else 0
                synth_state["patterns"][track][idx] = v
                _send_pd(f"pat {track} {idx} {v}")

        if "preset" in body and body["preset"] in PRESETS:
            preset = PRESETS[body["preset"]]
            for track in DRUM_TRACKS:
                synth_state["patterns"][track] = list(preset[track])
                for idx, v in enumerate(preset[track]):
                    _send_pd(f"pat {track} {idx} {int(v)}")

        if body.get("fill"):
            _send_pd("fill")

        if "wave" in body:
            w = max(0, min(3, int(body["wave"])))
            synth_state["wave"] = w
            _send_pd(f"wave {w}")

        if "cutoff" in body:
            c = max(200.0, min(6000.0, float(body["cutoff"])))
            synth_state["cutoff"] = round(c, 1)
            _send_pd(f"cutoff {c:.1f}")

        if "reso" in body:
            q = max(1.0, min(25.0, float(body["reso"])))
            synth_state["reso"] = round(q, 2)
            _send_pd(f"reso {q:.2f}")

        if "synth_vol" in body:
            v = max(0.0, min(1.0, float(body["synth_vol"])))
            synth_state["synth_vol"] = round(v, 3)
            _send_pd(f"synth_vol {v:.3f}")

        if "dist_thresh" in body:
            t = max(40.0, min(400.0, float(body["dist_thresh"])))
            synth_state["dist_thresh"] = round(t, 1)
            _send_pd(f"dist_thresh {t:.1f}")

        if "dist_mm" in body:
            mm = max(40.0, min(400.0, float(body["dist_mm"])))
            synth_state["dist_mm"] = round(mm, 1)
            _send_pd(f"dist 41 {mm:.1f}")

        if "master_vol" in body:
            v = max(0.0, min(1.0, float(body["master_vol"])))
            synth_state["master_vol"] = round(v, 3)
            _send_pd(f"master_vol {v:.3f}")

        if "master_filter" in body:
            f = max(0.0, min(1.0, float(body["master_filter"])))
            synth_state["master_filter"] = round(f, 3)
            _send_pd(f"master_filter {f:.3f}")

        if "xfx" in body:
            x = max(0, min(4, int(body["xfx"])))
            synth_state["xfx"] = x
            _send_pd(f"xfx {x}")

        if "yfx" in body:
            y = max(0, min(4, int(body["yfx"])))
            synth_state["yfx"] = y
            _send_pd(f"yfx {y}")

        if "xy" in body and isinstance(body["xy"], dict):
            # Virtual Movement / IMU pad: x, y in [-1.0, 1.0] → sent as g×100 integers
            x = max(-1.0, min(1.0, float(body["xy"].get("x", 0.0))))
            y = max(-1.0, min(1.0, float(body["xy"].get("y", 0.0))))
            synth_state["xy"] = {"x": round(x, 3), "y": round(y, 3)}
            # Update mirrored state fields according to current xfx/yfx routing
            for axis_val, target in ((x, synth_state["xfx"]), (y, synth_state["yfx"])):
                norm = (axis_val + 1.0) / 2.0
                if target == 0:
                    synth_state["cutoff"] = round(200.0 * (30.0 ** norm), 1)
                elif target == 1:
                    synth_state["reso"] = round(1.0 + norm * 24.0, 2)
                elif target == 2:
                    synth_state["master_filter"] = round(norm, 3)
                elif target == 3:
                    synth_state["synth_vol"] = round(0.1 + norm * 0.9, 3)
            _send_pd(f"move 106 {int(x * 100)} {int(y * 100)} 0")

        if "note" in body:
            midi = max(24, min(96, int(body["note"])))
            _send_pd(f"note {midi}")

        playing_now = synth_state["playing"]
        tempo_now = synth_state["tempo"]

    if led_changed:
        _notify_mcu_led(playing_now, tempo_now)

    return {"ok": True}


# ── Optional Audio Self-Test (plays a short synth arpeggio) ───────────────────
def _play_test_sequence():
    _send_pd("audio 1")
    with _state_lock:
        synth_state["dsp"] = True
        if synth_state["master_vol"] < 0.05:
            synth_state["master_vol"] = 0.35
            _send_pd("master_vol 0.350")
        else:
            _send_pd(f"master_vol {synth_state['master_vol']:.3f}")
        if synth_state["synth_vol"] < 0.05:
            synth_state["synth_vol"] = 0.40
            _send_pd("synth_vol 0.400")
        else:
            _send_pd(f"synth_vol {synth_state['synth_vol']:.3f}")
        _send_pd(f"wave {synth_state['wave']}")
        _send_pd(f"cutoff {synth_state['cutoff']:.1f}")
        _send_pd(f"reso {synth_state['reso']:.2f}")
    for midi in (60, 63, 67, 72):
        _send_pd(f"note {midi}")
        time.sleep(0.18)


# ── Legacy physical Bridge event handlers (optional compatibility) ────────────
devices = {}


def on_btn_event(addr: int, b0: bool, b1: bool, b2: bool):
    _send_pd(f"btn {addr} {int(b0)} {int(b1)} {int(b2)}")
    devices[f"{addr:02x}"] = {"type": "buttons", "addr": addr, "b0": bool(b0), "b1": bool(b1), "b2": bool(b2)}


def on_knob_event(addr: int, delta: int, pressed: bool):
    _send_pd(f"knob {addr} {delta} {int(pressed)}")
    devices[f"{addr:02x}"] = {"type": "knob", "addr": addr, "delta": delta, "pressed": bool(pressed)}


def on_dist_event(addr: int, mm: float):
    _send_pd(f"dist {addr} {mm:.1f}")
    devices[f"{addr:02x}"] = {"type": "distance", "addr": addr, "mm": round(mm, 1)}


def on_imu_event(addr: int, ax: float, ay: float, az: float,
                 roll: float, pitch: float, yaw: float):
    _send_pd(f"move {addr} {int(ax*100)} {int(ay*100)} {int(az*100)}")
    devices[f"{addr:02x}"] = {"type": "movement", "addr": addr, "ax": round(ax, 3), "ay": round(ay, 3), "az": round(az, 3)}


Bridge.provide("btn_event",  on_btn_event)
Bridge.provide("knob_event", on_knob_event)
Bridge.provide("dist_event", on_dist_event)
Bridge.provide("imu_event",  on_imu_event)


# ── Native WebSocket for low-latency real-time UI control ─────────────────────
_ws_clients: set[WebSocket] = set()


async def _broadcast_payload(payload: str, exclude: WebSocket | None = None):
    if not _ws_clients:
        return
    dead = []
    for ws in list(_ws_clients):
        if ws is exclude:
            continue
        try:
            await ws.send_text(payload)
        except Exception:
            dead.append(ws)
    for ws in dead:
        _ws_clients.discard(ws)


async def _broadcast_state(exclude: WebSocket | None = None):
    if not _ws_clients:
        return
    with _state_lock:
        payload = json.dumps({"type": "state", "synth": synth_state, "config": config})
    await _broadcast_payload(payload, exclude=exclude)


def _push_ws_from_thread(payload_obj: dict):
    loop = _main_loop
    if loop is None or not _ws_clients:
        return
    try:
        payload = json.dumps(payload_obj)
        asyncio.run_coroutine_threadsafe(_broadcast_payload(payload), loop)
    except Exception:
        pass


@ui.app.websocket("/ws")
async def synth_websocket(ws: WebSocket):
    global _main_loop
    _main_loop = asyncio.get_running_loop()
    await ws.accept()
    _ws_clients.add(ws)
    _register_telemetry()
    try:
        with _state_lock:
            init_payload = json.dumps({"type": "state", "synth": synth_state, "config": config})
        await ws.send_text(init_payload)
        while True:
            raw = await ws.receive_text()
            try:
                msg = json.loads(raw)
            except Exception:
                continue
            action = msg.get("action")
            if action == "sync":
                sync_all_to_pd()
            elif action == "test_audio":
                threading.Thread(target=_play_test_sequence, daemon=True).start()
            else:
                apply_synth_command(msg)
                # Broadcast to any other connected browsers
                if len(_ws_clients) > 1:
                    await _broadcast_state(exclude=ws)
    except WebSocketDisconnect:
        pass
    except Exception as e:
        print(f"[ws] error: {e}", flush=True)
    finally:
        _ws_clients.discard(ws)


# ── REST API ──────────────────────────────────────────────────────────────────
def get_state():
    with _state_lock:
        s = json.loads(json.dumps(synth_state))
    return {"ok": True, "config": config, "synth": s, "devices": devices}


def post_synth(body: dict):
    res = apply_synth_command(body)
    with _state_lock:
        s = json.loads(json.dumps(synth_state))
    return {**res, "synth": s}


def post_sync():
    sync_all_to_pd()
    return {"ok": True}


def post_test_audio():
    threading.Thread(target=_play_test_sequence, daemon=True).start()
    return {"ok": True}


def post_config(body: dict):
    if "udpHost" in body:
        config["udpHost"] = str(body["udpHost"]).strip()
    if "udpPort" in body:
        try:
            config["udpPort"] = int(body["udpPort"])
        except Exception:
            pass
    if "udpEnabled" in body:
        config["udpEnabled"] = bool(body["udpEnabled"])
    _save_config()
    return {"ok": True, "config": config}


ui.expose_api("GET",  "/api/state",      get_state)
ui.expose_api("POST", "/api/synth",      post_synth)
ui.expose_api("POST", "/api/sync",       post_sync)
ui.expose_api("POST", "/api/test_audio", post_test_audio)
ui.expose_api("POST", "/api/config",     post_config)


# ── Live Telemetry from Pure Data (Ableton Link BPM, Play/Stop, Peers, Step) ──
def _telemetry_listener():
    global _last_telemetry_ts
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    try:
        sock.bind(("0.0.0.0", _TELEMETRY_PORT))
    except Exception as e:
        print(f"[telemetry] bind error on {_TELEMETRY_PORT}: {e}", flush=True)
        return
    print(f"[telemetry] listening on UDP :{_TELEMETRY_PORT}", flush=True)
    while True:
        try:
            data, _ = sock.recvfrom(2048)
        except Exception:
            continue
        _last_telemetry_ts = time.time()
        text = data.decode("utf-8", errors="ignore")
        for raw_line in text.replace(";", "\n").splitlines():
            parts = raw_line.strip().split()
            if len(parts) < 2:
                continue
            key, val = parts[0], parts[1]
            led_update = None
            link_changed = False
            step_val = None
            with _state_lock:
                if key == "link_tempo":
                    try:
                        bpm = round(float(val), 1)
                        if bpm != synth_state["tempo"]:
                            synth_state["tempo"] = bpm
                            link_changed = True
                            led_update = (synth_state["playing"], bpm)
                    except ValueError:
                        pass
                elif key == "link_play":
                    try:
                        pl = float(val) > 0.5
                        if pl != synth_state["playing"]:
                            synth_state["playing"] = pl
                            if not pl:
                                synth_state["current_step"] = -1
                            link_changed = True
                            led_update = (pl, synth_state["tempo"])
                    except ValueError:
                        pass
                elif key == "link_peers":
                    try:
                        peers = int(float(val))
                        if peers != synth_state["link_peers"]:
                            synth_state["link_peers"] = peers
                            link_changed = True
                    except ValueError:
                        pass
                elif key == "link_pub":
                    try:
                        pub = float(val) > 0.5
                        if pub != synth_state["link_publishing"]:
                            synth_state["link_publishing"] = pub
                            link_changed = True
                    except ValueError:
                        pass
                elif key == "link_ch":
                    ch = " ".join(parts[1:])
                    if ch != synth_state["link_channel"]:
                        synth_state["link_channel"] = ch
                        link_changed = True
                elif key == "link_peer":
                    pn = " ".join(parts[1:])
                    if pn != synth_state["link_peer_name"]:
                        synth_state["link_peer_name"] = pn
                        link_changed = True
                elif key == "link_step":
                    try:
                        st = int(float(val)) % 16
                        synth_state["current_step"] = st
                        step_val = st
                    except ValueError:
                        pass

                if link_changed:
                    link_snapshot = {
                        "type": "link",
                        "tempo": synth_state["tempo"],
                        "playing": synth_state["playing"],
                        "link_peers": synth_state["link_peers"],
                        "link_publishing": synth_state["link_publishing"],
                        "link_enabled": synth_state["link_enabled"],
                        "link_peer_name": synth_state["link_peer_name"],
                        "link_channel": synth_state["link_channel"],
                        "current_step": synth_state["current_step"],
                    }
            if led_update is not None:
                _notify_mcu_led(*led_update)
            if link_changed:
                _push_ws_from_thread(link_snapshot)
            elif step_val is not None:
                _push_ws_from_thread({"type": "step", "step": step_val})


# Sync initial synth state shortly after startup & keep telemetry attached if PD restarts
def _startup_sync():
    time.sleep(1.5)
    sync_all_to_pd()
    while True:
        time.sleep(4.0)
        if time.time() - _last_telemetry_ts > 3.5:
            _register_telemetry()


threading.Thread(target=_telemetry_listener, daemon=True).start()
threading.Thread(target=_startup_sync, daemon=True).start()

App.run()
