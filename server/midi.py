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
        # Los pads viven en canales dedicados; el modo se resuelve en capture.py.
        deck = pad_channels.get(str(msg.channel))
        pad_modes = mapping.get("pad_modes") or {}
        mode = pad_modes.get(f"{msg.channel}:{msg.note}") if (msg.type == "note_on" and msg.velocity > 0) else None
        colorfx_map = mapping.get("colorfx") or {}
        colorfx = colorfx_map.get(f"{msg.channel}:{msg.note}") if (msg.type == "note_on" and msg.velocity > 0) else None
        beatfx_map = mapping.get("beatfx") or {}
        beatfx = beatfx_map.get(f"{msg.channel}:{msg.note}") if (msg.type == "note_on" and msg.velocity > 0) else None
        pad_fx_map = mapping.get("pad_fx") or {}
        pad_fx = pad_fx_map.get(str(msg.note)) if (deck is not None and msg.type == "note_on" and msg.velocity > 0) else None
        beatjump_map = mapping.get("beatjump") or {}
        beatjump = beatjump_map.get(str(msg.note)) if (deck is not None and msg.type == "note_on" and msg.velocity > 0) else None
        loop_map = mapping.get("loop") or {}
        loop = loop_map.get(str(msg.note)) if (msg.channel in (0, 1, 2, 3) and msg.type == "note_on" and msg.velocity > 0) else None
        if colorfx is not None:
            ev["colorfx_name"] = colorfx
            label = f"colorfx_{colorfx}"
        elif beatfx is not None:
            ev["beatfx_name"] = beatfx
            label = f"beatfx_{beatfx}"
        elif loop is not None:
            ev["loop_name"] = loop
            label = f"loop_{loop}"
        elif mode is not None:
            ev["pad_mode"] = mode
            label = f"padmode_{mode}"
        elif deck is not None and msg.type == "note_on":
            label = f"pad{deck}"
            if pad_fx is not None:
                ev["pad_fx"] = pad_fx
            if beatjump is not None:
                ev["beatjump"] = beatjump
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
