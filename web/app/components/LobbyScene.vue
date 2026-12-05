<script setup lang="ts">
// The 3D lobby: a neon arcade room with one cabinet per game.
// Click a cabinet to play. If WebGL is not available the page shows the cards only.
import * as THREE from 'three'
import { EffectComposer } from 'three/examples/jsm/postprocessing/EffectComposer.js'
import { RenderPass } from 'three/examples/jsm/postprocessing/RenderPass.js'
import { UnrealBloomPass } from 'three/examples/jsm/postprocessing/UnrealBloomPass.js'
import { OutputPass } from 'three/examples/jsm/postprocessing/OutputPass.js'

type Game = { id: string; name: string; color: string; icon: string; tagline: string }
const props = defineProps<{ games: Game[]; highlight: string | null }>()
const emit = defineEmits<{ select: [id: string]; hover: [id: string | null]; failed: [] }>()

const host = ref<HTMLDivElement | null>(null)
let renderer: THREE.WebGLRenderer | null = null
let composer: EffectComposer | null = null
let frame = 0
let cleanup: (() => void) | null = null
const reduceMotion = import.meta.client && window.matchMedia('(prefers-reduced-motion: reduce)').matches

function screenTexture(game: Game) {
  const c = document.createElement('canvas')
  c.width = 512; c.height = 400
  const g = c.getContext('2d')!
  const grad = g.createLinearGradient(0, 0, 0, 400)
  grad.addColorStop(0, '#05021a'); grad.addColorStop(1, '#1a0b40')
  g.fillStyle = grad; g.fillRect(0, 0, 512, 400)
  g.strokeStyle = game.color; g.globalAlpha = 0.25
  for (let y = 0; y < 400; y += 6) { g.beginPath(); g.moveTo(0, y); g.lineTo(512, y); g.stroke() }
  g.globalAlpha = 1
  g.font = '120px "Segoe UI Emoji", "Apple Color Emoji", sans-serif'
  g.textAlign = 'center'; g.textBaseline = 'middle'
  g.fillText(game.icon, 256, 150)
  g.shadowColor = game.color; g.shadowBlur = 24
  g.fillStyle = game.color
  g.font = 'bold 44px "Lucida Console", "Courier New", monospace'
  g.fillText(game.name.toUpperCase(), 256, 280)
  g.shadowBlur = 0
  g.fillStyle = '#ffffff'
  g.font = '26px "Lucida Console", monospace'
  g.fillText('PRESS START', 256, 345)
  const t = new THREE.CanvasTexture(c)
  t.colorSpace = THREE.SRGBColorSpace
  return t
}

function sunTexture() {
  const c = document.createElement('canvas')
  c.width = 512; c.height = 512
  const g = c.getContext('2d')!
  const grad = g.createLinearGradient(0, 0, 0, 512)
  grad.addColorStop(0, '#ffe14d'); grad.addColorStop(0.5, '#ff3ea5'); grad.addColorStop(1, '#7a2cff')
  g.fillStyle = grad
  g.beginPath(); g.arc(256, 256, 250, 0, Math.PI * 2); g.fill()
  g.globalCompositeOperation = 'destination-out'
  for (let i = 0; i < 9; i++) { const y = 290 + i * 26; g.fillRect(0, y, 512, 4 + i * 1.6) }
  const t = new THREE.CanvasTexture(c)
  t.colorSpace = THREE.SRGBColorSpace
  return t
}

