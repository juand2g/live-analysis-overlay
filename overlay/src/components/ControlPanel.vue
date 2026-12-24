<template>
  <div class="control">
    <header class="ctrl__head">
      <h1>TESTIGO <span>// control</span></h1>
      <div class="ctrl__ws" :class="{ ok: connected }">
        <i class="dot"></i>{{ connected ? 'CONECTADO' : 'DESCONECTADO' }}
      </div>
    </header>

    <section class="grid">
      <div class="panel">
        <h2>Indicadores</h2>
        <div class="indrow">
          <div class="ind" :class="{ on: connected }"><i class="dot"></i>WebSocket</div>
          <div class="ind" :class="{ on: status.midi }"><i class="dot"></i>MIDI (FLX10)</div>
          <div class="ind" :class="{ on: status.audio }"><i class="dot"></i>Audio</div>
          <div class="ind rec" :class="{ on: status.recording }"><i class="dot"></i>Timeline (grabando)</div>
        </div>

        <div class="readout">
          <div class="big">{{ bpm || '—' }} <small>BPM</small></div>
          <div class="meter"><div class="meter__bar" :style="{ width: (energy * 100) + '%' }"></div></div>
        </div>

        <div class="demo" v-if="status.demo">MODO DEMO — sin hardware</div>
      </div>

      <div class="panel">
        <h2>Capas del overlay</h2>
        <label v-for="(v, k) in show" :key="k" class="toggle">
          <input type="checkbox" :checked="v" @change="toggle(k)" />
          <span class="switch"></span>
          <span class="name">{{ labels[k] || k }}</span>
        </label>
        <button class="btn" @click="reset">Restaurar todo</button>
      </div>

      <div class="panel">
        <h2>Eventos recientes</h2>
        <ul class="log">
          <li v-for="(e, i) in log" :key="i" :class="e.type">{{ e.text }}</li>
          <li v-if="!log.length" class="empty">Esperando eventos…</li>
        </ul>
      </div>
    </section>

    <footer class="ctrl__foot">
      <span>Overlay (OBS): <code>http://127.0.0.1:5173/</code></span>
      <span>Este panel: <code>http://127.0.0.1:5173/#control</code></span>
    </footer>
  </div>
</template>

<script setup>
import { ref, reactive } from 'vue'
import { useTestigoSocket } from '../composables/useTestigoSocket.js'
import { DEFAULT_SHOW, SHOW_LABELS } from '../config.js'

const { connected, onMessage, send } = useTestigoSocket()
const show = reactive({ ...DEFAULT_SHOW })
const status = reactive({ midi: false, audio: false, recording: false, demo: false })
const bpm = ref(0)
const energy = ref(0)
const log = ref([])
const labels = SHOW_LABELS

function pushLog(type, text) {
  log.value.unshift({ type, text })
  log.value = log.value.slice(0, 14)
}

onMessage((msg) => {
  if (msg.type === 'status') {
    bpm.value = msg.bpm || bpm.value
    energy.value = msg.energy ?? energy.value
    status.midi = !!msg.midi
    status.audio = !!msg.audio
    status.recording = !!msg.recording
    status.demo = !!msg.demo
  } else if (msg.type === 'config') {
    Object.assign(show, msg.show || {})
  } else if (msg.type === 'trick') {
    pushLog('trick', `${msg.label || msg.name} — deck ${msg.deck ?? '?'}`)
  } else if (msg.type === 'track') {
    pushLog('track', `${msg.artist} — ${msg.title}`)
  }
})

function toggle(k) {
  show[k] = !show[k]
  send({ type: 'config', show: { ...show } })
}

function reset() {
  Object.assign(show, DEFAULT_SHOW)
  send({ type: 'config', show: { ...show } })
}
</script>
