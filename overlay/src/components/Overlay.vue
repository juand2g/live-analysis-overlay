<template>
  <div class="overlay">
    <canvas ref="canvas" class="scene" v-show="show.visual"></canvas>

    <div class="hud">
      <div class="hud__tl" v-show="show.bpm || show.energy || show.brand">
        <div class="brand" v-show="show.brand">
          <span class="glitch" data-text="TESTIGO">TESTIGO</span>
          <span class="brand__sub">// live-analysis</span>
          <span class="phi">φ 1.618</span>
        </div>
        <div class="bpm" v-show="show.bpm">
          <span class="bpm__num">{{ bpm || '—' }}</span>
          <span class="bpm__label">BPM</span>
        </div>
        <div class="energy" v-show="show.energy">
          <div class="energy__bar" :style="{ width: (energy * 100) + '%' }"></div>
        </div>
      </div>

      <div class="hud__tr" v-show="show.track && track">
        <div class="card">
          <div class="card__title">{{ track.title }}</div>
          <div class="card__sub">{{ track.artist }}</div>
          <div class="card__meta">{{ track.bpm }} BPM · {{ track.key }}</div>
        </div>
      </div>

      <div class="hud__status" v-show="show.status">
        <span class="sys">SYS</span>
        <span class="stat" :class="{ on: connected }"><i class="led"></i>WS</span>
        <span class="stat" :class="{ on: status.midi }"><i class="led"></i>MIDI</span>
        <span class="stat" :class="{ on: status.audio }"><i class="led"></i>AUDIO</span>
        <span class="stat rec" :class="{ on: status.recording }"><i class="led"></i>REC</span>
      </div>

      <div class="hud__tricks" v-show="show.tricks">
        <transition-group name="trick">
          <div v-for="t in tricks" :key="t.id" class="trick">{{ t.label }}</div>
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

function addTrick(label) {
  const t = { id: ++trickId, label }
  tricks.value.push(t)
  setTimeout(() => {
    tricks.value = tricks.value.filter((x) => x.id !== t.id)
  }, 2200)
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
