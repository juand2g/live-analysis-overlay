"""Lector HID de la FLX10 (crossfader, Sound Color FX, jogs).

Lee los reportes de 64 bytes de la interfaz vendor-defined (VID 0x2B73 PID 0x0041)
y extrae:
  - crossfader: bytes 9-10 (16-bit LE, 0..1023)
  - colorfx (tipo de efecto): byte 2 (discreto)
  - jog: byte 5 (contador de posición)
"""
import threading
import time

import hid  # paquete hidapi

VID = 0x2B73
PID = 0x0041

# Mapeo tentativo del byte 2 -> nombre del Sound Color FX (ajustable).
COLORFX_NAMES = {
    0x12: "Space",
    0x22: "Dub Echo",
    0x2A: "Noise",
    0x3A: "Pitch",
    0x1A: "Jet",
}


class HidReader:
    def __init__(self, on_event):
        self.on_event = on_event
        self._thread = None
        self._stop = False

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop = True

    def _run(self):
        while not self._stop:
            try:
                self._read_loop()
            except Exception:
                time.sleep(2)

    def _read_loop(self):
        devs = hid.enumerate(VID, PID)
        if not devs:
            time.sleep(2)
            return
        target = None
        for d in devs:
            if d.get('usage_page') in (0xFFA0, 0xFF00) or d.get('interface_number') == 5:
                target = d
                break
        if target is None:
            target = devs[0]

        dev = hid.device()
        try:
            dev.open_path(target['path'])
        except Exception:
            return
        dev.set_nonblocking(True)

        last_xf = None
        last_jog1 = None
        last_jog2 = None
        last_all = None
        while not self._stop:
            try:
                data = dev.read(64)
            except Exception:
                break
            if not data:
                time.sleep(0.003)
                continue
            if len(data) < 16:
                continue
            t = round(time.time(), 3)

            # discovery: bytes no mapeados que cambian (para identificar controles nuevos)
            if last_all is not None:
                unmapped = [(i, data[i]) for i in range(len(data))
                            if data[i] != last_all[i] and i not in (5, 7, 9, 10)]
                if unmapped:
                    self.on_event({"type": "hidraw", "bytes": unmapped, "t": t})
            last_all = list(data)

            # crossfader (bytes 9-10, 16-bit LE)
            xf = data[9] | (data[10] << 8)
            if xf != last_xf:
                last_xf = xf
                self.on_event({
                    "type": "midi", "kind": "cc", "channel": None, "control": None,
                    "value": round(xf / 1023 * 127), "label": "crossfader", "t": t,
                })

            # jog 1 (byte 5)
            jog1 = data[5]
            if last_jog1 is not None and jog1 != last_jog1:
                delta = jog1 - last_jog1
                if delta > 127:
                    delta -= 256
                elif delta < -127:
                    delta += 256
                self.on_event({"type": "hid", "kind": "jog", "value": delta, "deck": 1, "t": t})
            last_jog1 = jog1

            # jog 2 (byte 7)
            jog2 = data[7]
            if last_jog2 is not None and jog2 != last_jog2:
                delta = jog2 - last_jog2
                if delta > 127:
                    delta -= 256
                elif delta < -127:
                    delta += 256
                self.on_event({"type": "hid", "kind": "jog", "value": delta, "deck": 2, "t": t})
            last_jog2 = jog2

        try:
            dev.close()
        except Exception:
            pass
