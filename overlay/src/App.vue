<template>
  <ControlPanel v-if="isControl" />
  <Overlay v-else />
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import Overlay from './components/Overlay.vue'
import ControlPanel from './components/ControlPanel.vue'

// Ruta por hash:  /          -> overlay (para OBS, limpio)
//                 /#control  -> panel de control (para ti, en el navegador)
const isControl = ref(typeof window !== 'undefined' && window.location.hash === '#control')

function onHash() {
  isControl.value = window.location.hash === '#control'
}

onMounted(() => window.addEventListener('hashchange', onHash))
onUnmounted(() => window.removeEventListener('hashchange', onHash))
</script>
