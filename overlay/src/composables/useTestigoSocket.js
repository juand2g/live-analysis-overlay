import { ref } from 'vue'

/**
 * Cliente WebSocket de TESTIGO.
 * - Recibe eventos del servidor (status/beat/trick/track/config).
 * - Permite enviar comandos (p. ej. configuración de capas desde el panel de control).
 * - Se reconecta automáticamente.
 */
export function useTestigoSocket(url = 'ws://127.0.0.1:8765') {
  const connected = ref(false)
  const last = ref(null)
  const listeners = []
  let ws = null
  let stopped = false

  function connect() {
    if (stopped) return
    ws = new WebSocket(url)
    ws.onopen = () => { connected.value = true }
    ws.onclose = () => {
      connected.value = false
      if (!stopped) setTimeout(connect, 2000)
    }
    ws.onerror = () => {}
    ws.onmessage = (e) => {
      try {
        const msg = JSON.parse(e.data)
        last.value = msg
        for (const fn of listeners) fn(msg)
      } catch (_) {}
    }
  }

  function onMessage(fn) { listeners.push(fn) }
  function send(obj) {
    if (ws && ws.readyState === WebSocket.OPEN) ws.send(JSON.stringify(obj))
  }
  function stop() { stopped = true; if (ws) ws.close() }

  connect()
  return { connected, last, onMessage, send, stop }
}
