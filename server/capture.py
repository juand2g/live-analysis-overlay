"""TESTIGO — captura MIDI + audio, analiza y transmite por WebSocket + timeline.

Uso:
    python capture.py                  # auto-detecta FLX10 y dispositivo de audio
    python capture.py --list           # lista puertos MIDI y dispositivos de audio
    python capture.py --midi "DDJ-FLX10" --device 3
"""
from __future__ import annotations

import argparse
import json
import queue
import threading
import time
from datetime import datetime

import config
import midi as midi_mod
import audio as audio_mod
import analyzer as analyzer_mod
import ws as ws_mod
import hidreader as hid_mod


class TimelineLogger:
    """Escribe eventos JSON-lines a disco de forma thread-safe."""

    def __init__(self, path):
        self._lock = threading.Lock()
        self._f = open(path, "a", encoding="utf-8")

    def write(self, ev: dict):
        with self._lock:
            self._f.write(json.dumps(ev, ensure_ascii=False) + "\n")
            self._f.flush()

    def close(self):
        self._f.close()


def _control_badge(ev):
    """Badge con valor para un control continuo."""
    label = ev.get("label") or ""
    v = ev.get("value")
    if v is None:
        return None
    if label.startswith("channel_fader"):
        return f"FADER {label[-1]} {round(v / 127 * 100)}%"
    if label.startswith("eq_"):
        band = label[3:].rstrip("0123456789").upper()
        deck = label[-1]
        s = (v - 64) / 64
        return f"EQ {band} {deck} {'+' if s >= 0 else ''}{round(s, 2)}"
    if label == "crossfader":
        pos = "C" if abs(v - 64) < 12 else ("L" if v < 64 else "R")
        return f"CROSSFADER {pos}"
    if label.startswith("filter"):
        s = (v - 64) / 64
        return f"COLOR FX {'+' if s >= 0 else ''}{round(s, 2)}"
    if label.startswith("tempo"):
        return f"TEMPO {label[-1]} {v}"
    if label.startswith("trim"):
        return f"TRIM {label[-1]} {round(v / 127 * 100)}%"
    if label.startswith("beatfx_knob"):
        return f"BEAT FX {round(v / 127 * 100)}%"
    return None


