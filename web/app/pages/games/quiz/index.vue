<script setup lang="ts">
const q = useQuiz()
const { play } = useSfx()
const tut = useTutorial('quiz')
const loading = ref(true)
const loadError = ref('')
const topic = ref('')
const secondsLeft = ref(0)
const chosen = ref<number | null>(null)
let timer: ReturnType<typeof setInterval> | null = null
const LETTERS = ['A', 'B', 'C', 'D']

const STEPS = [
  { icon: '🎯', text: 'Pick a topic. The question writer makes 5 multiple-choice questions, one per round.' },
  { icon: '⏱️', text: 'You have 30 seconds per question. The timer runs on the server, so a late answer does not count.' },
  { icon: '🤖', text: 'Three AI contestants answer at the same time: the rookie, the professor and the joker. None of them can see the answer key, or each other.' },
  { icon: '💯', text: '10 points for each right answer. The game\'s code compares picks with the key; the AI never scores.' },
  { icon: '🏆', text: 'Your points add up on the leaderboard across every finished game.' },
]

onMounted(async () => {
  try { await q.load() } catch (e: any) { loadError.value = e.message }
  loading.value = false
})
onBeforeUnmount(() => { if (timer) clearInterval(timer) })

const g = computed(() => q.game.value)
const current = computed(() => g.value?.current)
const last = computed(() => g.value?.history?.at(-1) || null)
const showReveal = computed(() => g.value && !current.value && last.value)

watch(() => current.value?.number, () => {
  chosen.value = null
  if (timer) clearInterval(timer)
  if (!current.value) return
  secondsLeft.value = current.value.seconds_left
  play('whoosh')
  timer = setInterval(() => {
    secondsLeft.value = Math.max(0, secondsLeft.value - 1)
    if (secondsLeft.value <= 5 && secondsLeft.value > 0) play('tick')
    if (secondsLeft.value === 0) { play('buzzer'); clearInterval(timer!) }
  }, 1000)
}, { immediate: true })

watch(() => g.value?.history?.length, (n, o) => {
  if (!n || n === o || !last.value) return
  const right = last.value.picks.player === last.value.correct
  play(last.value.skipped ? 'click' : right ? 'ding' : 'fail')
  if (g.value?.status === 'finished') setTimeout(() => play('success'), 700)
})

async function begin(t?: string) {
  const chosenTopic = (t ?? topic.value).trim()
  if (!chosenTopic) return
  play('coin')
  await q.start(chosenTopic)
}
async function pick(i: number) {
  if (chosen.value !== null || !current.value) return
  chosen.value = i
  play('click')
  setTimeout(() => play('drumroll'), 150)
  await q.answer(i)
  if (q.error.value) chosen.value = null
}
async function nextRound() { play('click'); await q.next() }
function newGame() { q.reset(); play('click') }
const ringStyle = computed(() => {
  const total = q.info.value?.seconds || 30
  const pct = (secondsLeft.value / total) * 100
  const color = secondsLeft.value <= 5 ? 'var(--red)' : secondsLeft.value <= 10 ? 'var(--yellow)' : 'var(--cyan)'
  return { background: `conic-gradient(${color} ${pct}%, rgba(255,255,255,0.08) 0)` }
})
const ranking = computed(() => {
  if (!g.value) return []
  return Object.entries(g.value.scores as Record<string, number>).sort((a, b) => b[1] - a[1])
})
const NAMES: Record<string, string> = { player: 'You', rookie: 'Rookie', professor: 'Professor', joker: 'Joker' }
</script>

