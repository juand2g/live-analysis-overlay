"""Cliente mínimo de obs-websocket 5.x para controlar la grabación de OBS.

No añade dependencias: usa la librería `websockets` que ya está en requirements.txt.
Protocolo 5.x (OBS 28+ lo trae integrado, puerto 4455 por defecto).
"""
from __future__ import annotations

import base64
import hashlib
import json

import websockets


class ObsClient:
    def __init__(self, host: str = "127.0.0.1", port: int = 4455, password: str = ""):
        self.host = host
        self.port = port
        self.password = password
        self.ws = None
        self._next_id = 0

    async def connect(self):
        self.ws = await websockets.connect(f"ws://{self.host}:{self.port}")
        await self._identify()

    async def _identify(self):
        # Hello (op 0) con los datos de autenticación si OBS tiene contraseña
        hello = json.loads(await self.ws.recv())
        d = hello.get("d") or {}
        ident = {"op": 1, "d": {"rpcVersion": 1, "eventSubscriptions": 0}}
        auth = d.get("authentication")
        if auth and self.password:
            challenge = auth["challenge"]
            salt = auth["salt"]
            secret = base64.b64encode(hashlib.sha256(self.password.encode()).digest()).decode()
            to_hash = base64.b64decode(challenge) + base64.b64decode(salt) + base64.b64decode(secret)
            ident["d"]["authentication"] = base64.b64encode(hashlib.sha256(to_hash).digest()).decode()
        await self.ws.send(json.dumps(ident))
        # Identified (op 2); no se usa, solo se consume
        await self.ws.recv()

    async def request(self, request_type: str, request_data: dict | None = None) -> dict:
        rid = str(self._next_id)
        self._next_id += 1
        payload = {
            "op": 6,
            "d": {"requestType": request_type, "requestId": rid, "requestData": request_data or {}},
        }
        await self.ws.send(json.dumps(payload))
        while True:
            msg = json.loads(await self.ws.recv())
            if msg.get("op") == 7 and msg.get("d", {}).get("requestId") == rid:
                return msg.get("d", {}).get("responseData") or {}

    async def start_record(self):
        await self.request("StartRecord")

    async def stop_record(self):
        await self.request("StopRecord")

    async def get_record_status(self) -> dict:
        return await self.request("GetRecordStatus")

    async def close(self):
        if self.ws:
            try:
                await self.ws.close()
            except Exception:
                pass
