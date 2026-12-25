# TESTIGO // live-analysis overlay

> **El Testigo** — sistema que observa, analiza y **narra** tu performance en tiempo real: captura la señal MIDI de la FLX10 + el audio del máster, detecta beat/BPM/energía y trucos, y los dibuja como overlay audiovisual (estética DIEGOD) sobre tu video.

**Repo:** https://github.com/juand2g/live-analysis-overlay (privado)
Parte del ecosistema **Diegod Sound Engine**.
Estado: **MVP funcional** — en pruebas de hardware (portátil Windows).

---

## Arquitectura

```
FLX10 ──MIDI (mido)────────────┐
                                ├─► capture.py ──WebSocket (ws://127.0.0.1:8765)──► overlay (browser source OBS)
Rekordbox máster ──audio (WASAPI)┘       · beat/BPM/energía (numpy)                    · Three.js reactivo
                                         · trucos (fader/filter/eq/hotcue)             · BPM + badges + track
                                         · timeline JSONL (logs/)                      · 9:16 / 16:9
```

- **`server/`** — Python. Captura y análisis (lo que el browser de OBS no puede).
- **`overlay/`** — Vite + Vue + Three.js. Solo renderiza (WebSocket + GPU).
- **`logs/`** — timeline por sesión (JSONL). La materia prima para el "bake" automático futuro.

---

## Requisitos (portátil Windows)

- **Python 3.12 de 64 bits** (obligatorio: `python-rtmidi` solo publica wheel `win_amd64` para 3.12) y `pip`.
- **Node.js 18+** (para el overlay).
- **OBS Studio** (ya lo usas).
- (Recomendado) un **cable virtual** para rutear el audio de Rekordbox, p. ej. **VB-Cable** (gratis).

---

## Puesta en marcha

### 0) Descargar / clonar

```powershell
git clone https://github.com/juand2g/live-analysis-overlay.git   # privado: pedirá login de GitHub
cd live-analysis-overlay
# para actualizar después:  git pull
```

### 1) Servidor (captura + análisis)

**Lo más fácil (Windows):** doble clic en `server\run.bat` (crea el venv, instala y arranca). Le puedes pasar argumentos, p. ej. `run.bat --demo`.

O manual:
```powershell
cd testigo\server
python -m venv .venv
.\.venv\Scripts\activate
pip install -r requirements.txt
python capture.py --list      # ver puertos MIDI y dispositivos de audio
python capture.py             # arranca (auto-detecta FLX10 y audio por defecto)
```

Si no auto-detecta bien:
```powershell
python capture.py --midi "DDJ-FLX10" --device 3
```

Debes ver `[midi] ...`, `[audio] ok` y `[run]`.

**Probar el overlay sin hardware (¡hazlo primero!):**
```powershell
python capture.py --demo      # emite beat/BPM/trucos/track falsos
```
Con el `--demo` corriendo, abre el overlay en OBS y verás BPM, energía, badges de truco y la tarjeta de track animándose. Así validas todo el pipeline antes de enchufar la FLX10.

### 2) Overlay (browser source)

```powershell
cd testigo\overlay
npm install
npm run dev                 # http://127.0.0.1:5173
```

### 3) OBS

1. Añade fuente **"Navegador" (Browser source)** → URL `http://127.0.0.1:5173`.
2. Tamaño de la fuente = resolución del lienzo (ej. `1080x1920` para reel vertical, o `1920x1080` para videoset).
3. El overlay es **transparente**: ponlo como capa **encima** de tu cámara.
4. Para producción, en vez de `npm run dev` puedes `npm run build` y servir `dist/` (o apuntar el browser source a un archivo local con un mini servidor).

### 4) Panel de control (para ti, no se graba)

Abre en tu navegador (**NO** en OBS): **`http://127.0.0.1:5173/#control`**

