<template>
  <Overlay v-if="!isControl" />
  <Dashboard v-else />
</template>

<script setup>
import { ref, onMounted, onUnmounted } from 'vue'
import Overlay from './components/Overlay.vue'
import Dashboard from './components/Dashboard.vue'

// /          -> overlay limpio (para OBS)
// /#control  -> studio unificado (para ti)
const isControl = ref(typeof window !== 'undefined' && window.location.hash === '#control')

function onHash() {
  isControl.value = window.location.hash === '#control'
}

onMounted(() => window.addEventListener('hashchange', onHash))
onUnmounted(() => window.removeEventListener('hashchange', onHash))
</script>
