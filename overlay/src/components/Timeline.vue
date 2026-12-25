<template>
  <div class="tl">
    <div class="timeline__canvas-wrap" ref="wrap">
      <canvas ref="canvas" class="timeline__canvas" @mousemove="onChartMove" @mouseleave="onChartLeave"></canvas>
      <div v-if="!hasData" class="timeline__empty">Esperando datos de la sesión…</div>
      <div class="tl__tip" v-if="hover" :style="tipStyle">
        <div class="tl__tip-time">{{ fmt(hover.elapsed) }}</div>
        <div class="tl__tip-row"><span>BPM</span><b>{{ hover.bpm ? Math.round(hover.bpm) : '—' }}</b></div>
        <div class="tl__tip-row"><span>Audio</span><b>{{ pct(hover.audio) }}</b></div>
      </div>
    </div>
    <div class="tl__scrub-row" v-show="timeWindow !== 'all'">
      <button class="tl__arrow" title="Retroceder" @pointerdown="startNudge(-1)" @pointerup="stopNudge" @pointerleave="stopNudge" @pointercancel="stopNudge">‹</button>
      <div class="tl__scrub" ref="scrubWrap">
        <canvas ref="scrubCanvas" @pointerdown="onDown" @pointermove="onMove" @pointerup="onUp"></canvas>
      </div>
      <button class="tl__arrow" title="Avanzar" @pointerdown="startNudge(1)" @pointerup="stopNudge" @pointerleave="stopNudge" @pointercancel="stopNudge">›</button>
      <button class="tl__live" :class="{ on: following }" @click="following = true">{{ following ? '● LIVE' : 'PAUSA' }}</button>
    </div>
  </div>
</template>

<script setup>
import { ref, computed, onMounted, onBeforeUnmount } from 'vue'

const props = defineProps({
  events: { type: Array, default: () => [] },
  version: { type: Number, default: 0 },
  timeWindow: { type: String, default: '60' }, // '30' | '60' | 'all'
})

const wrap = ref(null)
const canvas = ref(null)
const scrubWrap = ref(null)
const scrubCanvas = ref(null)
const hasData = ref(false)
const following = ref(true)
const viewEnd = ref(0)

let raf = 0
let ro = null
let scrubRo = null
let dataCache = null
let dataVersion = -1
let nowRef = 0
let dragging = false

// colores
const LIME = 'rgba(200,255,0,'
const CYAN = 'rgba(0,229,255,'
const RED = 'rgba(255,45,45,'
const FADER_COLORS = ['#ff9f43', '#ff6b9d', '#2dd4bf', '#a78bfa']
const EQ_COLORS = { low: '#ff6b6b', mid: '#ffd93d', high: '#6bc5ff' }
const FX_COLOR = '#c084fc'
const BPM_MIN = 60
const BPM_MAX = 200

const LANES = [
  { key: 'energy', label: 'Audio', y0: 0, y1: 1, unit: '%', color: '#c8ff00' },
  { key: 'eq', label: 'EQ', y0: -1, y1: 1, unit: '', color: '#ff6b6b' },
  { key: 'faders', label: 'Faders', y0: 0, y1: 1, unit: '%', color: '#ff9f43' },
  { key: 'fx', label: 'Color FX', y0: -1, y1: 1, unit: '', color: '#c084fc' },
  { key: 'bpm', label: 'BPM', y0: BPM_MIN, y1: BPM_MAX, unit: '', color: '#00e5ff' },
]

function fmt(sec) {
  const m = Math.floor(sec / 60)
  const s = Math.floor(sec % 60)
  return m + ':' + String(s).padStart(2, '0')
}