Tiene (página unificada "studio"):
- **Vista previa del overlay** en vivo (selector 9:16 / 16:9).
- **Indicadores de conexión:** WebSocket, MIDI (FLX10), audio y timeline grabando.
- **BPM + energía** en vivo (y aviso "MODO DEMO" cuando corre `--demo`).
- **Toggles por capa:** mostrar/ocultar BPM, energía, tarjeta de track, badges de trucos, visual 3D, marca e indicadores. Los cambios se aplican **al instante** en el overlay vía WebSocket.
- **Grabación del overlay:** botón para grabar el overlay (visual + etiquetas) como `.webm`.
- **Línea de tiempo:** gráfica con energía (área), BPM (línea) y trucos (marcas), con el historial completo de la sesión (replay al conectar + `logs/*.jsonl`).
- **Log de eventos recientes** (trucos y tracks).
- Botón **"Restaurar todo"**.

> El overlay (`/`) es lo que se graba; el panel (`/#control`) es solo para ti. No lo metas como fuente en OBS.

---

## Identidad visual (colores del EPK)

El overlay usa los colores exactos del EPK de DIEGOD (`epk/tailwind.config.ts`):
- **Paleta:** acid `#c8ff00` + signal `#00e5ff` + blood `#ff2d2d`, sobre negro `#050505` / `#0c0c0e` / `#1c1c20`. Fondo transparente.
- **Tipografía:** Archivo Black (display) + JetBrains Mono (técnico), como el EPK.
- **Indicadores de estado** como **chips HUD** con esquinas anguladas y **LEDs cuadrados** (signal encendido / blood REC / apagado tenue).
- **Glitch RGB-split** ocasional en la marca (destellos acid/signal).
- Motivo **φ 1.618** (el áureo de DIEGOD) junto a la marca.
- Visual 3D reactivo al beat/energía (Three.js: anillo de puntos + núcleo, en acid/signal).

Cada capa se muestra/oculta desde el panel de control (`/#control`).

---

## Capturar el audio del máster (clave para el beat)

La FLX10 + Rekordbox sacan el audio por la salida. Para que TESTIGO "oiga" tu mezcla:

- **Opción A (VB-Cable):** en Rekordbox, asigna la salida a *CABLE Input*; en TESTIGO usa ese dispositivo (`--device <índice de VB-Cable>`). En OBS también captúralo como entrada de audio para el video.
- **Opción B (loopback):** `python capture.py --list` y busca tu salida con "[Loopback]".

> El beat se calcula por picos de energía (umbral adaptativo) + BPM por intervalos. Es un MVP: para mayor precisión, reemplaza `analyzer.py` por `aubio`/`essentia` más adelante.

---

## Mapeo MIDI (trucos)

Los "trucos" se detectan con `server/mapping.json`, que traduce `canal:control/nota` → etiqueta (`channel_fader1`, `filter1`, `eq_low1`, `hotcue_a1`, `cue1`, `play1`…).

