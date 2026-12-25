"""Análisis de beat/energía/BPM y detección de "trucos" a partir de MIDI.

MVP: beat por picos de energía (umbral adaptativo) + BPM por intervalos
inter-beat. Para más precisión, reemplázalo por aubio/essentia más adelante.
"""
from __future__ import annotations

import re
from collections import deque

import numpy as np


def _deck(label: str) -> int:
    m = re.search(r"(\d+)\s*$", label or "")
    return int(m.group(1)) if m else 0


class BpmDetector:
    """BPM exacto por autocorrelación del envolvente de energía."""

    def __init__(self, samplerate: float = 48000, blocksize: int = 1024, window_sec: float = 16.0):
        self.hop_sec = blocksize / samplerate
        self.maxlen = int(window_sec / self.hop_sec)
        self.envelope = np.zeros(self.maxlen, dtype=np.float32)
        self.bpm = 0.0

    def add(self, rms: float):
        self.envelope[:-1] = self.envelope[1:]
        self.envelope[-1] = rms

    def update(self):
        if float(self.envelope.sum()) < 1e-4:
            return
        env = self.envelope - self.envelope.mean()
        corr = np.correlate(env, env, mode="full")[len(env) - 1:]
        # buscar el pico más fuerte en el rango 60-200 BPM
        lag_min = max(1, int((60.0 / 200.0) / self.hop_sec))
        lag_max = min(len(corr) - 1, int((60.0 / 60.0) / self.hop_sec))
        if lag_max <= lag_min:
            return
        region = corr[lag_min:lag_max + 1]
        peak = int(np.argmax(region)) + lag_min
        # interpolación parabólica para precisión sub-muestra
        precise = float(peak)
        if 0 < peak < len(corr) - 1:
            a, b, c = float(corr[peak - 1]), float(corr[peak]), float(corr[peak + 1])
            denom = a - 2.0 * b + c
            if denom != 0:
                precise = peak + 0.5 * (a - c) / denom
        confidence = region[peak - lag_min] / max(1e-6, float(corr[0]))
        if confidence > 0.35 and precise > 0:
            bpm = 60.0 / (precise * self.hop_sec)
            if 60.0 <= bpm <= 200.0:
                self.bpm = 0.7 * self.bpm + 0.3 * bpm if self.bpm > 0 else bpm


class BeatAnalyzer:
    def __init__(self, min_beat_interval: float = 0.22, rms_scale: float = 6.0,
                 noise_floor: float = 0.002, samplerate: float = 48000, blocksize: int = 1024):
        self.energy = 0.0
        self.rms_mean = 0.0
        self.rms_var = 0.0
        self.last_beat = 0.0
        self.bpm = 0.0
        self.min_interval = min_beat_interval
        self.rms_scale = rms_scale
        self.noise_floor = noise_floor
        self._n = 0
        self.bpm_detector = BpmDetector(samplerate, blocksize)
        self._bpm_tick = 0

    def process(self, t: float, rms: float) -> bool:
        """Alimenta un valor RMS; devuelve True si se detectó un beat."""
        # Energía normalizada (EMA)
        e = min(1.0, rms * self.rms_scale)
        self.energy = 0.9 * self.energy + 0.1 * e

        # Media/varianza en línea (Welford)
        self._n += 1
        d = rms - self.rms_mean
        self.rms_mean += d / self._n
        self.rms_var += d * (rms - self.rms_mean)
        std = (self.rms_var / self._n) ** 0.5 if self._n > 1 else 0.0

        beat = False
        threshold = self.rms_mean + 1.2 * std
        if self._n > 10 and rms > threshold and rms > self.noise_floor and (t - self.last_beat) > self.min_interval:
            beat = True
            self.last_beat = t

        # BPM exacto (autocorrelación), actualizado periódicamente
        self.bpm_detector.add(rms)
        self._bpm_tick += 1
        if self._bpm_tick >= 25:
            self._bpm_tick = 0
            self.bpm_detector.update()
            self.bpm = self.bpm_detector.bpm

        return beat


class TrickDetector:
    """Detecta trucos sencillos a partir de eventos MIDI etiquetados.

    Reglas heurísticas (fáciles de ajustar):
      - FADER_CUT:   fader de canal cae a ~0 desde un valor alto.
      - FILTER_SWEEP: knob de filtro se mueve mucho en poco tiempo.
      - EQ_KILL:     knob de EQ llega a 0 (corte total de banda).
      - HOT_CUE / CUE / PLAY: nota MIDI con velocidad > 0.
    """

    def __init__(self, cooldown: float = 1.0):
        self.values: dict = {}     # label -> (value, t)
        self.cooldown: dict = {}   # "trick:deck" -> t
        self.cd = cooldown

    def on_midi(self, ev: dict, now: float) -> list[dict]:
        label = ev.get("label")
        if not label:
            return []
        kind = ev.get("kind")
        value = ev.get("value")
        velocity = ev.get("velocity", 0)
        deck = _deck(label)

        prev = self.values.get(label)
        self.values[label] = (value if value is not None else velocity, now)

        tricks: list[dict] = []

        def fire(name: str, text: str):
            key = f"{name}:{deck}"
            if now - self.cooldown.get(key, 0) > self.cd:
                self.cooldown[key] = now
                tricks.append({
                    "type": "trick", "t": round(now, 3),
                    "name": name, "deck": deck, "label": text,
                })

        if label.startswith("channel_fader") and value is not None:
            if value <= 5 and prev and prev[0] > 20:
                fire("FADER_CUT", "FADER CUT")
        elif label.startswith("filter") and value is not None:
            if prev and abs(value - prev[0]) >= 40 and (now - prev[1]) < 0.2:
                fire("FILTER_SWEEP", "FILTER SWEEP")
        elif label.startswith("eq_") and value is not None:
            if value == 0 and prev and prev[0] > 0:
                fire("EQ_KILL", "EQ KILL")
        elif label.startswith("loop_") and kind == "note_on":
            if velocity > 0:
                name = label.replace("loop_", "").strip()
                fire("LOOP", name.upper() if name else "LOOP")
        elif label.startswith(("hotcue", "cue", "play")) and kind == "note_on":
            if velocity > 0:
                if "hotcue" in label:
                    num = label.replace("hotcue", "").strip()
                    fire("HOT_CUE", f"HOT CUE {num}" if num.isdigit() else "HOT CUE")
                elif "cue" in label:
                    fire("CUE", "CUE")
                else:
                    fire("PLAY", "PLAY")
        elif label.startswith(("padfx", "beatjump", "sampler")) and kind == "note_on":
            if velocity > 0:
                if label.startswith("padfx"):
                    fx = label[len("padfx"):].lstrip("_")
                    fire("PAD_FX", f"PAD FX {fx}" if fx and not fx.isdigit() else "PAD FX")
                elif label.startswith("beatjump"):
                    bj = label[len("beatjump"):].lstrip("_")
                    fire("BEAT_JUMP", f"BEAT JUMP {bj}" if bj and not bj.isdigit() else "BEAT JUMP")
                else:
                    fire("SAMPLE", "SAMPLE")
        elif label.startswith("beatfx") and kind == "note_on":
            if velocity > 0 and ev.get("beatfx_on"):
                name = label.replace("beatfx_", "").strip()
                fire("BEAT_FX", name if name else "BEAT FX")

        return tricks
