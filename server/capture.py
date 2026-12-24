"""TESTIGO — captura MIDI + audio, analiza y transmite por WebSocket + timeline.

Uso:
    python capture.py                  # auto-detecta FLX10 y dispositivo de audio
    python capture.py --list           # lista puertos MIDI y dispositivos de audio
    python capture.py --demo           # simulación (sin hardware) para probar el overlay
    python capture.py --midi "DDJ-FLX10" --device 3
"""
from __future__ import annotations

import argparse
import json
import math
import queue
import random
import threading
import time
from datetime import datetime

import config
import midi as midi_mod
import audio as audio_mod
import analyzer as analyzer_mod
import ws as ws_mod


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


def run_demo(bc: ws_mod.Broadcaster, logger: TimelineLogger):
    """Simulación sin hardware: emite status/beat/trick/track para probar el overlay."""
    print("[demo] modo simulación (sin FLX10 ni audio). Abre el overlay para verlo.")
    tricks = ["FADER CUT", "FILTER SWEEP", "EQ KILL", "HOT CUE", "PLAY", "BACKSPIN"]
    bpm = 150.0
    beat_interval = 60.0 / bpm
    last_beat = 0.0
    last_status = 0.0
    next_trick = time.time() + 2.0

    track = {"type": "track", "t": round(time.time(), 3),
             "title": "The Bells (DEMO)", "artist": "Jeff Mills", "bpm": 150, "key": "8A"}
    bc.broadcast(track)
    logger.write(track)

    try:
        while True:
            now = time.time()
            time.sleep(0.05)
            energy = 0.35 + 0.55 * (0.5 + 0.5 * math.sin(now * 2.0))

            if now - last_beat >= beat_interval:
                last_beat = now
                ev = {"type": "beat", "t": round(now, 3), "bpm": bpm, "energy": round(energy, 3)}
                bc.broadcast(ev)
                logger.write(ev)

            if now - last_status >= 1.0:
                last_status = now
                ev = {"type": "status", "t": round(now, 3), "bpm": bpm, "energy": round(energy, 3),
                      "midi": True, "audio": True, "recording": True, "demo": True}
                bc.broadcast(ev)
                logger.write(ev)

            if now >= next_trick:
                name = random.choice(tricks)
                ev = {"type": "trick", "t": round(now, 3), "name": name,
                      "deck": random.randint(1, 4), "label": name}
                bc.broadcast(ev)
                logger.write(ev)
                next_trick = now + random.uniform(2.0, 5.0)
    except KeyboardInterrupt:
        pass


def main():
    ap = argparse.ArgumentParser(description="TESTIGO capturador")
    ap.add_argument("--list", action="store_true", help="lista puertos MIDI y dispositivos de audio")
    ap.add_argument("--demo", action="store_true", help="modo simulación (sin hardware)")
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
    bc = ws_mod.Broadcaster(args.host, args.port)
    bc.start()
    time.sleep(0.3)

    # ---- Timeline ----
    config.LOGS_DIR.mkdir(parents=True, exist_ok=True)
    log_path = config.LOGS_DIR / f"session-{datetime.now().strftime('%Y%m%d-%H%M%S')}.jsonl"
    logger = TimelineLogger(log_path)
    print(f"[log] {log_path}")

    mapping = config.load_mapping()
    detector = analyzer_mod.TrickDetector()

    if args.demo:
        run_demo(bc, logger)
        logger.close()
        return

    # ---- MIDI ----
    midi_ok = False
    port_name = args.midi or midi_mod.find_port(config.MIDI_PORT_HINT)
    if port_name:
        def on_midi(msg):
            ev = midi_mod.midi_to_event(msg, time.time(), mapping)
            bc.broadcast(ev)
            logger.write(ev)
            for trick in detector.on_midi(ev, time.time()):
                bc.broadcast(trick)
                logger.write(trick)

        try:
            midi_mod.open_port(port_name, on_midi)
            midi_ok = True
            print(f"[midi] {port_name}")
        except Exception as e:
            print(f"[midi] no se pudo abrir '{port_name}': {e}")
    else:
        print("[midi] no se encontró puerto. Usa --list para verlos y --midi para fijar uno.")

    # ---- Audio + análisis ----
    audio_ok = False
    q: queue.Queue = queue.Queue()
    src = audio_mod.AudioSource(
        device=args.device,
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
                          "midi": midi_ok, "audio": audio_ok, "recording": True}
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
