"""Captura de audio (WASAPI loopback en Windows) con sounddevice.

Cada bloque de audio se reduce a su RMS y se encola para el análisis.
"""
from __future__ import annotations

import queue
import time

import numpy as np
import sounddevice as sd


class AudioSource:
    def __init__(self, device=None, samplerate=44100, blocksize=1024,
                 channels=2, q: queue.Queue | None = None):
        self.device = device
        self.samplerate = samplerate
        self.blocksize = blocksize
        self.channels = channels
        self.q = q or queue.Queue()
        self.stream = None

    def start(self):
        self.stream = sd.InputStream(
            device=self.device,
            samplerate=self.samplerate,
            blocksize=self.blocksize,
            channels=self.channels,
            dtype="float32",
            callback=self._callback,
        )
        self.stream.start()

    def stop(self):
        if self.stream:
            try:
                self.stream.stop()
                self.stream.close()
            except Exception:
                pass

    def _callback(self, indata, frames, time_info, status):
        if indata.size:
            rms = float(np.sqrt(np.mean(indata.astype(np.float64) ** 2)))
        else:
            rms = 0.0
        self.q.put(("audio", time.time(), rms))


def list_devices():
    return sd.query_devices()
