"""Captura MIDI de la FLX10 (o cualquier controlador) usando mido."""
from __future__ import annotations

import mido


def list_input_ports() -> list[str]:
    return mido.get_input_names()


def find_port(hint: str = "flx") -> str | None:
    h = hint.lower()
    for name in mido.get_input_names():
        if h in name.lower():
            return name
    for name in mido.get_input_names():
        if "ddj" in name.lower():
            return name
    return None


def open_port(name: str, callback):
    """Abre el puerto MIDI y registra el callback (se ejecuta en un hilo propio)."""
    return mido.open_input(name, callback=callback)


def midi_to_event(msg: mido.Message, t: float, mapping: dict) -> dict:
    """Convierte un mensaje mido en un evento JSON de TESTIGO."""
    ev: dict = {
        "type": "midi",
        "t": round(t, 3),
        "channel": getattr(msg, "channel", None),
    }
    label = None
    pad_channels = mapping.get("pad_channels") or {}

    if msg.type == "control_change":
        ev["kind"] = "cc"
        ev["control"] = msg.control
        ev["value"] = msg.value
        label = (mapping.get("cc") or {}).get(f"{msg.channel}:{msg.control}")
    elif msg.type in ("note_on", "note_off"):
        ev["kind"] = msg.type
        ev["note"] = msg.note
        ev["velocity"] = msg.velocity
        # Los pads (hot cues) viven en canales dedicados; mapeamos a "hotcue<deck>".
        deck = pad_channels.get(str(msg.channel))
        if deck is not None and msg.type == "note_on":
            label = f"hotcue{deck}"
        else:
            label = (mapping.get("note") or {}).get(f"{msg.channel}:{msg.note}")
    elif msg.type == "pitchwheel":
        ev["kind"] = "pitchwheel"
        ev["value"] = msg.pitch
        label = (mapping.get("pitch") or {}).get(str(msg.channel))
    else:
        ev["kind"] = msg.type

    if label:
        ev["label"] = label
    return ev