function extract(events) {
  const energyPts = []
  const bpmPts = []
  const tricks = []
  const faders = {}
  const eqLatest = {}
  const eqLow = [], eqMid = [], eqHigh = []
  const filterLatest = {}
  const fxSeries = []
  let t0all = Infinity, t1 = -Infinity
  for (const e of events) {
    const t = e.t ?? 0
    if (t < t0all) t0all = t
    if (t > t1) t1 = t
    if (e.energy != null) energyPts.push([t, e.energy])
    if (e.bpm != null) bpmPts.push([t, e.bpm])
    if (e.type === 'trick') tricks.push(e)
    if (e.type === 'midi' && e.value != null && e.label) {
      const lb = e.label
      if (lb.startsWith('channel_fader') || lb === 'crossfader') {
        ;(faders[lb] || (faders[lb] = [])).push([t, e.value / 127])
      } else if (lb.startsWith('eq_')) {
        eqLatest[lb] = e.value
        const bands = { low: 0, mid: 0, high: 0 }
        const cnt = { low: 0, mid: 0, high: 0 }
        for (const [k, v] of Object.entries(eqLatest)) {
          let b = null
          if (k.startsWith('eq_low')) b = 'low'
          else if (k.startsWith('eq_mid')) b = 'mid'
          else if (k.startsWith('eq_hi')) b = 'high'
          if (b) { bands[b] += (v - 64) / 64; cnt[b]++ }
        }
        if (cnt.low) eqLow.push([t, bands.low / cnt.low])
        if (cnt.mid) eqMid.push([t, bands.mid / cnt.mid])
        if (cnt.high) eqHigh.push([t, bands.high / cnt.high])
      } else if (lb.startsWith('filter')) {
        filterLatest[lb] = e.value
        let sum = 0, n = 0
        for (const v of Object.values(filterLatest)) { sum += (v - 64) / 64; n++ }
        if (n) fxSeries.push([t, sum / n])
      }
    }
  }
  return { energyPts, bpmPts, tricks, faders, eqLow, eqMid, eqHigh, fxSeries, t0all, t1 }
}

function domain(cache) {
  const win = props.timeWindow === 'all' ? null : (parseInt(props.timeWindow) || 60)
  if (!cache || !cache.energyPts.length && !cache.bpmPts.length) {
    // sin datos aún
    const now = nowRef
    return win ? { t0: now - win, t1: now } : { t0: now - 60, t1: now }
  }
  if (!win) return { t0: cache.t0all, t1: Math.max(cache.t1, cache.t0all + 1) }
  const t1 = following.value ? nowRef : viewEnd.value
  return { t0: t1 - win, t1 }
}

function traceLine(ctx, pts, x, yOf) {
  if (!pts.length) return
  const step = Math.max(1, Math.floor(pts.length / 1500))
  ctx.beginPath()
  let started = false
  pts.forEach((pt, i) => {
    if (i % step !== 0 && i !== pts.length - 1) return
    const px = x(pt[0]), py = yOf(pt[1])
    if (!started) { ctx.moveTo(px, py); started = true } else { ctx.lineTo(px, py) }
  })
  ctx.stroke()
}

// Línea "escalón" que retiene el último valor (para faders/EQ/FX/crossfader):
// así la línea sigue visible aunque el control no se mueva.
function drawStep(ctx, pts, x, yOf, t0, t1) {
  if (!pts.length) return
  let lo = 0, hi = pts.length - 1, ans = -1
  while (lo <= hi) {
    const mid = (lo + hi) >> 1
    if (pts[mid][0] <= t0) { ans = mid; lo = mid + 1 } else { hi = mid - 1 }
  }
  ctx.beginPath()
  let started = false
  if (ans >= 0) { ctx.moveTo(x(t0), yOf(pts[ans][1])); started = true }
  for (let i = Math.max(0, ans + 1); i < pts.length; i++) {
    const px = x(pts[i][0]), py = yOf(pts[i][1])
    if (!started) { ctx.moveTo(px, py); started = true } else { ctx.lineTo(px, py) }
  }
  if (started) ctx.lineTo(x(t1), yOf(pts[pts.length - 1][1]))
  ctx.stroke()
}