<template>
  <div class="wrap page">
    <GameHeader game="quiz" @help="tut.show()">
      <span v-if="g" class="tag mono neon-cyan">Round {{ g.round }} / {{ g.rounds_total }} · {{ g.topic }}</span>
    </GameHeader>
    <TutorialModal :open="tut.open.value" title="Quiz Showdown" color="var(--quiz)" :steps="STEPS" @close="tut.close()" />

    <div v-if="loading" class="dim"><span class="spinner" /> Lights, camera…</div>
    <div v-else-if="loadError" class="notice error">{{ loadError }}</div>

    <div v-else class="play">
      <div class="main">
        <ShowStage :scores="g?.scores || null" :picks="showReveal ? last.picks : null" :correct="showReveal ? last.correct : null" :thinking="q.busy.value && !!g" />

        <!-- Topic picker -->
        <form v-if="!g" class="panel" @submit.prevent="begin()">
          <h2 class="neon neon-cyan">Choose tonight's topic</h2>
          <div class="topics">
            <button v-for="t in q.info.value.topics" :key="t" type="button" class="btn small" :disabled="q.busy.value" @click="begin(t)">{{ t }}</button>
          </div>
          <div class="row" style="margin-top: 14px">
            <input v-model="topic" maxlength="40" placeholder="…or type your own, like 'Volcanoes'" aria-label="Your own topic">
            <button class="btn big" :disabled="q.busy.value || topic.trim().length < 2"><span v-if="q.busy.value" class="spinner" /> Start the show</button>
          </div>
          <p class="dim small">{{ q.info.value.rounds }} rounds · {{ q.info.value.seconds }} seconds each · {{ q.info.value.points }} points per right answer</p>
          <div v-if="q.error.value" class="notice error" role="alert">{{ q.error.value }}</div>
        </form>

        <!-- Open question -->
        <div v-else-if="current" class="panel question">
          <div class="row">
            <span class="tag mono">Question {{ current.number }}</span>
            <span class="spacer" />
            <div class="ring" :style="ringStyle" role="timer" :aria-label="`${secondsLeft} seconds left`"><span class="mono">{{ secondsLeft }}</span></div>
          </div>
          <h2 class="qtext">{{ current.question }}</h2>
          <div class="options">
            <button v-for="(o, i) in current.options" :key="i" class="opt" :class="{ chosen: chosen === i }" :disabled="chosen !== null || q.busy.value || secondsLeft === 0" @click="pick(i)">
              <span class="letter mono">{{ LETTERS[i] }}</span>{{ o }}
            </button>
          </div>
          <div v-if="q.busy.value" class="dim small" style="margin-top: 10px"><span class="spinner" /> The contestants are locking in their answers…</div>
          <div v-if="secondsLeft === 0 && chosen === null" class="notice warn">⏰ Time's up! <button class="btn small" :disabled="q.busy.value" @click="nextRound">Reveal and continue</button></div>
          <div v-if="q.error.value" class="notice error" role="alert">{{ q.error.value }}</div>
        </div>

        <!-- Reveal -->
        <div v-else-if="showReveal" class="panel reveal">
          <p class="host">🎙️ <em>"{{ last.host }}"</em></p>
          <h3>{{ last.question }}</h3>
          <div class="options">
            <div v-for="(o, i) in last.options" :key="i" class="opt static" :class="{ right: i === last.correct, mine: last.picks.player === i && i !== last.correct }">
              <span class="letter mono">{{ LETTERS[i] }}</span>{{ o }}
            </div>
          </div>
          <p v-if="last.skipped" class="notice warn small">The fact checker flagged this question, so no points were given this round.</p>
          <p v-else-if="last.late" class="notice warn small">Your answer came in after the timer, so it did not count.</p>
          <details class="small"><summary>Why the contestants picked what they did</summary>
            <ul><li v-for="(r, who) in last.reasons" :key="who"><strong>{{ NAMES[who] }}:</strong> {{ r }}</li></ul>
          </details>
          <div v-if="g.status === 'finished'" class="final">
            <h2 class="neon neon-yellow">🏁 FINAL SCORES</h2>
            <ol><li v-for="([who, pts], i) in ranking" :key="who" :class="{ me: who === 'player' }">{{ i === 0 ? '👑 ' : '' }}{{ NAMES[who] }} <span class="mono">{{ pts }}</span></li></ol>
            <div class="row"><button class="btn" @click="newGame">Play again</button><NuxtLink to="/games/quiz/leaderboard" class="btn yellow">🏆 Leaderboard</NuxtLink></div>
          </div>
          <div v-else class="row"><button class="btn big" :disabled="q.busy.value" @click="nextRound"><span v-if="q.busy.value" class="spinner" /> Next question →</button></div>
          <div v-if="q.error.value" class="notice error" role="alert">{{ q.error.value }}</div>
        </div>
      </div>

      <aside class="side">
        <div v-if="g" class="panel">
          <h3>📋 Rounds</h3>
          <ol class="rounds"><li v-for="h in g.history" :key="h.number" :class="h.picks.player === h.correct ? 'ok' : 'no'">{{ h.picks.player === h.correct ? '✔' : '✘' }} {{ h.question }}</li></ol>
        </div>
        <div class="panel"><h3>🏆 Top players</h3><LeaderboardTable game="quiz" compact /></div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.play { display: grid; grid-template-columns: 1fr 330px; gap: 20px; }
.main { display: grid; gap: 14px; min-width: 0; align-content: start; }
.side { display: grid; gap: 14px; align-content: start; }
.topics { display: flex; flex-wrap: wrap; gap: 8px; }
.question { border-color: var(--cyan); }
.qtext { font-family: var(--font); font-size: 1.4rem; margin: 12px 0 16px; }
.options { display: grid; grid-template-columns: 1fr 1fr; gap: 12px; }
.opt { display: flex; gap: 12px; align-items: center; text-align: left; padding: 14px 16px; border-radius: 12px; border: 2px solid rgba(46, 242, 255, 0.4); background: rgba(46, 242, 255, 0.05); color: var(--ink); font: 600 1rem var(--font); cursor: pointer; transition: all 0.15s; }
.opt:hover:not(:disabled) { background: rgba(46, 242, 255, 0.14); box-shadow: 0 0 16px rgba(46, 242, 255, 0.3); }
.opt:disabled { cursor: default; }
.opt.chosen { border-color: var(--yellow); background: rgba(255, 225, 77, 0.15); animation: flicker 1s infinite; }
.opt.static.right { border-color: var(--green); background: rgba(77, 255, 154, 0.15); box-shadow: 0 0 16px rgba(77, 255, 154, 0.3); }
.opt.static.mine { border-color: var(--red); background: rgba(255, 77, 106, 0.12); }
.letter { width: 30px; height: 30px; border-radius: 50%; display: grid; place-items: center; border: 2px solid currentColor; flex: none; color: var(--cyan); }
.ring { width: 58px; height: 58px; border-radius: 50%; display: grid; place-items: center; }
.ring span { width: 46px; height: 46px; border-radius: 50%; background: var(--bg); display: grid; place-items: center; font-size: 1.2rem; font-weight: 800; }
.host { font-size: 1.05rem; color: var(--yellow); }
.reveal .options { margin-bottom: 12px; }
.final ol { font-size: 1.15rem; display: grid; gap: 4px; }
.final li.me { color: var(--yellow); font-weight: 700; }
.rounds { padding-left: 18px; margin: 0; font-size: 0.85rem; display: grid; gap: 6px; }
.rounds .ok { color: var(--green); } .rounds .no { color: var(--ink-dim); }
@media (max-width: 1050px) { .play { grid-template-columns: 1fr; } .options { grid-template-columns: 1fr; } }
</style>