function buildCabinet(game: Game) {
  const color = new THREE.Color(game.color)
  const group = new THREE.Group()
  group.userData.id = game.id
  const body = new THREE.MeshStandardMaterial({ color: 0x150a35, roughness: 0.55, metalness: 0.35 })
  const trim = new THREE.MeshStandardMaterial({ color, emissive: color, emissiveIntensity: 1.4 })

  const base = new THREE.Mesh(new THREE.BoxGeometry(1.3, 1.1, 1.0), body)
  base.position.y = 0.55
  const top = new THREE.Mesh(new THREE.BoxGeometry(1.3, 1.3, 0.75), body)
  top.position.set(0, 1.75, -0.12)
  const panel = new THREE.Mesh(new THREE.BoxGeometry(1.3, 0.12, 0.55), body)
  panel.position.set(0, 1.14, 0.3); panel.rotation.x = -0.25
  const marquee = new THREE.Mesh(new THREE.BoxGeometry(1.34, 0.32, 0.8), trim)
  marquee.position.set(0, 2.52, -0.1)
  const screen = new THREE.Mesh(
    new THREE.PlaneGeometry(1.08, 0.86),
    new THREE.MeshBasicMaterial({ map: screenTexture(game), toneMapped: false }),
  )
  screen.position.set(0, 1.78, 0.26); screen.rotation.x = -0.12
  screen.userData.screen = true
  const stick = new THREE.Mesh(new THREE.CylinderGeometry(0.03, 0.03, 0.18), new THREE.MeshStandardMaterial({ color: 0x222222 }))
  stick.position.set(-0.3, 1.27, 0.36)
  const ball = new THREE.Mesh(new THREE.SphereGeometry(0.07, 16, 16), new THREE.MeshStandardMaterial({ color: 0xff3ea5, emissive: 0xff3ea5, emissiveIntensity: 0.6 }))
  ball.position.set(-0.3, 1.38, 0.36)
  const buttons = [0, 0.18, 0.36].map((x, i) => {
    const b = new THREE.Mesh(new THREE.CylinderGeometry(0.06, 0.06, 0.05, 16), new THREE.MeshStandardMaterial({ color: [0x2ef2ff, 0xffe14d, 0x4dff9a][i], emissive: [0x2ef2ff, 0xffe14d, 0x4dff9a][i], emissiveIntensity: 0.8 }))
    b.position.set(0.05 + x, 1.22, 0.33); b.rotation.x = -0.25
    return b
  })
  const edges = new THREE.LineSegments(
    new THREE.EdgesGeometry(new THREE.BoxGeometry(1.32, 2.7, 1.02)),
    new THREE.LineBasicMaterial({ color, transparent: true, opacity: 0.55 }),
  )
  edges.position.y = 1.35
  const glow = new THREE.PointLight(color, 6, 4, 2)
  glow.position.set(0, 1.8, 1.0)
  const pad = new THREE.Mesh(new THREE.RingGeometry(0.85, 0.95, 48), new THREE.MeshBasicMaterial({ color, transparent: true, opacity: 0.7, side: THREE.DoubleSide, toneMapped: false }))
  pad.rotation.x = -Math.PI / 2; pad.position.y = 0.01
  group.add(base, top, panel, marquee, screen, stick, ball, ...buttons, edges, glow, pad)
  group.userData.parts = { edges, glow, pad, trim }
  return group
}