function drawChart(ctx, w, h, cache) {
  const padL = 66, padR = 16, padT = 22, padB = 22
  const laneGap = 8
  const plotW = w - padL - padR
  const totalH = h - padT - padB - laneGap * (LANES.length - 1)
  const laneH = Math.max(16, totalH / LANES.length)
  const laneTop = (i) => padT + i * (laneH + laneGap)
  const laneY = (i, v) => {
    const ln = LANES[i]
    const nv = Math.max(ln.y0, Math.min(ln.y1, v))
    return laneTop(i) + (1 - (nv - ln.y0) / (ln.y1 - ln.y0)) * laneH
  }
  const { t0, t1 } = domain(cache)
  const span = Math.max(1, t1 - t0)
  const clampT = (t) => Math.max(t0, Math.min(t1, t))
  const x = (t) => padL + ((clampT(t) - t0) / span) * plotW

  // fondo alternado
  for (let i = 0; i < LANES.length; i++) {
    if (i % 2 === 1) {
      ctx.fillStyle = 'rgba(255,255,255,0.02)'
      ctx.fillRect(padL, laneTop(i) - laneGap / 2, plotW, laneH + laneGap)
    }
  }

  // línea central del carril EQ (boost arriba / cut abajo)
  ctx.strokeStyle = 'rgba(255,255,255,0.1)'
  ctx.lineWidth = 1
  ctx.beginPath()
  ctx.moveTo(padL, laneY(1, 0))
  ctx.lineTo(w - padR, laneY(1, 0))
  ctx.stroke()

  // trucos
  const fullTop = padT
  const fullBot = laneTop(LANES.length - 1) + laneH
  for (const tr of cache.tricks) {
    if (tr.t < t0 || tr.t > t1) continue
    const px = x(tr.t)
    ctx.strokeStyle = RED + '0.5)'
    ctx.lineWidth = 1
    ctx.beginPath(); ctx.moveTo(px, fullTop); ctx.lineTo(px, fullBot); ctx.stroke()
  }
  const shownTricks = cache.tricks.filter((tr) => tr.t >= t0 && tr.t <= t1).slice(-20)
  ctx.font = '600 9px "Space Grotesk", sans-serif'
  ctx.textAlign = 'center'
  let lastLx = -9999
  let row = 0
  for (const tr of shownTricks) {
    const px = x(tr.t)
    if (px - lastLx < 36) {
      row = (row + 1) % 2
    } else {
      row = 0
    }
    lastLx = px
    const label = (tr.label || tr.name || 'TRICK').toUpperCase()
    ctx.fillStyle = '#ff2d2d'
    ctx.fillText(label, px, padT - 8 - row * 8)
  }

  // energía (área + línea)
  const ei = 0
  if (cache.energyPts.length) {
    const step = Math.max(1, Math.floor(cache.energyPts.length / 1500))
    ctx.beginPath()
    cache.energyPts.forEach((pt, i) => {
      if (i % step !== 0 && i !== cache.energyPts.length - 1) return
      const px = x(clampT(pt[0])), py = laneY(ei, pt[1])
      i === 0 ? ctx.moveTo(px, py) : ctx.lineTo(px, py)
    })
    const last = cache.energyPts[cache.energyPts.length - 1]
    ctx.lineTo(x(t1), laneY(ei, last[1]))
    ctx.lineTo(x(t1), laneTop(ei) + laneH)
    ctx.lineTo(x(clampT(cache.energyPts[0][0])), laneTop(ei) + laneH)
    ctx.closePath()
    const grad = ctx.createLinearGradient(0, laneTop(ei), 0, laneTop(ei) + laneH)
    grad.addColorStop(0, LIME + '0.22)')
    grad.addColorStop(1, LIME + '0.01)')
    ctx.fillStyle = grad
    ctx.fill()
    ctx.strokeStyle = LIME + '0.85)'
    ctx.lineWidth = 1.4
    drawStep(ctx, cache.energyPts, x, (v) => laneY(ei, v), t0, t1)
  }

  // BPM
  ctx.strokeStyle = CYAN + '0.75)'
  ctx.lineWidth = 1.5
  drawStep(ctx, cache.bpmPts, x, (v) => laneY(4, v), t0, t1)

  // faders
  for (const [label, pts] of Object.entries(cache.faders)) {
    let color
    if (label === 'crossfader') color = '#ffffff'
    else {
      const n = parseInt(label.replace('channel_fader', '')) - 1
      color = FADER_COLORS[n] || '#888'
    }
    ctx.strokeStyle = color
    ctx.lineWidth = label === 'crossfader' ? 2 : 1.4
    drawStep(ctx, pts, x, (v) => laneY(2, v), t0, t1)
  }

  // EQ
  ctx.lineWidth = 1.4
  ctx.strokeStyle = EQ_COLORS.low
  drawStep(ctx, cache.eqLow, x, (v) => laneY(1, v), t0, t1)
  ctx.strokeStyle = EQ_COLORS.mid
  drawStep(ctx, cache.eqMid, x, (v) => laneY(1, v), t0, t1)
  ctx.strokeStyle = EQ_COLORS.high
  drawStep(ctx, cache.eqHigh, x, (v) => laneY(1, v), t0, t1)

  // Color FX
  ctx.strokeStyle = FX_COLOR
  ctx.lineWidth = 1.6
  drawStep(ctx, cache.fxSeries, x, (v) => laneY(3, v), t0, t1)

  // etiquetas de carril + mini escala
  ctx.font = '600 10px "Space Grotesk", sans-serif'
  ctx.textBaseline = 'middle'
  ctx.textAlign = 'left'
  for (let i = 0; i < LANES.length; i++) {
    const ln = LANES[i]
    const cy = laneTop(i) + laneH / 2
    ctx.fillStyle = ln.color || 'rgba(244,244,245,0.75)'
    ctx.fillText(ln.label, 6, cy)
    ctx.fillStyle = 'rgba(155,155,163,0.7)'
    ctx.font = '500 8px "Space Grotesk", sans-serif'
    ctx.textAlign = 'right'
    const topLbl = (ln.key === 'eq' || ln.key === 'fx') ? 'Boost' : (String(ln.y1) + ln.unit)
    const botLbl = (ln.key === 'eq' || ln.key === 'fx') ? 'Cut' : (String(ln.y0) + ln.unit)
    ctx.fillText(topLbl, w - padR + 2, laneTop(i) + 1)
    ctx.fillText(botLbl, w - padR + 2, laneTop(i) + laneH)
    ctx.font = '600 10px "Space Grotesk", sans-serif'
    ctx.textAlign = 'left'
  }
  ctx.textBaseline = 'alphabetic'

  // eje de tiempo
  ctx.fillStyle = 'rgba(155,155,163,0.8)'
  ctx.font = '500 9px "Space Grotesk", sans-serif'
  ctx.textAlign = 'left'
  const ticks = 6
  for (let i = 0; i <= ticks; i++) {
    const tt = t0 + (i / ticks) * span
    ctx.fillText(fmt(tt - t0), padL + (i / ticks) * plotW, h - 6)
  }
}