def main():
    ap = argparse.ArgumentParser(description="TESTIGO capturador")
    ap.add_argument("--list", action="store_true", help="lista puertos MIDI y dispositivos de audio")
    ap.add_argument("--midi", default=None, help="nombre del puerto MIDI")
    ap.add_argument("--device", default=None, type=int, help="índice del dispositivo de audio")
    ap.add_argument("--host", default=config.WS_HOST)
    ap.add_argument("--port", default=config.WS_PORT, type=int)
    args = ap.parse_args()

    if args.list:
        print("== Puertos MIDI ==")
        for n in midi_mod.list_input_ports():
            print(" -", n)
        print("\n== Dispositivos de audio ==")
        print(audio_mod.list_devices())
        return

    # ---- WebSocket ----
    obs_cfg = None
    if config.OBS_ENABLED:
        obs_cfg = {"host": config.OBS_HOST, "port": config.OBS_PORT, "password": config.OBS_PASSWORD}
    bc = ws_mod.Broadcaster(args.host, args.port, obs_config=obs_cfg)
    bc.start()
    time.sleep(0.3)

    # ---- Timeline ----
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = config.LOGS_DIR / f"session-{datetime.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
    logger = TimelineLogger(log_path)
    print(f"[log] {log_path}")

    mapping = config.load_mapping()
    detector = analyzer_mod.TrickDetector()

    # ---- MIDI (con watchdog: reconecta si la FLX10 se apaga y vuelve a encender) ----
    midi_state = {"ok": False, "port": None}
    pad_state = {1: "hotcue", 2: "hotcue", 3: "hotcue", 4: "hotcue"}
    colorfx_state = {"name": None, "on": False}
    beatfx_state = {"name": None, "on": False}
    badge_cooldown = {}

    def emit_control_badge(ev):
        if ev.get("kind") != "cc" or ev.get("value") is None:
            return
        name = _control_badge(ev)
        if not name:
            return
        key = ev.get("label") or name
        now = time.time()
        if now - badge_cooldown.get(key, 0) >= 0.35:
            badge_cooldown[key] = now
            trick = {"type": "trick", "t": round(now, 3), "name": name, "label": name}
            bc.broadcast(trick)
            logger.write(trick)

    def on_midi(msg):
        ev = midi_mod.midi_to_event(msg, time.time(), mapping)
        # tipo de Sound Color FX (botón) — con estado on/off (toggle)
        if ev.get("colorfx_name"):
            name = ev["colorfx_name"]
            if colorfx_state["name"] == name:
                colorfx_state["on"] = not colorfx_state["on"]
            else:
                colorfx_state["name"] = name
                colorfx_state["on"] = True
            cfx = {"type": "colorfx", "name": name, "on": colorfx_state["on"], "code": ev.get("note"), "t": ev.get("t")}
            bc.broadcast(cfx)
            logger.write(cfx)
        # Beat FX On/Off (nota 70 en canal 4)
        if ev.get("kind") == "note_on" and ev.get("channel") == 4 and ev.get("note") == 70 and ev.get("velocity", 0) > 0:
            beatfx_state["on"] = not beatfx_state["on"]
            bfx = {"type": "beatfx", "name": beatfx_state["name"], "on": beatfx_state["on"], "t": ev.get("t")}
            bc.broadcast(bfx)
            logger.write(bfx)
        # Beat FX (botón de efecto)
        if ev.get("beatfx_name"):
            beatfx_state["name"] = ev["beatfx_name"]
            bfx = {"type": "beatfx", "name": ev["beatfx_name"], "on": beatfx_state["on"], "t": ev.get("t")}
            bc.broadcast(bfx)
            logger.write(bfx)
            ev["beatfx_on"] = beatfx_state["on"]
        # actualiza el modo de pad activo (por deck); re-etiqueta las pulsaciones de pad
        if ev.get("pad_mode"):
            deck = int(ev.get("channel") or 0) + 1
            pad_state[deck] = ev["pad_mode"]
        elif ev.get("label", "").startswith("pad") and ev.get("kind") == "note_on" and ev.get("velocity", 0) > 0:
            deck = int(ev["label"][3:])
            note = ev.get("note") or 0
            mode = pad_state.get(deck, "hotcue")
            # infiere el modo por rango de nota (los pads cambian de nota según el modo)
            if 32 <= note <= 39:
                mode = "beatjump"
                pad_state[deck] = "beatjump"
            elif 40 <= note <= 47:
                mode = "sampler"
                pad_state[deck] = "sampler"
            fx = ev.get("pad_fx")
            if mode == "padfx" and fx:
                ev["label"] = f"padfx_{fx}"
            elif mode == "hotcue":
                num = note - 15
                ev["label"] = f"hotcue{num}"
            elif mode == "beatjump" and ev.get("beatjump"):
                ev["label"] = f"beatjump_{ev['beatjump']}"
            else:
                ev["label"] = f"{mode}{deck}"
        bc.broadcast(ev)
        logger.write(ev)
        for trick in detector.on_midi(ev, time.time()):
            bc.broadcast(trick)
            logger.write(trick)
        emit_control_badge(ev)

    def midi_watchdog():
        opened = False
        while True:
            try:
                name = args.midi or midi_mod.find_port(config.MIDI_PORT_HINT)
            except Exception:
                name = None
            if name:
                if not opened:
                    try:
                        midi_state["port"] = midi_mod.open_port(name, on_midi)
                        opened = True
                        midi_state["ok"] = True
                        print(f"[midi] {name}")
                    except Exception as e:
                        print(f"[midi] reintentando abrir '{name}': {e}")
            else:
                if opened:
                    print("[midi] puerto perdido (¿FLX10 apagada?). Reintentando…")
                opened = False
                midi_state["ok"] = False
                midi_state["port"] = None
            time.sleep(3)

    threading.Thread(target=midi_watchdog, daemon=True).start()

    # ---- HID (crossfader, jogs + backspin + scratch) ----
    backspin = {"samples": [], "threshold": 8, "window": 0.4, "avg_delta": 1.0}
    scratch_state = {1: {"sign": 0, "reversals": 0, "last_t": 0.0},
                     2: {"sign": 0, "reversals": 0, "last_t": 0.0}}

    def on_hid(ev):
        bc.broadcast(ev)
        logger.write(ev)
        if ev.get("type") == "midi":
            for trick in detector.on_midi(ev, time.time()):
                bc.broadcast(trick)
                logger.write(trick)
            emit_control_badge(ev)
        elif ev.get("type") == "hid" and ev.get("kind") == "jog":
            t = ev.get("t", time.time())
            delta = ev.get("value", 0)
            deck = ev.get("deck", 1)

            # estado de dirección (reversals) para distinguir scratch de backspin
            st = scratch_state.get(deck)
            if st is None:
                st = scratch_state[deck] = {"sign": 0, "reversals": 0, "last_t": 0.0}
            if t - st["last_t"] > 0.6:
                st["reversals"] = 0
                st["sign"] = 0
            st["last_t"] = t
            if abs(delta) >= 2:
                sign = 1 if delta > 0 else -1
                if st["sign"] != 0 and sign != st["sign"]:
                    st["reversals"] += 1
                st["sign"] = sign

            # acumulación para backspin
            backspin["avg_delta"] = 0.9 * backspin["avg_delta"] + 0.1 * abs(delta)
            s = backspin["samples"]
            s.append((t, delta))
            cutoff = t - backspin["window"]
            backspin["samples"] = [x for x in s if x[0] >= cutoff]
            total = sum(d for _, d in backspin["samples"])
            thr = max(8.0, 10.0 * backspin["avg_delta"])

            if st["reversals"] >= 3:
                # scratch (alternancia rápida)
                st["reversals"] = 0
                st["sign"] = 0
                backspin["samples"] = []
                tr = {"type": "trick", "t": round(t, 3), "name": "SCRATCH", "deck": deck, "label": "SCRATCH"}
                bc.broadcast(tr)
                logger.write(tr)
            elif total <= -thr and st["reversals"] < 2:
                # backspin (movimiento sostenido atrás, sin alternancia)
                backspin["samples"] = []
                backspin["avg_delta"] = 1.0
                st["reversals"] = 0
                tr = {"type": "trick", "t": round(t, 3), "name": "BACKSPIN", "deck": deck, "label": "BACKSPIN"}
                bc.broadcast(tr)
                logger.write(tr)

    try:
        hid_reader = hid_mod.HidReader(on_hid)
        hid_reader.start()
        print("[hid] leyendo FLX10 (crossfader / Color FX / jogs)")
    except Exception as e:
        print(f"[hid] no disponible: {e}")

    # ---- Audio + análisis ----
    audio_ok = False
    q: queue.Queue = queue.Queue()
    src = audio_mod.AudioSource(
        device=args.device if args.device is not None else config.AUDIO_DEVICE,
        samplerate=config.AUDIO_SAMPLERATE,
        blocksize=config.AUDIO_BLOCKSIZE,
        channels=config.AUDIO_CHANNELS,
        q=q,
    )
    try:
        src.start()
        audio_ok = True
        print("[audio] ok")
    except Exception as e:
        print(f"[audio] error: {e}")

    beat = analyzer_mod.BeatAnalyzer()
    last_status = 0.0

    print("[run] Ctrl+C para terminar")
    try:
        while True:
            kind, t, val = q.get()
            if kind == "audio":
                is_beat = beat.process(t, val)
                if is_beat:
                    ev = {"type": "beat", "t": round(t, 3),
                          "bpm": round(beat.bpm, 1), "energy": round(beat.energy, 3)}
                    bc.broadcast(ev)
                    logger.write(ev)
                if t - last_status > 1.0:
                    last_status = t
                    ev = {"type": "status", "t": round(t, 3),
                          "bpm": round(beat.bpm, 1), "energy": round(beat.energy, 3),
                          "midi": midi_state["ok"], "audio": audio_ok, "recording": True}
                    bc.broadcast(ev)
                    logger.write(ev)
    except KeyboardInterrupt:
        pass
    finally:
        src.stop()
        logger.close()
        print(f"\n[fin] timeline guardado en {log_path}")


if __name__ == "__main__":
    main()
