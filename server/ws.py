"""Servidor WebSocket: transmite eventos al overlay y retransmite comandos de control.

Además mantiene el estado de configuración (qué capas del overlay están visibles)
y lo envía a cada cliente al conectarse. Opcionalmente controla OBS vía obs-websocket.
"""
from __future__ import annotations

import asyncio
import json
import threading

import websockets

import obs as obs_mod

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
    def __init__(self, host: str = "127.0.0.1", port: int = 8765, obs_config: dict | None = None):
        self.host = host
        self.port = port
        self.obs_config = obs_config
        self.clients: set = set()
        self.loop: asyncio.AbstractEventLoop | None = None
        self._thread: threading.Thread | None = None
        self.config = {"show": dict(DEFAULT_SHOW)}
        # Historial de la sesión (solo se toca desde el hilo del loop → thread-safe).
        self.history: list = []
        self.obs_status = {"connected": False, "recording": False}
        self._obs_cmds: asyncio.Queue | None = None

    async def _handler(self, ws):
        self.clients.add(ws)
        try:
            # envía la configuración actual y el estado de OBS al conectar
            await ws.send(json.dumps({"type": "config", "show": self.config["show"]}, ensure_ascii=False))
            await ws.send(json.dumps({"type": "obs_status", **self.obs_status}, ensure_ascii=False))
            # replay del historial para que un cliente nuevo (panel/OBS) vea la sesión completa
            if self.history:
                await ws.send(json.dumps({"type": "history", "events": list(self.history)}, ensure_ascii=False))
            async for raw in ws:
                try:
                    obj = json.loads(raw)
                except Exception:
                    continue
                # Comando de configuración: actualiza y retransmite a todos
                if obj.get("type") == "config" and isinstance(obj.get("show"), dict):
                    self.config["show"].update(obj["show"])
                    await self._broadcast_async({"type": "config", "show": self.config["show"]})
                # Comando de OBS: encola la acción para el puente
                elif obj.get("type") == "obs" and obj.get("action") in ("start", "stop"):
                    if self._obs_cmds is not None:
                        self._obs_cmds.put_nowait(obj["action"])
        finally:
            self.clients.discard(ws)

    async def _broadcast_async(self, obj: dict):
        # guarda eventos de línea de tiempo (no config ni estado de OBS) para el replay
        if obj.get("type") not in ("config", "obs_status"):
            self.history.append(obj)
            if len(self.history) > 20000:
                self.history = self.history[-20000:]
        msg = json.dumps(obj, ensure_ascii=False)
        for ws in list(self.clients):
            try:
                await ws.send(msg)
            except Exception:
                pass

    async def _set_obs_status(self, connected: bool, recording: bool):
        if self.obs_status.get("connected") != connected or self.obs_status.get("recording") != recording:
            self.obs_status = {"connected": connected, "recording": recording}
            await self._broadcast_async({"type": "obs_status", **self.obs_status})

    async def _obs_loop(self):
        cfg = self.obs_config
        while True:
            client = obs_mod.ObsClient(cfg["host"], cfg.get("port", 4455), cfg.get("password", ""))
            try:
                await client.connect()
                await self._set_obs_status(True, False)
            except Exception:
                await self._set_obs_status(False, False)
                await asyncio.sleep(4)
                continue

            while True:
                try:
                    try:
                        action = await asyncio.wait_for(self._obs_cmds.get(), timeout=2.0)
                        if action == "start":
                            await client.start_record()
                        elif action == "stop":
                            await client.stop_record()
                    except asyncio.TimeoutError:
                        pass
                    st = await client.get_record_status()
                    await self._set_obs_status(True, bool(st.get("outputActive")))
                except Exception:
                    break

            await self._set_obs_status(False, False)
            try:
                await client.close()
            except Exception:
                pass
            await asyncio.sleep(4)

    def _run(self):
        self.loop = asyncio.new_event_loop()
        asyncio.set_event_loop(self.loop)

        async def serve_forever():
            if self.obs_config:
                self._obs_cmds = asyncio.Queue()
                asyncio.ensure_future(self._obs_loop())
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