function drawScrub() {
  const sc = scrubCanvas.value
  const wEl = scrubWrap.value
  if (!sc || !wEl || !dataCache) return
  const w = wEl.clientWidth
  const h = wEl.clientHeight
  if (w < 10 || h < 10) return
  const dpr = Math.min(window.devicePixelRatio || 1, 2)
  if (sc.width !== Math.round(w * dpr) || sc.height !== Math.round(h * dpr)) {
    sc.width = Math.round(w * dpr)
    sc.height = Math.round(h * dpr)
  }
  const ctx = sc.getContext('2d')
  ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
  ctx.clearRect(0, 0, w, h)

  const total0 = dataCache.t0all
  const total1 = Math.max(nowRef, dataCache.t1)
  const totalSpan = Math.max(1, total1 - total0)
  const { t0, t1 } = domain(dataCache)
  const vx0 = Math.round(((t0 - total0) / totalSpan) * w)
  const vx1 = Math.round(((t1 - total0) / totalSpan) * w)

  // fondo
  ctx.fillStyle = 'rgba(255,255,255,0.05)'
  ctx.beginPath()
  ctx.roundRect(0, 0, w, h, 4)
  ctx.fill()
  // ventana (thumb)
  ctx.fillStyle = 'rgba(200,255,0,0.18)'
  ctx.strokeStyle = 'rgba(200,255,0,0.5)'
  ctx.lineWidth = 1
  ctx.beginPath()
  ctx.roundRect(Math.max(0, vx0), 1, Math.max(4, vx1 - vx0), h - 2, 3)
  ctx.fill()
  ctx.stroke()
  // marcador de "ahora"
  const nx = Math.round(((nowRef - total0) / totalSpan) * w)
  if (nx >= 0 && nx <= w) {
    ctx.strokeStyle = 'rgba(255,255,255,0.35)'
    ctx.beginPath(); ctx.moveTo(nx, 1); ctx.lineTo(nx, h - 1); ctx.stroke()
  }
}

function frame() {
  raf = requestAnimationFrame(frame)
  nowRef = Date.now() / 1000
  if (dataVersion !== props.version) {
    dataCache = extract(props.events)
    dataVersion = props.version
    hasData.value = props.events.length > 0
  }
  const c = canvas.value
  const wEl = wrap.value
  if (c && wEl) {
    const w = wEl.clientWidth
    const h = wEl.clientHeight
    if (w >= 10 && h >= 10) {
      const dpr = Math.min(window.devicePixelRatio || 1, 2)
      if (c.width !== Math.round(w * dpr) || c.height !== Math.round(h * dpr)) {
        c.width = Math.round(w * dpr)
        c.height = Math.round(h * dpr)
      }
      const ctx = c.getContext('2d')
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0)
      ctx.clearRect(0, 0, w, h)
      if (dataCache) drawChart(ctx, w, h, dataCache)
      if (hover.value) {
        ctx.strokeStyle = 'rgba(255,255,255,0.22)'
        ctx.lineWidth = 1
        ctx.beginPath()
        ctx.moveTo(hover.value.x, 0)
        ctx.lineTo(hover.value.x, h)
        ctx.stroke()
      }
    }
  }
  if (props.timeWindow !== 'all') drawScrub()
}

