<template>
  <div class="studio">
    <header class="studio__head">
      <div class="studio__title">
        <span class="dot"></span>
        <h1>TESTIGO <span>// studio</span></h1>
      </div>
      <div class="studio__spacer"></div>
      <div class="pill" :class="{ on: obs.connected }"><i class="led"></i>OBS</div>
    </header>

    <transition name="toast">
      <div v-if="notify" class="toast">{{ notify }}</div>
    </transition>

    <div class="studio__body">
      <!-- preview -->
      <section class="preview">
        <div class="preview__box" ref="boxEl">
          <div class="preview__stage" :style="stageStyle">
            <iframe
              ref="iframeEl"
              class="preview__frame"
              src="/"
              :style="{ width: stageW + 'px', height: stageH + 'px' }"
            ></iframe>
          </div>
        </div>
        <div class="preview__bar">
          <span class="lbl">Preview overlay</span>
          <div class="seg">
            <button :class="{ on: aspect === '9:16' }" @click="setAspect('9:16')">9:16</button>
            <button :class="{ on: aspect === '16:9' }" @click="setAspect('16:9')">16:9</button>
          </div>
        </div>
      </section>

      <!-- columna derecha -->
      <div class="rail">
        <div class="card-panel">
          <h2>En vivo</h2>
          <div class="readout">
            <div class="big">{{ bpm || '—' }} <small>BPM</small></div>
            <div class="meter"><div class="meter__bar" :style="{ width: (energy * 100) + '%' }"></div></div>
          </div>
          <div class="chips">
            <span class="chip" :class="{ on: connected }"><i class="led"></i>WS</span>
            <span class="chip" :class="{ on: status.midi }"><i class="led"></i>MIDI</span>
            <span class="chip" :class="{ on: status.audio }"><i class="led"></i>Audio</span>
            <span class="chip" :class="{ on: obs.connected }"><i class="led"></i>OBS</span>
          </div>
        </div>

        <div class="card-panel">
          <h2>Grabación</h2>
          <div class="recbar">
            <button class="btn-rec" :class="{ recording }" @click="recording ? stopRecording() : startRecording()">
              <span class="rec-dot"></span>{{ recording ? 'Detener' : 'Grabar overlay' }}
            </button>
            <span class="rec-timer" :class="{ live: recording }">{{ recTimeText }}</span>
          </div>
          <p class="rec-note" style="margin-top:12px">
            Graba el overlay (visual + etiquetas) como <b>.webm</b>.
          </p>

          <div class="obs-sec">
            <div class="obs-row">
              <span class="obs-dot" :class="obs.recording ? 'rec' : (obs.connected ? 'on' : '')"></span>
              <span class="obs-label" :class="{ on: obs.connected }">
                OBS {{ obs.connected ? (obs.recording ? '· grabando' : '· conectado') : '· desconectado' }}
              </span>
            </div>
            <div class="obs-btns">
              <button class="obs-btn rec" :disabled="!obs.connected" @click="obsStart">Grabar OBS</button>
              <button class="obs-btn" :disabled="!obs.connected" @click="obsStop">Detener OBS</button>
            </div>
            <p class="rec-note" style="margin-top:10px">
              Controla la grabación de OBS (requiere el servidor WebSocket de OBS activo en el puerto 4455).
            </p>
          </div>
        </div>

        <div class="card-panel" style="grid-column: 1 / -1">
          <h2>Capas del overlay</h2>
          <div class="toggles-grid">
            <label v-for="(v, k) in show" :key="k" class="toggle">
              <input type="checkbox" :checked="v" @change="toggle(k)" />
              <span class="switch"></span>
              <span class="name">{{ labels[k] || k }}<small class="hint">{{ hints[k] }}</small></span>
            </label>
          </div>
          <button class="btn" @click="reset">Restaurar todo</button>
        </div>
      </div>

      <!-- timeline -->
      <section class="timeline">
        <div class="timeline__head">
          <h2>Línea de tiempo</h2>
          <div class="seg">
            <button :class="{ on: timeWindow === '30' }" @click="timeWindow = '30'">30s</button>
            <button :class="{ on: timeWindow === '60' }" @click="timeWindow = '60'">60s</button>
            <button :class="{ on: timeWindow === 'all' }" @click="timeWindow = 'all'">Todo</button>
          </div>
          <div class="timeline__stats">
            <span>Color FX:<b>{{ stats.colorfx || '—' }}</b><em :class="colorfxActive ? 'st-on' : 'st-off'">{{ colorfxActive ? 'ON' : 'OFF' }}</em></span>
            <span>Beat FX:<b>{{ beatfx.name || '—' }}</b><em :class="beatfx.on ? 'st-on' : 'st-off'">{{ beatfx.on ? 'ON' : 'OFF' }}</em></span>
          </div>
        </div>
        <Timeline :events="events" :version="version" :timeWindow="timeWindow" />
      </section>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, computed, watch, nextTick, onMounted, onBeforeUnmount } from 'vue'
