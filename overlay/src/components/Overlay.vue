<template>
  <div class="overlay">
    <canvas ref="canvas" class="scene" v-show="show.visual"></canvas>

    <div class="hud">
      <div class="hud__tl" v-show="show.bpm || show.energy">
        <div v-show="show.bpm" class="bpm__wrap">
          <span class="bpm__num">{{ bpm || '—' }}</span>
          <span class="bpm__label">BPM</span>
        </div>
        <div class="energy" v-show="show.energy">
          <div class="energy__bar" :style="{ width: (energy * 100) + '%' }"></div>
        </div>
      </div>

      <div class="hud__tr" v-if="show.track && track">
        <div class="card">
          <div class="card__title">{{ track.title }}</div>
          <div class="card__sub">{{ track.artist }}</div>
          <div class="card__meta">{{ track.bpm }} BPM · {{ track.key }}</div>
        </div>
      </div>

      <div class="hud__tricks" v-show="show.tricks">
        <transition-group name="trick">
          <div v-for="t in tricks" :key="t.id" class="trick" :style="{ left: (t.pos.x * 100) + '%', top: (t.pos.y * 100) + '%' }">{{ t.label }}</div>
        </transition-group>
      </div>
    </div>
  </div>
</template>

<script setup>
import { ref, reactive, onMounted, watch } from 'vue'
import { createTestigoScene } from '../three/scene.js'
import { useTestigoSocket } from '../composables/useTestigoSocket.js'
import { DEFAULT_SHOW } from '../config.js'

const canvas = ref(null)
const bpm = ref(0)
const energy = ref(0)
const track = ref(null)
const tricks = ref([])
const status = reactive({ midi: false, audio: false, recording: false })
const show = reactive({ ...DEFAULT_SHOW })

let scene = null
let trickId = 0

const { connected, onMessage } = useTestigoSocket()

function badgePos(label) {
  const l = (label || '').toUpperCase()
  const deckMatch = l.match(/(?:FADER|EQ|TEMPO|TRIM)\s*([1-4])/)
  const deck = deckMatch ? parseInt(deckMatch[1]) : 0
  if (l.startsWith('CROSSFADER')) return { x: 0.5, y: 0.92 }
  if (l.startsWith('FADER CUT')) return { x: 0.5, y: 0.86 }
  if (l.startsWith('FADER')) {
    const xs = { 1: 0.16, 2: 0.42, 3: 0.58, 4: 0.84 }
    return { x: xs[deck] || 0.5, y: 0.8 }
  }
  if (l.startsWith('EQ KILL')) return { x: 0.2, y: 0.24 }
  if (l.startsWith('EQ')) {
    const xs = { 1: 0.2, 2: 0.8, 3: 0.2, 4: 0.8 }
    const ys = { 1: 0.24, 2: 0.24, 3: 0.16, 4: 0.16 }
    return { x: xs[deck] || 0.2, y: ys[deck] || 0.24 }
  }
  if (l.startsWith('COLOR FX') || l.startsWith('FILTER SWEEP')) return { x: 0.5, y: 0.12 }
  if (l.startsWith('BEAT FX')) return { x: 0.5, y: 0.06 }
  if (l.startsWith('TEMPO')) return { x: 0.14, y: 0.78 }
  if (l.startsWith('TRIM')) return { x: 0.2, y: 0.32 }
  if (l.startsWith('HOT CUE') || l.startsWith('PAD FX') || l.startsWith('BEAT JUMP') || l.startsWith('SAMPLE')) return { x: 0.28, y: 0.55 }
  if (l.startsWith('LOOP')) return { x: 0.26, y: 0.4 }
  if (l.startsWith('BACKSPIN') || l.startsWith('SCRATCH')) return { x: 0.5, y: 0.5 }
  if (l.startsWith('PLAY') || l.startsWith('CUE')) return { x: 0.3, y: 0.62 }
  return { x: 0.5, y: 0.5 }
}

function addTrick(label) {
  const t = { id: ++trickId, label, pos: badgePos(label) }
  tricks.value.push(t)
  setTimeout(() => {
    tricks.value = tricks.value.filter((x) => x.id !== t.id)
  }, 2400)
}

onMessage((msg) => {
  if (msg.type === 'beat') {
    bpm.value = msg.bpm || bpm.value
    energy.value = msg.energy ?? energy.value
    scene && scene.pulse()
  } else if (msg.type === 'status') {
    bpm.value = msg.bpm || bpm.value
    energy.value = msg.energy ?? energy.value
    status.midi = !!msg.midi
    status.audio = !!msg.audio
    status.recording = !!msg.recording
  } else if (msg.type === 'trick') {
    addTrick(msg.label || msg.name || 'TRICK')
    scene && scene.pulse()
  } else if (msg.type === 'track') {
    track.value = msg
  } else if (msg.type === 'config') {
    Object.assign(show, msg.show || {})
  }
})

watch(energy, (v) => scene && scene.setEnergy(v))

onMounted(() => {
  scene = createTestigoScene(canvas.value)
})
</script>