- Los valores ya vienen **rellenos con el mapeo real** del DDJ-FLX10 (USB MIDI), extraído de la [lista oficial de mensajes MIDI de AlphaTheta](https://support.alphatheta.com/en-US/articles/16716711647129).
- Los **pads (hot cues)** se detectan por sus canales dedicados (`pad_channels`): cualquier pad presionado dispara **HOT CUE**.
- ⚠️ **Filtro (Color FX):** en la lista oficial va por **canal 7** (CC 23–26). Si al probar el filtro no dispara `FILTER SWEEP`, cambia en `mapping.json` esas 4 entradas a `0:23 / 1:23 / 2:23 / 3:23` (variante de la comunidad).
- Reglas actuales en `analyzer.py`:
  - `channel_faderN` → cae a ~0 desde >20 = **FADER CUT**
  - `filterN` → movimiento ≥40 en <0.2s = **FILTER SWEEP**
  - `eq_*N` → llega a 0 = **EQ KILL**
  - `hotcue_*N` / `cueN` / `playN` (note_on, velocity>0) = **HOT CUE / CUE / PLAY**
- **Backspin/scratch** (jog) aún no va por MIDI (los jogs son HID): se detectará desde el audio en una fase siguiente.

---

## Protocolo WebSocket (server ↔ overlay/control)

| `type` | Campos | Significado |
|:--|:--|:--|
| `status` | `bpm`, `energy`, `midi`, `audio`, `recording`, `demo` | estado cada ~1s + estado de conexiones |
| `beat` | `bpm`, `energy` | pulso de beat detectado |
| `midi` | `kind`, `channel`, `control`/`note`, `value`, `label` | evento MIDI crudo + etiqueta |
| `trick` | `name`, `deck`, `label` | truco detectado (badge) |
| `track` | `title`, `artist`, `bpm`, `key` | tarjeta de track (aún manual/futuro) |
| `config` | `show` | configuración de capas (servidor → cliente, y del panel → servidor) |

El panel de control envía `{"type":"config","show":{...}}`; el servidor lo guarda y lo retransmite a todos (overlay incluido), así los toggles se reflejan al instante.

Ejemplo de `trick`:
```json
{"type":"trick","t":123.4,"name":"FILTER_SWEEP","deck":1,"label":"FILTER SWEEP"}
```

---

## Solución de problemas (testing)

| Síntoma | Causa probable | Solución |
|:--|:--|:--|
| `[midi] no se encontró puerto` | FLX10 no conectada o con otro nombre | `python capture.py --list` y fija el nombre con `--midi "..."` |
| `[audio] error` | Dispositivo de entrada mal elegido | `python capture.py --list`, busca tu salida/loopback o VB-Cable, y usa `--device N` |
| Overlay dice OFFLINE | El servidor no corre o el puerto WS no coincide | Arranca `capture.py` primero; revisa `WS_PORT=8765` en `config.py` |
| El filtro no dispara `FILTER SWEEP` | Variante de mapeo del Color FX | En `mapping.json`, cambia `6:23..26` por `0:23 / 1:23 / 2:23 / 3:23` |
| Beat/BPM errático | Audio débil o ruidoso | Sube la ganancia del cable virtual; ajusta `rms_scale` en `analyzer.py` |
| `run.bat` no encuentra `python` | Python no está en PATH | Usa el launcher `py`, o reinstala Python marcando "Add to PATH" |
| `npm` no reconocido | Node no instalado | Instala Node.js LTS (18+) |
| Overlay en blanco en OBS | URL incorrecta o aún cargando | Verifica `http://127.0.0.1:5173` y recarga la fuente |

> **Consejo:** prueba siempre primero con `python capture.py --demo` (sin hardware) para aislar si el problema es de captura o del overlay.

---

## 🎄 Checklist — Reel de Navidad "The Bells" (hoy 24/25)

### Mix (4 decks, FLX10 + Rekordbox)
- [ ] **Deck A:** Jeff Mills — *The Bells* (la melodía, **siempre presente**).
- [ ] **Deck B:** kick/schranz hard techno (tu sonido).
- [ ] **Deck C:** elemento navideño (Jingle Bells / campanas de trineo, armonizado).
- [ ] **Deck D:** FX/risers/samples de tu Generator.
- [ ] Trucos a ejecutar (para el visual + detección): filter sweep sobre las campanas, EQ-kill del kick, backspin antes del drop, hot-cue juggling, fader cuts.

### Grabación (OBS, 9:16)
- [ ] Lienzo vertical `1080x1920`, cámara mostrando manos + FLX10 (buena luz).
- [ ] Audio del máster entrando a OBS (VB-Cable) + micrófono de referencia.
- [ ] Activa el **historial de Rekordbox** (para saber qué track sonó y cuándo).
- [ ] Overlay TESTIGO como capa superior (o, para hoy, tu fractal + título "DIEGOD — Navidad 2026").
- [ ] Graba en `mp4` (H.264) para subir a IG/TikTok.

> ⚠️ *The Bells* tiene copyright: en IG/TikTok un mashup promocional suele tolerarse, pero puede ser muteado/reclamado. Mantén tu disclaimer de "uso promocional".

---

## Roadmap (siguientes fases)

1. **Backspin/scratch por audio** (reversa/pitch en picada).
2. **Tarjeta de track automática** desde el historial de Rekordbox (o ShazamIO).
3. **Bake automático**: `ffmpeg` + timeline JSONL → reel final con overlay quemado.
4. **Análisis fino**: `aubio`/`essentia` (onset/BPM/key reales).
5. **Extra visionario**: `Demucs` para aislar melodía/voces y realzar "The Bells".