import { useTestigoSocket } from '../composables/useTestigoSocket.js'
import { DEFAULT_SHOW, SHOW_LABELS, SHOW_HINTS } from '../config.js'
import Timeline from './Timeline.vue'

const { connected, onMessage, send } = useTestigoSocket()
const show = reactive({ ...DEFAULT_SHOW })
const status = reactive({ midi: false, audio: false, recording: false })
const obs = reactive({ connected: false, recording: false })
const bpm = ref(0)
const energy = ref(0)
const track = ref(null)
const log = ref([])
const labels = SHOW_LABELS
const hints = SHOW_HINTS

// línea de tiempo (array plano no reactivo + contador para redibujar)
const events = []
const version = ref(0)
const timeWindow = ref('60')

// preview
const boxEl = ref(null)
const iframeEl = ref(null)
const aspect = ref('9:16')
const stageW = ref(1080)
const stageH = ref(1920)
const scale = ref(0.2)
let ro = null

const stageStyle = computed(() => ({
  width: stageW.value + 'px',
  height: stageH.value + 'px',
  transform: 'scale(' + scale.value + ')',
}))

// grabación en navegador
const recording = ref(false)
const recTime = ref(0)
let mediaRecorder = null
let recChunks = []
let recComposite = null
let recCtx = null
let recLoop = 0
let recStartedAt = 0
let recTimer = 0

const notify = ref(null)
let notifyTimer = 0
function showNotify(text) {
  notify.value = text
  clearTimeout(notifyTimer)
  notifyTimer = setTimeout(() => { notify.value = null }, 3500)
}

const activeTricks = ref([])
let trickId = 0
const sessionStart = ref(null)
const colorfxOn = ref(false)
const colorfxKnob = ref(false)
const colorfxActive = computed(() => colorfxOn.value && colorfxKnob.value)
const beatfx = reactive({ name: null, on: false })

const recTimeText = computed(() => {
  const s = recTime.value
  return recording.value
    ? '● ' + Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0')
    : '—'
})

const stats = computed(() => {
  version.value // dependencia
  const tricks = events.filter((e) => e.type === 'trick').length
  let colorfx = null
  for (let i = events.length - 1; i >= 0; i--) {
    if (events[i].type === 'colorfx') { colorfx = events[i].name || 'FX ' + events[i].code; break }
  }
  const t0 = events.length ? events[0].t : 0
  const t1 = events.length ? events[events.length - 1].t : 0
  const dur = Math.max(0, Math.round(t1 - t0))
  return {
    tricks,
    count: events.length,
    colorfx,
    durText: Math.floor(dur / 60) + ':' + String(dur % 60).padStart(2, '0'),
  }
})

function setAspect(a) {
  aspect.value = a
  const { w, h } = frameSize()
  stageW.value = w
  stageH.value = h
  nextTick(fit)
}

function frameSize() {
  return aspect.value === '9:16' ? { w: 1080, h: 1920 } : { w: 1920, h: 1080 }
}

function fit() {
  const box = boxEl.value
  if (!box) return
  const bw = box.clientWidth - 20
  const bh = box.clientHeight - 20
  if (bw <= 0 || bh <= 0) return
  scale.value = Math.min(bw / stageW.value, bh / stageH.value)
}

// ---- socket ----
function fmtElapsed(t) {
  if (sessionStart.value == null) sessionStart.value = t
  const s = Math.max(0, Math.round(t - sessionStart.value))
  return Math.floor(s / 60) + ':' + String(s % 60).padStart(2, '0')
}

function pushLog(type, text, t) {
  log.value.unshift({ type, text, elapsed: fmtElapsed(t ?? (Date.now() / 1000)) })
  log.value = log.value.slice(0, 20)
}

function addActiveTrick(label) {
  const t = { id: ++trickId, label }
  activeTricks.value.push(t)
  setTimeout(() => {
    activeTricks.value = activeTricks.value.filter((x) => x.id !== t.id)
  }, 2200)
}

function pushEvent(ev) {
  events.push(ev)
  if (events.length > 50000) events.splice(0, events.length - 50000)
  version.value++
}