// scrubber pointer
function onDown(e) {
  dragging = true
  scrubTo(e)
}
function onMove(e) {
  if (dragging) scrubTo(e)
}
function onUp() {
  dragging = false
}
function scrubTo(e) {
  const wEl = scrubWrap.value
  if (!wEl || !dataCache) return
  const rect = wEl.getBoundingClientRect()
  const frac = Math.max(0, Math.min(1, (e.clientX - rect.left) / rect.width))
  const total0 = dataCache.t0all
  const total1 = Math.max(nowRef, dataCache.t1)
  const win = parseInt(props.timeWindow) || 60
  const end = total0 + frac * (total1 - total0)
  viewEnd.value = Math.max(total0 + win, Math.min(total1, end))
  following.value = false
}

// flechas de desplazamiento lento
let nudgeTimer = 0
function nudge(dir) {
  if (!dataCache) return
  const win = parseInt(props.timeWindow) || 60
  const total0 = dataCache.t0all
  const total1 = Math.max(nowRef, dataCache.t1)
  const cur = following.value ? total1 : viewEnd.value
  const step = win * 0.12
  viewEnd.value = Math.max(total0 + win, Math.min(total1, cur + dir * step))
  following.value = false
}
function startNudge(dir) {
  nudge(dir)
  stopNudge()
  nudgeTimer = setInterval(() => nudge(dir), 130)
}
function stopNudge() {
  if (nudgeTimer) { clearInterval(nudgeTimer); nudgeTimer = 0 }
}

// ---- tooltip ----
const hover = ref(null)
const tipStyle = computed(() => hover.value ? { left: hover.value.x + 14 + 'px', top: hover.value.y + 10 + 'px' } : {})

function valueAt(pts, t) {
  if (!pts || !pts.length) return null
  let lo = 0, hi = pts.length - 1, ans = -1
  while (lo <= hi) {
    const mid = (lo + hi) >> 1
    if (pts[mid][0] <= t) { ans = mid; lo = mid + 1 } else { hi = mid - 1 }
  }
  return ans >= 0 ? pts[ans][1] : null
}

function pct(v) { return v == null ? '—' : Math.round(v * 100) + '%' }

function onChartMove(e) {
  const c = canvas.value
  const wEl = wrap.value
  if (!c || !wEl || !dataCache) { hover.value = null; return }
  const rect = c.getBoundingClientRect()
  const mx = e.clientX - rect.left
  const my = e.clientY - rect.top
  const w = wEl.clientWidth
  const padL = 66, padR = 16
  if (mx < padL || mx > w - padR) { hover.value = null; return }
  const { t0, t1 } = domain(dataCache)
  const span = Math.max(1, t1 - t0)
  const t = t0 + ((mx - padL) / (w - padL - padR)) * span
  const v = (pts) => valueAt(pts, t)
  hover.value = {
    x: mx, y: my,
    elapsed: t - dataCache.t0all,
    audio: v(dataCache.energyPts),
    bpm: v(dataCache.bpmPts),
    f: [
      v(dataCache.faders['channel_fader1']),
      v(dataCache.faders['channel_fader2']),
      v(dataCache.faders['channel_fader3']),
      v(dataCache.faders['channel_fader4']),
    ],
    eq: [v(dataCache.eqLow), v(dataCache.eqMid), v(dataCache.eqHigh)],
    fx: v(dataCache.fxSeries),
  }
}

function onChartLeave() { hover.value = null }

onMounted(() => {
  raf = requestAnimationFrame(frame)
  ro = new ResizeObserver(() => {})
  ro.observe(wrap.value)
  if (scrubWrap.value) {
    scrubRo = new ResizeObserver(() => {})
    scrubRo.observe(scrubWrap.value)
  }
})

onBeforeUnmount(() => {
  cancelAnimationFrame(raf)
  stopNudge()
  if (ro) ro.disconnect()
  if (scrubRo) scrubRo.disconnect()
})
</script>
