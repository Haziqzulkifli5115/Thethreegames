<script setup lang="ts">
// 2.5D manor: parallax layers (sky and snow, walls, furniture, candle light).
const props = defineProps<{ room: string; roomName: string }>()
const stage = ref<HTMLElement | null>(null)
const { bind, layer } = useParallax()
onMounted(() => bind(stage.value))
const sky = layer(6), wall = layer(14), props1 = layer(26), front = layer(40)
const FURNITURE: Record<string, string[]> = {
  hall: ['🪞', '🕰️', '🪴'],
  r1: ['📚', '🗿', '🔥'],
  r2: ['🎹', '🎼', '🕯️'],
  r3: ['🌨️', '🪟', '🧤'],
  r4: ['🫖', '🍶', '🔪'],
}
const TINT: Record<string, string> = { hall: '#2b1a55', r1: '#3a1f2a', r2: '#1f2450', r3: '#1b3550', r4: '#3a2a18' }
const flakes = Array.from({ length: 40 }, (_, i) => ({ left: (i * 37) % 100, delay: (i * 0.37) % 6, size: 2 + (i % 3) }))
</script>

<template>
  <div ref="stage" class="stage manor" :style="{ '--tint': TINT[room] || TINT.hall }">
    <div class="layer sky" :style="sky">
      <div class="moon" />
      <div v-for="(f, i) in flakes" :key="i" class="flake" :style="{ left: f.left + '%', animationDelay: f.delay + 's', width: f.size + 'px', height: f.size + 'px' }" />
    </div>
    <div class="layer wall" :style="wall">
      <div class="window w1" /><div class="window w2" /><div class="window w3" />
      <div class="floor" />
    </div>
    <Transition name="pan" mode="out-in">
      <div :key="room" class="layer furniture" :style="props1">
        <span v-for="(f, i) in FURNITURE[room] || FURNITURE.hall" :key="i" class="item" :class="`i${i}`">{{ f }}</span>
      </div>
    </Transition>
    <div class="layer front" :style="front">
      <div class="candle-light" />
    </div>
    <div class="room-label mono">{{ roomName }}</div>
    <div class="content"><slot /></div>
  </div>
</template>

<style scoped>
.manor { height: 340px; background: #05030f; }
.sky { background: radial-gradient(800px 300px at 70% 10%, #2a3a80 0%, transparent 60%), linear-gradient(#0b0a2a, #120a33); }
.moon { position: absolute; top: 60px; right: 22%; width: 70px; height: 70px; border-radius: 50%; background: #f6f1d0; box-shadow: 0 0 40px #f6f1d0, 0 0 120px #8fa2ff; }
.flake { position: absolute; top: -10px; border-radius: 50%; background: #fff; opacity: 0.8; animation: snow 6s linear infinite; }
@keyframes snow { to { transform: translate3d(-30px, 420px, 0); } }
.window { position: absolute; top: 70px; width: 110px; height: 150px; border-radius: 55px 55px 4px 4px; border: 6px solid #2a1a10; overflow: hidden; background: radial-gradient(40px 40px at 70% 25%, #f6f1d0 0 14px, rgba(246,241,208,0.25) 15px, transparent 30px), linear-gradient(#0b0a2a, #22307a); box-shadow: 0 0 30px rgba(120, 140, 255, 0.25), inset 0 0 20px rgba(0,0,0,0.6); }
.window::after { content: ''; position: absolute; inset: -150px 0 0; background-image: radial-gradient(2px 2px at 20% 30%, #fff 50%, transparent 51%), radial-gradient(2px 2px at 60% 70%, #fff 50%, transparent 51%), radial-gradient(3px 3px at 80% 10%, #fff 50%, transparent 51%), radial-gradient(2px 2px at 40% 90%, #fff 50%, transparent 51%); background-size: 60px 75px; animation: winsnow 5s linear infinite; }
@keyframes winsnow { to { transform: translate(-10px, 150px); } }
.wall { background: linear-gradient(color-mix(in srgb, var(--tint) 80%, #000), color-mix(in srgb, var(--tint) 55%, #000)); transition: background 0.6s; }
.wall::before { content: ''; position: absolute; left: 0; right: 0; top: 250px; height: 14px; background: #2a1a10; box-shadow: 0 2px 0 rgba(255,255,255,0.05); }
.w1 { left: 18%; } .w2 { left: 44%; } .w3 { left: 70%; }
.floor { position: absolute; left: 0; right: 0; bottom: 0; height: 110px; background: repeating-linear-gradient(90deg, #2a170d 0 60px, #23130a 60px 120px); transform: perspective(400px) rotateX(35deg); transform-origin: bottom; box-shadow: inset 0 30px 40px rgba(0,0,0,0.6); }
.furniture .item { position: absolute; bottom: 90px; font-size: 64px; filter: drop-shadow(0 10px 10px rgba(0,0,0,0.7)) saturate(0.8); }
.i0 { left: 12%; } .i1 { left: 46%; font-size: 72px; } .i2 { right: 12%; }
.front { pointer-events: none; background: radial-gradient(600px 300px at 50% 120%, transparent 0%, rgba(0,0,0,0.8) 100%); }
.candle-light { position: absolute; inset: 0; background: radial-gradient(400px 260px at 30% 80%, rgba(255, 170, 60, 0.18), transparent 70%); animation: flame 3s infinite; }
@keyframes flame { 0%, 100% { opacity: 1; } 40% { opacity: 0.75; } 60% { opacity: 0.9; } }
.room-label { position: absolute; top: 14px; left: 18px; z-index: 3; color: #e8dcff; text-shadow: 0 0 10px var(--mystery); font-size: 1rem; letter-spacing: 0.1em; text-transform: uppercase; }
.content { position: absolute; inset: 0; z-index: 4; }
.pan-enter-active, .pan-leave-active { transition: opacity 0.35s, transform 0.35s; }
.pan-enter-from { opacity: 0; transform: translateX(60px); }
.pan-leave-to { opacity: 0; transform: translateX(-60px); }
</style>