function applyState(ev) {
  if (ev.type === 'status') {
    bpm.value = ev.bpm || bpm.value
    energy.value = ev.energy ?? energy.value
    status.midi = !!ev.midi
    status.audio = !!ev.audio
    status.recording = !!ev.recording
  } else if (ev.type === 'beat') {
    bpm.value = ev.bpm || bpm.value
    energy.value = ev.energy ?? energy.value
  } else if (ev.type === 'track') {
    track.value = ev
  } else if (ev.type === 'colorfx') {
    colorfxOn.value = ev.on !== false
  } else if (ev.type === 'beatfx') {
    beatfx.name = ev.name || beatfx.name
    beatfx.on = ev.on !== false
  } else if (ev.type === 'midi' && ev.label && ev.label.startsWith('filter')) {
    colorfxKnob.value = Math.abs(ev.value - 64) > 5
  }
}

onMessage((msg) => {
  if (msg.type === 'history') {
    const evs = msg.events || []
    for (const e of evs) { pushEvent(e); applyState(e) }
    return
  }
  if (msg.type === 'config') {
    Object.assign(show, msg.show || {})
    return
  }
  if (msg.type === 'obs_status') {
    const wasRec = obs.recording
    obs.connected = !!msg.connected
    obs.recording = !!msg.recording
    if (wasRec && !obs.recording) showNotify('Grabación OBS detenida — revisa la carpeta de OBS')
    return
  }
  pushEvent(msg)
  applyState(msg)
  if (msg.type === 'trick') {
    pushLog('trick', (msg.label || msg.name) + ' — deck ' + (msg.deck ?? '?'), msg.t)
    addActiveTrick(msg.label || msg.name || 'TRICK')
  } else if (msg.type === 'track') {
    pushLog('track', (msg.artist || '') + ' — ' + (msg.title || ''), msg.t)
  }
})

// ---- toggles ----
function toggle(k) {
  show[k] = !show[k]
  send({ type: 'config', show: { ...show } })
}
function reset() {
  Object.assign(show, DEFAULT_SHOW)
  send({ type: 'config', show: { ...show } })
}

// ---- OBS ----
function obsStart() { send({ type: 'obs', action: 'start' }) }
function obsStop() { send({ type: 'obs', action: 'stop' }) }

// ---- grabación en navegador ----
function pickMime() {
  const cands = ['video/webm;codecs=vp9', 'video/webm;codecs=vp8', 'video/webm']
  for (const m of cands) if (typeof MediaRecorder !== 'undefined' && MediaRecorder.isTypeSupported(m)) return m
  return ''
}

function getWebGLCanvas() {
  const doc = iframeEl.value && iframeEl.value.contentDocument
  return doc ? doc.querySelector('canvas.scene') : null
}

function clamp01(v) { return Math.max(0, Math.min(1, v || 0)) }

