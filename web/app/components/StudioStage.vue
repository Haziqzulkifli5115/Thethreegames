<script setup lang="ts">
// 2.5D TV cooking studio: audience lights, sweeping spotlights, the counter and the crew.
const props = defineProps<{ active: string | null; onAir: boolean; score?: number | null }>()
const stage = ref<HTMLElement | null>(null)
const { bind, layer } = useParallax()
onMounted(() => bind(stage.value))
const back = layer(6), mid = layer(16), crewL = layer(26), front = layer(38)
const CREW = [
  { id: 'inspector', icon: '🕵️', name: 'Pantry inspector' },
  { id: 'chef', icon: '👩‍🍳', name: 'Chef' },
  { id: 'nutritionist', icon: '🥗', name: 'Nutritionist' },
  { id: 'critic', icon: '🧐', name: 'Food critic' },
]
</script>

<template>
  <div ref="stage" class="stage studio">
    <div class="layer back" :style="back">
      <div class="sign mono" :class="{ live: onAir }">FRIDGE WARS</div>
      <div class="onair mono" :class="{ live: onAir }">● ON AIR</div>
      <div class="bulbs"><span v-for="i in 28" :key="i" :style="{ animationDelay: (i * 0.08) + 's' }" /></div>
    </div>
    <div class="layer mid" :style="mid">
      <div class="spot s1" /><div class="spot s2" />
    </div>
    <div class="layer crew" :style="crewL">
      <div v-for="c in CREW" :key="c.id" class="station" :class="{ on: active === c.id }">
        <div class="avatar">{{ c.icon }}</div>
        <div class="label">{{ c.name }}</div>
        <div v-if="c.id === 'critic' && score != null" class="scorecard mono" :class="{ pass: score >= 7 }">{{ score }}</div>
        <div v-if="active === c.id && c.id === 'chef'" class="steam"><span /><span /><span /></div>
      </div>
    </div>
    <div class="layer front" :style="front"><div class="counter" /></div>
    <div class="content"><slot /></div>
  </div>
</template>

<style scoped>
.studio { height: 330px; background: #0c0518; }
.back { background: radial-gradient(900px 300px at 50% 0%, #4a1a3a, #0c0518 70%); }
.sign { position: absolute; top: 60px; left: 50%; transform: translateX(-50%); font-size: 2.4rem; font-weight: 700; letter-spacing: 0.2em; color: #5a3a2a; border: 3px solid #5a3a2a; padding: 6px 22px; border-radius: 12px; transition: all 0.4s; }
.sign.live { color: var(--orange); border-color: var(--orange); text-shadow: 0 0 10px var(--orange), 0 0 30px var(--orange); box-shadow: 0 0 20px var(--orange), inset 0 0 20px rgba(255, 138, 61, 0.3); }
.onair { position: absolute; top: 64px; right: 8%; color: #552; font-size: 0.9rem; padding: 4px 10px; border: 2px solid #552; border-radius: 6px; }
.onair.live { color: var(--red); border-color: var(--red); text-shadow: 0 0 10px var(--red); animation: flicker 2s infinite; }
.bulbs { position: absolute; top: 40px; left: 6%; right: 6%; display: flex; justify-content: space-between; }
.bulbs span { width: 8px; height: 8px; border-radius: 50%; background: var(--yellow); box-shadow: 0 0 8px var(--yellow); animation: bulb 1.4s infinite; }
@keyframes bulb { 50% { opacity: 0.25; } }
.spot { position: absolute; top: -40px; width: 260px; height: 520px; background: linear-gradient(rgba(255, 240, 200, 0.22), transparent 80%); clip-path: polygon(45% 0, 55% 0, 100% 100%, 0 100%); transform-origin: top center; animation: sweep 7s ease-in-out infinite alternate; mix-blend-mode: screen; }
.s1 { left: 20%; } .s2 { right: 20%; animation-delay: -3.5s; }
@keyframes sweep { from { transform: rotate(-18deg); } to { transform: rotate(18deg); } }
.crew { display: flex; justify-content: center; align-items: flex-end; gap: 6%; padding-bottom: 100px; }
.station { position: relative; text-align: center; transition: transform 0.3s, filter 0.3s; filter: brightness(0.55) saturate(0.6); }
.station.on { transform: translateY(-14px) scale(1.12); filter: brightness(1.1) drop-shadow(0 0 18px var(--orange)); }
.avatar { font-size: 64px; line-height: 1; }
.label { font-size: 0.75rem; color: var(--ink-dim); margin-top: 4px; }
.station.on .label { color: var(--orange); font-weight: 700; }
.scorecard { position: absolute; top: -30px; right: -34px; background: #fff; color: #c00; font-size: 1.6rem; font-weight: 800; padding: 2px 10px; border-radius: 6px; transform: rotate(8deg); animation: flip 0.6s; }
.scorecard.pass { color: #0a7a3a; }
@keyframes flip { from { transform: rotateY(90deg) rotate(8deg); } }
.steam { position: absolute; top: -26px; left: 50%; }
.steam span { position: absolute; width: 10px; height: 26px; border-radius: 50%; background: rgba(255,255,255,0.35); filter: blur(4px); animation: steam 1.6s infinite; }
.steam span:nth-child(2) { left: 14px; animation-delay: 0.4s; } .steam span:nth-child(3) { left: -14px; animation-delay: 0.8s; }
@keyframes steam { from { transform: translateY(0); opacity: 0.8; } to { transform: translateY(-30px); opacity: 0; } }
.front { pointer-events: none; }
.counter { position: absolute; left: 0; right: 0; bottom: 0; height: 140px; background: linear-gradient(#e8e0d0 0 14px, #a37b5c 14px, #6b4b35); box-shadow: 0 -10px 30px rgba(0,0,0,0.5); transform: perspective(500px) rotateX(18deg); transform-origin: bottom; }
.content { position: absolute; inset: 0; z-index: 4; pointer-events: none; }
</style>
