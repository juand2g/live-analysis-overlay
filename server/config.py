"""TESTIGO — configuración del capturador (servidor local).

Puedes editar estos valores o pasarlos por línea de comandos.
"""
from __future__ import annotations

import json
from pathlib import Path

# WebSocket local (el overlay se conecta a esto)
WS_HOST = "127.0.0.1"
WS_PORT = 8765

# Auto-detección del puerto MIDI: se busca este substring en el nombre del puerto.
# La FLX10 aparece normalmente como "DDJ-FLX10" (prueba también "ddj").
MIDI_PORT_HINT = "flx"

# Audio (WASAPI). None = usa el dispositivo de entrada por defecto.
# En Windows, para capturar el máster de Rekordbox:
#   - opción A: un cable virtual (VB-Cable) como dispositivo de entrada, o
#   - opción B: el loopback de tu salida (aparece como "[Loopback] ..." en la lista).
AUDIO_DEVICE = 2   # CABLE Output (VB-Audio Virtual Cable) — MME (verifícalo con --list)
AUDIO_SAMPLERATE = 48000
AUDIO_BLOCKSIZE = 1024
AUDIO_CHANNELS = 2

# OBS (obs-websocket 5.x) — control de grabación desde el panel.
# En OBS: Herramientas → Configuración del servidor WebSocket.
OBS_ENABLED = True
OBS_HOST = "127.0.0.1"
OBS_PORT = 4455
OBS_PASSWORD = ""   # contraseña del servidor WebSocket de OBS (vacío = sin autenticación)

ROOT = Path(__file__).resolve().parent.parent
LOGS_DIR = ROOT / "logs"


def load_mapping() -> dict:
    """Carga el mapa (canal, control/nota) -> etiqueta semántica desde mapping.json."""
    p = Path(__file__).with_name("mapping.json")
    if p.exists():
        try:
            return json.loads(p.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}
