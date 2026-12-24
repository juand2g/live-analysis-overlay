"""Servidor WebSocket: transmite eventos al overlay y retransmite comandos de control.

Además mantiene el estado de configuración (qué capas del overlay están visibles)
y lo envía a cada cliente al conectarse.
"""
from __future__ import annotations

import asyncio
import json
import threading

import websockets

DEFAULT_SHOW = {
    "bpm": True,
    "energy": True,
    "track": True,
    "tricks": True,
    "visual": True,
    "brand": True,
    "status": True,
}


class Broadcaster:
    def __init__(self, host: str = "127.0.0.1", port: int = 8765):
        self.host = host
        self.port = port
        self.clients: set = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self.config = {"show": dict(DEFAULT_SHOW)}

    async def _handler(self, ws):
        self.clients.add(ws)
        try:
            # envía la configuración actual al conectar
            await ws.send(json.dumps({"type": "config", "show": self.config["show"]}, ensure_ascii=False))
            async for raw in ws:
                try:
                    obj = json.loads(raw)
                except Exception:
                    continue
                # Comando de configuración: actualiza y retransmite a todos
                if obj.get("type") == "config" and isinstance(obj.get("show"), dict):
                    self.config["show"].update(obj["show"])
                    await self._broadcast_async({"type": "config", "show": self.config["show"]})
        finally:
            self.clients.discard(ws)

    async def _broadcast_async(self, obj: dict):
        msg = json.dumps(obj, ensure_ascii=False)
        for ws in list(self.clients):
            try:
                await ws.send(msg)
            except Exception:
                pass

    def _run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)

        async def serve_forever():
            async with websockets.serve(self._handler, self.host, self.port):
                await asyncio.Future()  # corre indefinidamente

        self.loop.run_until_complete(serve_forever())

    def start(self):
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()

    def broadcast(self, obj: dict):
        """Thread-safe: se llama desde los hilos de captura (MIDI/audio)."""
        if not self.loop:
            return
        asyncio.run_coroutine_threadsafe(self._broadcast_async(obj), self.loop)