function drawRecFrame(gl, W, H) {
  const ctx = recCtx
  ctx.clearRect(0, 0, W, H)
  try { ctx.drawImage(gl, 0, 0, W, H) } catch (e) {}

  const pad = Math.round(W * 0.045)
  ctx.textBaseline = 'top'
  ctx.textAlign = 'left'

  ctx.fillStyle = '#c8ff00'
  ctx.fillRect(pad, pad, 12, 12)
  ctx.fillStyle = '#fff'
  ctx.font = '700 ' + Math.round(W * 0.018) + 'px "Space Grotesk", sans-serif'
  ctx.fillText('TESTIGO', pad + 20, pad - 2)

  if (show.bpm) {
    ctx.fillStyle = '#fff'
    ctx.font = '700 ' + Math.round(W * 0.085) + 'px "Space Grotesk", sans-serif'
    ctx.fillText(String(bpm.value || '—'), pad, pad + Math.round(H * 0.05))
    ctx.fillStyle = 'rgba(155,155,163,1)'
    ctx.font = '500 ' + Math.round(W * 0.014) + 'px "Space Grotesk", sans-serif'
    ctx.fillText('BPM', pad, pad + Math.round(H * 0.05) + Math.round(W * 0.095))
  }

  if (show.energy) {
    const bw = Math.round(W * 0.2), bh = 8
    const bx = pad, by = pad + Math.round(H * 0.175)
    ctx.fillStyle = 'rgba(255,255,255,0.12)'
    ctx.beginPath()
    ctx.roundRect(bx, by, bw, bh, 4)
    ctx.fill()
    ctx.fillStyle = '#c8ff00'
    ctx.beginPath()
    ctx.roundRect(bx, by, Math.max(bh, Math.round(bw * clamp01(energy.value))), bh, 4)
    ctx.fill()
  }

  if (show.track && track.value) {
    ctx.textAlign = 'right'
    const tx = W - pad
    ctx.fillStyle = '#fff'
    ctx.font = '600 ' + Math.round(W * 0.022) + 'px "Space Grotesk", sans-serif'
    ctx.fillText(track.value.title || '', tx, pad)
    ctx.fillStyle = 'rgba(155,155,163,1)'
    ctx.font = '500 ' + Math.round(W * 0.016) + 'px "Space Grotesk", sans-serif'
    ctx.fillText((track.value.artist || '') + '  ·  ' + (track.value.bpm || '') + ' BPM · ' + (track.value.key || ''), tx, pad + Math.round(W * 0.03))
    ctx.textAlign = 'left'
  }

  const ty = H - Math.round(H * 0.16)
  activeTricks.value.forEach((t, i) => {
    const txt = t.label.toUpperCase()
    ctx.font = '600 ' + Math.round(W * 0.024) + 'px "Space Grotesk", sans-serif'
    const tw = ctx.measureText(txt).width
    const bw = tw + Math.round(W * 0.05)
    const bh = Math.round(W * 0.042)
    const bx = (W - bw) / 2
    const by = ty - i * (bh + 10)
    ctx.fillStyle = 'rgba(200,255,0,0.12)'
    ctx.strokeStyle = 'rgba(200,255,0,0.5)'
    ctx.lineWidth = 2
    ctx.beginPath()
    ctx.roundRect(bx, by, bw, bh, bh / 2)
    ctx.fill()
    ctx.stroke()
    ctx.fillStyle = '#fff'
    ctx.textAlign = 'center'
    ctx.fillText(txt, W / 2, by + (bh - Math.round(W * 0.024)) / 2)
    ctx.textAlign = 'left'
  })

  const rx = W - pad - 8
  const ry = H - pad - 8
  ctx.fillStyle = '#ff2d2d'
  ctx.beginPath()
  ctx.arc(rx, ry, 8, 0, Math.PI * 2)
  ctx.fill()
  ctx.fillStyle = '#fff'
  ctx.font = '600 ' + Math.round(W * 0.017) + 'px "Space Grotesk", sans-serif'
  ctx.textAlign = 'right'
  ctx.fillText('REC ' + Math.floor(recTime.value / 60) + ':' + String(recTime.value % 60).padStart(2, '0'), rx - 16, ry - 10)
  ctx.textAlign = 'left'
}

function startRecording() {
  const gl = getWebGLCanvas()
  if (!gl) {
    pushLog('trick', 'El preview aún no cargó. Espera un momento e inténtalo.', Date.now() / 1000)
    return
  }
  const W = stageW.value
  const H = stageH.value
  recComposite = document.createElement('canvas')
  recComposite.width = W
  recComposite.height = H
  recCtx = recComposite.getContext('2d')
  const stream = recComposite.captureStream(30)
  const mime = pickMime()
  mediaRecorder = new MediaRecorder(stream, mime ? { mimeType: mime } : undefined)
  recChunks = []
  mediaRecorder.ondataavailable = (e) => { if (e.data && e.data.size) recChunks.push(e.data) }
  mediaRecorder.onstop = () => {
    const blob = new Blob(recChunks, { type: mime || 'video/webm' })
    const url = URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'testigo-' + Date.now() + '.webm'
    document.body.appendChild(a)
    a.click()
    a.remove()
    showNotify('Video guardado ✓')
    setTimeout(() => URL.revokeObjectURL(url), 4000)
  }
  mediaRecorder.start(250)
  recording.value = true
  recStartedAt = performance.now()
  recTime.value = 0
  recTimer = setInterval(() => {
    recTime.value = Math.floor((performance.now() - recStartedAt) / 1000)
  }, 500)
  const loop = () => {
    if (!recording.value) return
    recLoop = requestAnimationFrame(loop)
    drawRecFrame(gl, W, H)
  }
  loop()
}

function stopRecording() {
  recording.value = false
  cancelAnimationFrame(recLoop)
  clearInterval(recTimer)
  if (mediaRecorder && mediaRecorder.state !== 'inactive') mediaRecorder.stop()
}

onMounted(() => {
  nextTick(fit)
  ro = new ResizeObserver(fit)
  if (boxEl.value) ro.observe(boxEl.value)
})

onBeforeUnmount(() => {
  if (ro) ro.disconnect()
  if (recording.value) stopRecording()
})
</script>
