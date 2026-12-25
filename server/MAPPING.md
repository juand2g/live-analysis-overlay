# Mapeo real del DDJ-FLX10 (verificado empíricamente)

> Documentación del mapeo MIDI + HID descubierto probando con la controladora.
> Los "canales" de `mapping.json` son el canal MIDI de mido en **0-based**
> (0 = MIDI ch1, 1 = ch2, … 6 = ch7, 9 = ch10, 13 = ch14).
>
> Última actualización: 2026-12-24.

---

## 1. Controles de canal (CC, patrón por deck)

Los 4 decks usan el **mismo CC**, solo cambia el canal (ch0→deck1, ch1→deck2, ch2→deck3, ch3→deck4):

| Control | Deck 1 | Deck 2 | Deck 3 | Deck 4 |
|---|---|---|---|---|
| Tempo | ch0 CC 0 | ch1 CC 0 | ch2 CC 0 | ch3 CC 0 |
| Trim | ch0 CC 4 | ch1 CC 4 | ch2 CC 4 | ch3 CC 4 |
| EQ Hi | ch0 CC 7 | ch1 CC 7 | ch2 CC 7 | ch3 CC 7 |
| EQ Mid | ch0 CC 11 | ch1 CC 11 | ch2 CC 11 | ch3 CC 11 |
| EQ Low | ch0 CC 15 | ch1 CC 15 | ch2 CC 15 | ch3 CC 15 |
| Fader | ch0 CC 19 | ch1 CC 19 | ch2 CC 19 | ch3 CC 19 |

> EQ y Color FX son **center-detented**: valor 64 = centro (sin cambio),
> 0 = corte total, 127 = refuerzo total.

## 2. Color FX (Sound Color FX) — canal 6

El **tipo de efecto** son **notas** en canal 6 (no CC, no HID). El botón es **toggle**
(presionar de nuevo = off):

| Efecto | Nota (ch6) |
|---|---|
| Filter | 5 |
| Space | 0 |
| Dub Echo | 1 |
| Noise | 4 |
| Pitch | 3 |
| Crush | 2 |

El **monto del efecto** (knob) es un CC de **14 bits** (MSB + LSB, donde LSB = MSB + 32):

| Deck | MSB | LSB |
|---|---|---|
| 1 | ch6 CC 23 | ch6 CC 55 |
| 2 | ch6 CC 24 | ch6 CC 56 |
| 3 | ch6 CC 31 | ch6 CC 63 |
| 4 | ch6 CC 8 | ch6 CC 40 |

> ⚠️ La lista oficial de AlphaTheta decía ch7 CC 23–26; **la real es ch6
> CC 23/24/31/8** (los decks 3 y 4 están en 31 y 8, no 25 y 26).

## 3. Play / Cue (notas, patrón por deck)

| Botón | Deck 1 | Deck 2 | Deck 3 | Deck 4 |
|---|---|---|---|---|
| Play | ch0 note 11 | ch1 note 11 | ch2 note 11 | ch3 note 11 |
| Cue | ch0 note 12 | ch1 note 12 | ch2 note 12 | ch3 note 12 |

## 4. Pads

Los pads viven en canales dedicados:

| Deck | Canal MIDI (0-based) |
|---|---|
| 1 | 7 |
| 2 | 9 |
| 3 | 11 |
| 4 | 13 |

**Modo de pad** (botones selectores) — notas en canales 0–3 (uno por deck):

| Modo | Nota |
|---|---|
| Hot Cue | 27 |
| Pad FX1 | 30 |
| Beat Jump | 32 |
| Sampler | 34 |

> El modo se mantiene **por deck** y además se **infiere por el rango de nota**
> del pad, así que funciona aunque el servidor se reinicie.

**Posición de pad** — las notas **cambian según el modo**:

| Modo | Notas | Detalle |
|---|---|---|
| Hot Cue | 16–23 | hot cues 1–8 |
| Pad FX1 | 16–23 | efectos (config. Rekordbox) |
| Beat Jump | 32–39 | saltos (ver abajo) |
| Sampler | 40–47 | slots (sin mapeo fino) |

