import * as THREE from 'three'

/**
 * Escena reactiva de TESTIGO: anillo de puntos + núcleo que pulsa al beat
 * y reacciona a la energía del audio. Fondo transparente (para OBS).
 */
export function createTestigoScene(canvas) {
  const renderer = new THREE.WebGLRenderer({ canvas, alpha: true, antialias: true, preserveDrawingBuffer: true })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio || 1, 2))

  const scene = new THREE.Scene()
  const camera = new THREE.PerspectiveCamera(60, 1, 0.1, 100)
  camera.position.z = 9

  const group = new THREE.Group()
  const COUNT = 1600
  const positions = new Float32Array(COUNT * 3)
  const colors = new Float32Array(COUNT * 3)

  const lime = new THREE.Color('#c8ff00')
  const cyan = new THREE.Color('#00e5ff')

  for (let i = 0; i < COUNT; i++) {
    const r = 2.4 + Math.random() * 3.6
    const a = Math.random() * Math.PI * 2
    positions[i * 3] = Math.cos(a) * r
    positions[i * 3 + 1] = Math.sin(a) * r
    positions[i * 3 + 2] = (Math.random() - 0.5) * 2.6
    const c = Math.random() > 0.5 ? lime : cyan
    colors[i * 3] = c.r
    colors[i * 3 + 1] = c.g
    colors[i * 3 + 2] = c.b
  }

  const geo = new THREE.BufferGeometry()
  geo.setAttribute('position', new THREE.BufferAttribute(positions, 3))
  geo.setAttribute('color', new THREE.BufferAttribute(colors, 3))
  const points = new THREE.Points(geo, new THREE.PointsMaterial({
    size: 0.055,
    vertexColors: true,
    blending: THREE.AdditiveBlending,
    depthWrite: false,
    transparent: true,
  }))

  const core = new THREE.Mesh(
    new THREE.SphereGeometry(0.6, 32, 32),
    new THREE.MeshBasicMaterial({
      color: 0xc8ff00,
      transparent: true,
      opacity: 0.85,
      blending: THREE.AdditiveBlending,
      depthWrite: false,
    })
  )

  group.add(points, core)
  scene.add(group)

  const state = { energy: 0, pulse: 0, rotation: 0 }

  function resize() {
    const w = canvas.clientWidth || window.innerWidth
    const h = canvas.clientHeight || window.innerHeight
    renderer.setSize(w, h, false)
    camera.aspect = w / h
    camera.updateProjectionMatrix()
  }
  resize()
  window.addEventListener('resize', resize)

  function tick() {
    requestAnimationFrame(tick)
    state.pulse *= 0.92
    state.rotation += 0.002 + state.energy * 0.02
    group.rotation.z = state.rotation
    group.rotation.y = Math.sin(state.rotation) * 0.4

    const s = 1 + state.energy * 0.55 + state.pulse * 0.22
    points.scale.setScalar(s)
    core.scale.setScalar(1 + state.energy * 0.8 + state.pulse * 0.6)
    core.material.opacity = 0.4 + state.energy * 0.6
    renderer.render(scene, camera)
  }
  tick()

  return {
    setEnergy(e) { state.energy = Math.max(0, Math.min(1, e)) },
    pulse() { state.pulse = 1 },
    resize,
  }
}
