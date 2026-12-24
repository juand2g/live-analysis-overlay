"""Análisis de beat/energía/BPM y detección de "trucos" a partir de MIDI.

MVP: beat por picos de energía (umbral adaptativo) + BPM por intervalos
inter-beat. Para más precisión, reemplázalo por aubio/essentia más adelante.
"""
from __future__ import annotations

import re
from collections import deque


def _deck(label: str) -> int:
    m = re.search(r"(\d+)\s*$", label or "")
    return int(m.group(1)) if m else 0


class BeatAnalyzer:
    def __init__(self, min_beat_interval: float = 0.22, rms_scale: float = 6.0):
        self.energy = 0.0
        self.rms_mean = 0.0
        self.rms_var = 0.0
        self.last_beat = 0.0
        self.ibis: deque = deque(maxlen=12)
        self.bpm = 0.0
        self.min_interval = min_beat_interval
        self.rms_scale = rms_scale
        self._n = 0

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
        threshold = self.rms_mean + 2.5 * std
        if self._n > 10 and rms > threshold and (t - self.last_beat) > self.min_interval:
            beat = True
            if self.last_beat:
                self.ibis.append(t - self.last_beat)
            self.last_beat = t
            if len(self.ibis) >= 2:
                med = sorted(self.ibis)[len(self.ibis) // 2]
                if med > 0:
                    self.bpm = 60.0 / med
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
        elif label.startswith(("hotcue", "cue", "play")) and kind == "note_on":
            if velocity > 0:
                if "hotcue" in label:
                    fire("HOT_CUE", "HOT CUE")
                elif "cue" in label:
                    fire("CUE", "CUE")
                else:
                    fire("PLAY", "PLAY")

        return tricks