**Pad FX1** (efectos asignados en Rekordbox por el usuario):

| Pad | Nota | Efecto |
|---|---|---|
| 1 | 16 | Filter |
| 2 | 17 | Reverb |
| 3 | 18 | Flanger |
| 4 | 19 | V.Brake |
| 5 | 20 | Trans 1/4 |
| 6 | 21 | Trans 1/2 |
| 7 | 22 | Trans 1 |
| 8 | 23 | Echo |

> ⚠️ La asignación de Pad FX es **configurable en Rekordbox**; si cambias
> los efectos, actualiza `pad_fx` en `mapping.json`.

**Beat Jump** (notas 32–39, pares izquierda/atrás, derecha/adelante):

| Nota | Salto |
|---|---|
| 32 / 33 | −16 / +16 |
| 34 / 35 | −32 / +32 |
| 36 / 37 | −64 / +64 |
| 38 / 39 | −128 / +128 |

## 5. Beat FX — canal 4 (global / máster)

El **tipo de efecto** son notas en canal 4. La nota **70 = On/Off** (toggle).

| Nota | Efecto |
|---|---|
| 32 | Low Cut Echo |
| 33 | Echo |
| 34 | Multi Tap Delay |
| 35 | Spiral |
| 36 | Reverb |
| 37 | Trans |
| 38 | Enigma Jet |
| 39 | Flanger |
| 40 | Phaser |
| 41 | Stretch |
| 42 | Slip Roll |
| 43 | Roll |
| 44 | Mobius Saw |
| 45 | Mobius Triangle |

El **Level/Depth** (knob) es CC de **14 bits** en canal 4: MSB = CC 2, LSB = CC 34.

## 6. Loop — canales 0–3 (por deck)

| Control | Nota |
|---|---|
| Loop In | 16 |
| Loop Out | 17 |
| Loop Half | 18 |
| Loop Double | 19 |
| Exit / 4 beat | 20 |

## 7. HID (interfaz vendor-defined)

- **VID** `0x2B73`, **PID** `0x0041` (AlphaTheta / Pioneer DJ), **interface 5**, usage_page `0xffa0`.
- Reportes de **64 bytes**, report ID `0x00`, ~cada 5 ms.

| Control | Bytes | Formato |
|---|---|---|
| Crossfader | 9–10 | 16-bit little-endian, 0 (izq) → 1023 (der) |
| Jog 1 (deck 1/3) | 5 | contador 0–255 (delta = giro) |
| Jog 2 (deck 2/4) | 7 | contador 0–255 (delta = giro) |
| Touch jog | 2 | sensor de toque (18 = sin tocar, 20/22 = tocando) |

> El crossfader y los jogs son **HID**, no MIDI. El tipo de Color FX y Beat FX
> es **MIDI** (notas), no HID.

---

## Trucos y badges detectados (reglas en `analyzer.py` / `capture.py`)

| Trick | Regla |
|---|---|
| FADER CUT | fader cae a ~0 desde >20 |
| FILTER SWEEP | filter se mueve ≥40 en <0.2s |
| EQ KILL | EQ llega a 0 |
| HOT CUE / CUE / PLAY | nota con velocity >0 |
| PAD FX / BEAT JUMP / SAMPLE | pads según el modo activo |
| BEAT FX | botón de efecto (nota 32–45) |
| LOOP IN/OUT/HALF/DOUBLE/EXIT | notas 16–20 |
| BACKSPIN | jog: acumulado negativo (sin alternancia) |
| SCRATCH | jog: 3+ cambios de dirección en ~0.6s |
| Badges de controles | CC continuos (faders/EQ/crossfader/…) con cooldown |

> Los "badges de controles" muestran el **valor exacto** en el overlay
> (ej. `FADER 1 65%`, `EQ LOW 1 +0.2`, `CROSSFADER L`), posicionados según la
> ubicación aproximada del control en la FLX10 y con línea señaladora.
