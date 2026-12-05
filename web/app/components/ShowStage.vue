<script setup lang="ts">
// 2.5D game-show stage: light wall, sweeping beams, podiums for you and three AI contestants.
const props = defineProps<{ scores: Record<string, number> | null; picks?: Record<string, number | null> | null; correct?: number | null; thinking?: boolean }>()
const stage = ref<HTMLElement | null>(null)
const { bind, layer } = useParallax()
onMounted(() => bind(stage.value))
const back = layer(6), beams = layer(14), pods = layer(28)
const PODIUMS = [
  { id: 'player', name: 'You', icon: '😎', color: 'var(--yellow)' },
  { id: 'rookie', name: 'Rookie', icon: '🐣', color: 'var(--green)' },
  { id: 'professor', name: 'Professor', icon: '🧑‍🏫', color: 'var(--violet)' },
  { id: 'joker', name: 'Joker', icon: '🃏', color: 'var(--pink)' },
]
const LETTERS = ['A', 'B', 'C', 'D']
function state(id: string) {
  if (!props.picks || props.correct == null) return ''
  const p = props.picks[id]
  return p == null ? 'none' : p === props.correct ? 'right' : 'wrong'
}
</script>

<template>
  <div ref="stage" class="stage show">
    <div class="layer back" :style="back">
      <div class="wallgrid"><span v-for="i in 60" :key="i" :style="{ animationDelay: ((i * 7) % 20) * 0.1 + 's' }" /></div>
      <div class="title mono">QUIZ SHOWDOWN</div>
    </div>
    <div class="layer beams" :style="beams"><div class="beam b1" /><div class="beam b2" /><div class="beam b3" /></div>
    <div class="layer pods" :style="pods">
      <div v-for="p in PODIUMS" :key="p.id" class="pod" :class="[state(p.id), { thinking: thinking && p.id !== 'player' }]" :style="{ '--c': p.color }">
        <div class="face">{{ p.icon }}</div>
        <div class="desk">
          <div class="score mono">{{ scores?.[p.id] ?? 0 }}</div>
          <div class="nm">{{ p.name }}</div>
        </div>
        <div v-if="picks && correct != null" class="pick mono">{{ picks[p.id] == null ? '—' : LETTERS[picks[p.id]!] }}</div>
        <div v-if="thinking && p.id !== 'player'" class="bubble">…</div>
      </div>
    </div>
    <div class="floorglow" />
  </div>
</template>

<style scoped>
.show { height: 330px; background: #040818; }
.back { background: radial-gradient(900px 260px at 50% 0%, #0c3a5a, #040818 70%); }
.wallgrid { position: absolute; top: 40px; left: 10%; right: 10%; display: grid; grid-template-columns: repeat(20, 1fr); gap: 6px; opacity: 0.6; }
.wallgrid span { height: 12px; border-radius: 3px; background: var(--cyan); opacity: 0.15; animation: wall 2s infinite; }
@keyframes wall { 50% { opacity: 0.6; box-shadow: 0 0 8px var(--cyan); } }
.title { position: absolute; top: 120px; left: 50%; transform: translateX(-50%); font-size: 1.8rem; font-weight: 700; color: var(--cyan); letter-spacing: 0.2em; text-shadow: 0 0 12px var(--cyan), 0 0 30px var(--cyan); white-space: nowrap; }
.beam { position: absolute; bottom: 0; width: 180px; height: 420px; background: linear-gradient(to top, rgba(46, 242, 255, 0.25), transparent); clip-path: polygon(40% 100%, 60% 100%, 100% 0, 0 0); transform-origin: bottom center; animation: beam 6s ease-in-out infinite alternate; mix-blend-mode: screen; }
.b1 { left: 10%; } .b2 { left: 45%; animation-delay: -2s; background: linear-gradient(to top, rgba(255, 62, 165, 0.22), transparent); } .b3 { right: 10%; animation-delay: -4s; }
@keyframes beam { from { transform: rotate(-20deg); } to { transform: rotate(20deg); } }
.pods { display: flex; justify-content: center; align-items: flex-end; gap: 5%; padding-bottom: 34px; }
.pod { position: relative; display: flex; flex-direction: column; align-items: center; transition: transform 0.3s; }
.face { font-size: 54px; line-height: 1; margin-bottom: -4px; filter: drop-shadow(0 6px 8px rgba(0,0,0,0.6)); }
.pod.thinking .face { animation: bob 0.6s infinite alternate; }
@keyframes bob { to { transform: translateY(-5px) rotate(-4deg); } }
.desk { width: 120px; padding: 8px 6px 10px; border-radius: 10px 10px 4px 4px; background: linear-gradient(#1a1440, #0a0820); border: 2px solid var(--c); box-shadow: 0 0 16px color-mix(in srgb, var(--c) 40%, transparent); text-align: center; }
.score { font-size: 1.6rem; font-weight: 800; color: var(--c); text-shadow: 0 0 10px var(--c); }
.nm { font-size: 0.8rem; color: var(--ink-dim); }
.pick { position: absolute; top: -18px; right: -6px; width: 34px; height: 34px; border-radius: 50%; display: grid; place-items: center; font-weight: 800; background: #222; border: 2px solid #666; }
.pod.right .pick { background: var(--green); color: #022; border-color: #fff; box-shadow: 0 0 14px var(--green); }
.pod.wrong .pick { background: var(--red); color: #200; border-color: #fff; }
.pod.right { transform: translateY(-8px); }
.bubble { position: absolute; top: -26px; left: 6px; background: #fff; color: #000; border-radius: 12px; padding: 0 8px; font-weight: 800; }
.floorglow { position: absolute; left: 0; right: 0; bottom: 0; height: 40px; background: linear-gradient(transparent, rgba(46, 242, 255, 0.15)); pointer-events: none; }
</style>