onMounted(() => {
  const el = host.value
  if (!el) return
  try {
    renderer = new THREE.WebGLRenderer({ antialias: true, powerPreference: 'high-performance' })
  } catch {
    emit('failed')
    return
  }
  renderer.domElement.addEventListener('webglcontextlost', (e) => { e.preventDefault(); emit('failed') })
  renderer.setPixelRatio(Math.min(window.devicePixelRatio, 2))
  renderer.toneMapping = THREE.ACESFilmicToneMapping
  el.appendChild(renderer.domElement)

  const scene = new THREE.Scene()
  scene.background = new THREE.Color(0x07041a)
  scene.fog = new THREE.Fog(0x07041a, 10, 34)
  const camera = new THREE.PerspectiveCamera(45, 1, 0.1, 100)
  camera.position.set(0, 2.6, 7.6)

  scene.add(new THREE.AmbientLight(0x6b4cff, 0.6))
  const key = new THREE.DirectionalLight(0xffffff, 0.6)
  key.position.set(3, 6, 5)
  scene.add(key)

  // Synthwave floor and sky
  const grid = new THREE.GridHelper(80, 80, 0xff3ea5, 0x2ef2ff)
  ;(grid.material as THREE.Material).transparent = true
  ;(grid.material as THREE.Material).opacity = 0.35
  scene.add(grid)
  const floor = new THREE.Mesh(new THREE.PlaneGeometry(80, 80), new THREE.MeshStandardMaterial({ color: 0x0a0522, roughness: 0.25, metalness: 0.7 }))
  floor.rotation.x = -Math.PI / 2; floor.position.y = -0.01
  scene.add(floor)
  const sun = new THREE.Mesh(new THREE.PlaneGeometry(14, 14), new THREE.MeshBasicMaterial({ map: sunTexture(), transparent: true, fog: false, toneMapped: false }))
  sun.position.set(0, 5.2, -22)
  scene.add(sun)
  const starGeo = new THREE.BufferGeometry()
  const stars = new Float32Array(900)
  for (let i = 0; i < 300; i++) { stars[i * 3] = (Math.random() - 0.5) * 70; stars[i * 3 + 1] = 4 + Math.random() * 20; stars[i * 3 + 2] = -10 - Math.random() * 20 }
  starGeo.setAttribute('position', new THREE.BufferAttribute(stars, 3))
  scene.add(new THREE.Points(starGeo, new THREE.PointsMaterial({ color: 0xffffff, size: 0.07, fog: false })))
  // Floating neon sign
  const signC = document.createElement('canvas'); signC.width = 1024; signC.height = 160
  const sg = signC.getContext('2d')!
  sg.font = 'bold 110px "Lucida Console", "Courier New", monospace'; sg.textAlign = 'center'; sg.textBaseline = 'middle'
  sg.shadowColor = '#ff3ea5'; sg.shadowBlur = 30; sg.fillStyle = '#ff7cc4'; sg.fillText('AI ARCADE', 512, 85)
  const signTex = new THREE.CanvasTexture(signC); signTex.colorSpace = THREE.SRGBColorSpace
  const sign = new THREE.Mesh(new THREE.PlaneGeometry(6, 0.95), new THREE.MeshBasicMaterial({ map: signTex, transparent: true, toneMapped: false }))
  sign.position.set(0, 4.3, -2.2)
  scene.add(sign)

  const cabinets = props.games.map((game, i) => {
    const cab = buildCabinet(game)
    const x = (i - (props.games.length - 1) / 2) * 2.4
    cab.position.set(x, 0, -Math.abs(x) * 0.25)
    cab.rotation.y = -x * 0.12
    scene.add(cab)
    return cab
  })

  composer = new EffectComposer(renderer)
  composer.addPass(new RenderPass(scene, camera))
  const bloom = new UnrealBloomPass(new THREE.Vector2(1, 1), 0.55, 0.45, 0.4)
  composer.addPass(bloom)
  composer.addPass(new OutputPass())

  function resize() {
    const w = el.clientWidth, h = el.clientHeight
    renderer!.setSize(w, h, false)
    composer!.setSize(w, h)
    camera.aspect = w / h
    camera.position.z = w / h < 1.4 ? 9.6 : 7.6
    camera.updateProjectionMatrix()
  }
  resize()
  const ro = new ResizeObserver(resize)
  ro.observe(el)

  const raycaster = new THREE.Raycaster()
  const pointer = new THREE.Vector2(9, 9)
  const look = { x: 0, y: 0 }
  let hovered: string | null = null
  function pick(e: PointerEvent) {
    const r = el.getBoundingClientRect()
    pointer.set(((e.clientX - r.left) / r.width) * 2 - 1, -((e.clientY - r.top) / r.height) * 2 + 1)
    look.x = pointer.x; look.y = pointer.y
    raycaster.setFromCamera(pointer, camera)
    const hit = raycaster.intersectObjects(cabinets, true)[0]
    let id: string | null = null
    if (hit) { let o: THREE.Object3D | null = hit.object; while (o && !o.userData.id) o = o.parent; id = o?.userData.id ?? null }
    if (id !== hovered) { hovered = id; emit('hover', id) }
    el.style.cursor = id ? 'pointer' : 'default'
  }
  function click() { if (hovered) emit('select', hovered) }
  function leave() { hovered = null; emit('hover', null); look.x = 0; look.y = 0 }
  el.addEventListener('pointermove', pick)
  el.addEventListener('pointerleave', leave)
  el.addEventListener('click', click)

  const timer = new THREE.Timer()
  function loop() {
    frame = requestAnimationFrame(loop)
    timer.update(); const t = timer.getElapsed()
    const active = props.highlight
    cabinets.forEach((cab, i) => {
      const on = cab.userData.id === active
      const target = on ? 0.18 : 0
      cab.position.y += (target - cab.position.y) * 0.12
      if (!reduceMotion) cab.position.y += Math.sin(t * 1.6 + i) * 0.002
      const parts = cab.userData.parts
      parts.glow.intensity += ((on ? 14 : 5) - parts.glow.intensity) * 0.1
      parts.trim.emissiveIntensity = (on ? 2.4 : 1.2) + (reduceMotion ? 0 : Math.sin(t * 3 + i) * 0.15)
      parts.pad.rotation.z = t * (on ? 1.5 : 0.3)
      parts.edges.material.opacity = on ? 1 : 0.5
    })
    if (!reduceMotion) {
      grid.position.z = (t * 1.2) % 1
      camera.position.x += (look.x * 0.8 - camera.position.x) * 0.04
      camera.position.y += (2.6 + look.y * 0.35 - camera.position.y) * 0.04
      sign.position.y = 4.3 + Math.sin(t * 1.2) * 0.06
    }
    camera.lookAt(0, 1.5, 0)
    composer!.render()
  }
  loop()

  cleanup = () => {
    cancelAnimationFrame(frame)
    ro.disconnect()
    el.removeEventListener('pointermove', pick)
    el.removeEventListener('pointerleave', leave)
    el.removeEventListener('click', click)
    scene.traverse((o: any) => {
      o.geometry?.dispose?.()
      const mats = Array.isArray(o.material) ? o.material : o.material ? [o.material] : []
      mats.forEach((m: any) => { m.map?.dispose?.(); m.dispose?.() })
    })
    composer?.dispose()
    renderer?.dispose()
    renderer?.domElement.remove()
  }
})

onBeforeUnmount(() => cleanup?.())
</script>

<template>
  <div ref="host" class="lobby3d" role="img" aria-label="A neon arcade room with three game cabinets. Use the game cards below to choose with the keyboard." />
</template>

<style scoped>
.lobby3d { position: absolute; inset: 0; }
.lobby3d :deep(canvas) { display: block; width: 100%; height: 100%; }
</style>
