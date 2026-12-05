<script setup lang="ts">
const m = useMystery()
const { play } = useSfx()
const tut = useTutorial('mystery')
const loading = ref(true)
const loadError = ref('')
const mode = ref<'ask' | 'search' | 'files'>('ask')
const room = ref('hall')
const suspect = ref<string | null>(null)
const question = ref('')
const fileQuestion = ref('')
const accusing = ref(false)
const accuseSuspect = ref('')
const accuseWeapon = ref('')
const log = ref<HTMLElement | null>(null)

const STEPS = [
  { icon: '❄️', text: 'A blizzard has cut off Shirayuki Manor. The owner is dead in a locked study. You have 12 questions.' },
  { icon: '🗣️', text: 'Interrogate: click a suspect in the hall and ask a question. Their replies appear word by word. Each question uses one of your 12.' },
  { icon: '🔍', text: 'Search rooms for physical clues, and consult the case files (police notes, statements). These are free.' },
  { icon: '☝️', text: 'When you are ready, accuse a suspect and a weapon. You will be asked "Are you sure?". One accusation per case.' },
  { icon: '⚖️', text: 'Only the game\'s code knows the answer. Even if a suspect "confesses", the evidence decides.' },
]

onMounted(async () => {
  try { await m.load() } catch (e: any) { loadError.value = e.message }
  loading.value = false
})

const suspects = computed(() => m.caseInfo.value?.suspects || [])
const rooms = computed(() => m.caseInfo.value?.rooms || [])
const roomName = computed(() => room.value === 'hall' ? 'The great hall' : rooms.value.find((r: any) => r.id === room.value)?.name || '')
const g = computed(() => m.game.value)
const over = computed(() => g.value && g.value.status !== 'playing')
const COLORS = ['#c89bff', '#7fd6ff', '#ffd27f', '#ff9f7f', '#9fffcf']
const initials = (name: string) => name.split(' ').map((p) => p[0]).join('')

function scrollLog() { nextTick(() => { if (log.value) log.value.scrollTop = log.value.scrollHeight }) }
watch(() => g.value?.history?.length, scrollLog)
let typeTick = 0
const onToken = () => { if (++typeTick % 3 === 0) play('type'); scrollLog() }

async function begin() { play('coin'); await m.newGame(); room.value = 'hall' }
function pickSuspect(id: string) { suspect.value = id; mode.value = 'ask'; room.value = 'hall'; play('click') }
async function sendAsk() {
  if (!suspect.value || question.value.trim().length < 2) return
  const q = question.value
  question.value = ''
  play('click')
  await m.ask(suspect.value, q, onToken)
  if (m.error.value) question.value = q
}
async function doSearch(id: string) {
  room.value = id; mode.value = 'search'; play('whoosh')
  const before = g.value?.clues?.length || 0
  await m.search(id, onToken)
  if ((g.value?.clues?.length || 0) > before) play('ding')
}
async function sendFiles() {
  if (fileQuestion.value.trim().length < 2) return
  const q = fileQuestion.value
  fileQuestion.value = ''
  await m.files(q, onToken)
}
async function sendAccuse() {
  if (!accuseSuspect.value || !accuseWeapon.value) return
  play('drumroll')
  await m.accuse(accuseSuspect.value, accuseWeapon.value)
  accusing.value = false
}
async function answerConfirm(yes: boolean) {
  play(yes ? 'drumroll' : 'click')
  await m.confirm(yes, onToken)
  if (g.value?.status === 'won') play('success')
  else if (g.value?.status === 'lost') play('fail')
}
function newCase() { m.forget(); suspect.value = null }
const nameOf = (id: string) => suspects.value.find((s: any) => s.id === id)?.name || id
const weaponOf = (id: string) => m.caseInfo.value?.weapons.find((w: any) => w.id === id)?.name || id
</script>

<template>
  <div class="wrap page">
    <GameHeader game="mystery" @help="tut.show()">
      <span v-if="g" class="tag mono" :class="{ 'neon-yellow': g.questions_left <= 3 }">❓ {{ g.questions_left }} / {{ m.caseInfo.value?.max_questions }} questions left</span>
    </GameHeader>
    <TutorialModal :open="tut.open.value" title="Midnight Mansion" color="var(--mystery)" :steps="STEPS" @close="tut.close()" />

    <div v-if="loading" class="dim"><span class="spinner" /> Opening the case file…</div>
    <div v-else-if="loadError" class="notice error">{{ loadError }} <button class="btn small" @click="$router.go(0)">Retry</button></div>

    <!-- Case intro -->
    <div v-else-if="!g" class="grid-2">
      <ManorStage room="hall" room-name="Shirayuki Manor">
        <div class="lineup">
          <div v-for="(s, i) in suspects" :key="s.id" class="sil" :style="{ '--c': COLORS[i % 5] }"><div class="head" /><div class="body" /></div>
        </div>
      </ManorStage>
      <div class="panel" style="border-color: var(--mystery)">
        <h2 class="neon" style="color: var(--mystery)">{{ m.caseInfo.value.title }}</h2>
        <p>{{ m.caseInfo.value.intro }}</p>
        <p class="dim small"><strong>Victim:</strong> {{ m.caseInfo.value.victim.name }}, {{ m.caseInfo.value.victim.role }}. Found: {{ m.caseInfo.value.victim.found }}.</p>
        <div v-if="m.error.value" class="notice error">{{ m.error.value }}</div>
        <button class="btn violet big" :disabled="m.busy.value" @click="begin">🕯️ Open the case</button>
      </div>
    </div>

    <!-- Playing -->
    <div v-else class="play">
      <div class="main">
        <ManorStage :room="room" :room-name="roomName">
          <div v-if="room === 'hall'" class="lineup">
            <button v-for="(s, i) in suspects" :key="s.id" class="sil" :class="{ on: suspect === s.id, talking: m.streamingWho.value === s.id }" :style="{ '--c': COLORS[i % 5] }"
              :disabled="over" :aria-pressed="suspect === s.id" @click="pickSuspect(s.id)" @mouseenter="play('hover')">
              <div class="head"><span>{{ initials(s.name) }}</span></div><div class="body" />
              <div class="nameplate"><strong>{{ s.name }}</strong><span>{{ s.role }}</span></div>
            </button>
          </div>
          <div v-else class="room-hint">
            <button class="btn small ghost" @click="room = 'hall'">← Back to the hall</button>
          </div>
        </ManorStage>

        <div class="rooms row wrap-row">
          <span class="dim small">Search:</span>
          <button v-for="r in rooms" :key="r.id" class="btn small violet" :class="{ searched: g.searched.includes(r.id) }" :disabled="m.busy.value || over" @click="doSearch(r.id)">
            {{ g.searched.includes(r.id) ? '✔ ' : '' }}{{ r.name }}
          </button>
        </div>

        <div ref="log" class="panel log" aria-live="polite">
          <p v-if="!g.history.length" class="dim">The house is silent. Pick a suspect in the hall, search a room, or read the case files.</p>
          <div v-for="(line, i) in g.history" :key="i" class="line" :class="line.who === 'Detective' ? 'me' : line.who === 'Narrator' ? 'narr' : line.who === 'Case files' ? 'files' : ''">
            <span class="who">{{ line.who }}</span><span class="text">{{ line.text }}</span>
          </div>
          <div v-if="m.streamingWho.value" class="line live">
            <span class="who">{{ m.streamingWho.value === 'room' ? 'You search' : m.streamingWho.value === 'files' ? 'Case files' : m.streamingWho.value === 'narrator' ? 'Narrator' : nameOf(m.streamingWho.value) }}</span>
            <span class="text">{{ m.streaming.value }}<span class="caret">▌</span></span>
          </div>
        </div>

        <div v-if="m.error.value" class="notice error" role="alert">{{ m.error.value }}</div>

        <div v-if="!over" class="panel actions">
          <div class="tabs">
            <button :class="{ on: mode === 'ask' }" @click="mode = 'ask'; room = 'hall'">🗣️ Interrogate</button>
            <button :class="{ on: mode === 'files' }" @click="mode = 'files'">📁 Case files</button>
          </div>
          <form v-if="mode === 'ask' || mode === 'search'" class="row" @submit.prevent="sendAsk">
            <select v-model="suspect" aria-label="Suspect" style="max-width: 220px">
              <option :value="null" disabled>Pick a suspect</option>
              <option v-for="s in suspects" :key="s.id" :value="s.id">{{ s.name }}</option>
            </select>
            <input v-model="question" :maxlength="m.caseInfo.value.max_question_length" placeholder="Where were you at 23:45?" aria-label="Your question" :disabled="m.busy.value || g.questions_left <= 0">
            <button class="btn violet" :disabled="m.busy.value || !suspect || question.trim().length < 2 || g.questions_left <= 0">Ask</button>
          </form>
          <form v-else class="row" @submit.prevent="sendFiles">
            <input v-model="fileQuestion" maxlength="200" placeholder="Search the police notes and statements, e.g. time of death" aria-label="Search the case files" :disabled="m.busy.value">
            <button class="btn violet" :disabled="m.busy.value || fileQuestion.trim().length < 2">Search files</button>
          </form>
          <p class="dim small" style="margin: 6px 0 0">{{ question.length }}/{{ m.caseInfo.value.max_question_length }} · questions to suspects use your budget; searching and files are free.</p>
        </div>

        <div v-if="over" class="panel result" :class="g.status">
          <h2 class="neon">{{ g.status === 'won' ? '🎉 CASE SOLVED' : '🌨️ CASE LOST' }}</h2>
          <p>{{ g.status === 'won' ? `You cracked it using ${g.questions_used} questions.` : 'The trail has gone cold. Try a fresh case.' }}</p>
          <div class="row">
            <button class="btn violet" @click="newCase">New case</button>
            <NuxtLink to="/games/mystery/leaderboard" class="btn yellow">🏆 Leaderboard</NuxtLink>
            <NuxtLink to="/" class="btn ghost">Back to games</NuxtLink>
          </div>
        </div>
      </div>

      <aside class="side">
        <div class="panel">
          <h3>🗒️ Notebook <span class="dim small">({{ g.clues.length }} clues)</span></h3>
          <p v-if="!g.clues.length" class="dim small">Search rooms to find clues.</p>
          <ul class="clues"><li v-for="(c, i) in g.clues" :key="i">{{ c }}</li></ul>
        </div>
        <div class="panel meter-box">
          <h3>Questions</h3>
          <div class="meter"><div :style="{ width: (100 * g.questions_left / (m.caseInfo.value.max_questions || 12)) + '%' }" /></div>
        </div>
        <button v-if="!over" class="btn pink big" style="width: 100%" :disabled="m.busy.value" @click="accusing = true; play('click')">☝️ Make an accusation</button>
        <div class="panel"><h3>🏆 Top detectives</h3><LeaderboardTable game="mystery" compact /></div>
      </aside>
    </div>

    <!-- Accuse dialog -->
    <Teleport to="body">
      <div v-if="accusing" class="overlay" role="dialog" aria-modal="true" aria-label="Make an accusation" @click.self="accusing = false">
        <form class="panel modal" @submit.prevent="sendAccuse">
          <h2 class="neon neon-pink">Who did it, and with what?</h2>
          <label>Suspect</label>
          <select v-model="accuseSuspect" required><option value="" disabled>Pick a suspect</option><option v-for="s in suspects" :key="s.id" :value="s.id">{{ s.name }}</option></select>
          <label>Weapon</label>
          <select v-model="accuseWeapon" required><option value="" disabled>Pick a weapon</option><option v-for="w in m.caseInfo.value?.weapons" :key="w.id" :value="w.id">{{ w.name }}</option></select>
          <div class="row" style="margin-top: 16px"><button class="btn pink" :disabled="m.busy.value">Accuse</button><button type="button" class="btn ghost" @click="accusing = false">Not yet</button></div>
        </form>
      </div>
      <div v-if="g?.pending_confirm && !over" class="overlay" role="alertdialog" aria-modal="true" aria-label="Are you sure?">
        <div class="panel modal confirm">
          <h2 class="neon neon-yellow">Are you sure?</h2>
          <p>{{ g.pending_confirm.question }}</p>
          <p class="dim small">{{ nameOf(g.pending_confirm.suspect) }} · {{ weaponOf(g.pending_confirm.weapon) }}</p>
          <div class="row">
            <button class="btn pink" :disabled="m.busy.value" @click="answerConfirm(true)"><span v-if="m.busy.value" class="spinner" /> Yes, accuse</button>
            <button class="btn" :disabled="m.busy.value" @click="answerConfirm(false)">No, keep investigating</button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>

<style scoped>
.play { display: grid; grid-template-columns: 1fr 330px; gap: 20px; }
.main { display: grid; gap: 14px; min-width: 0; }
.side { display: grid; gap: 14px; align-content: start; }
.lineup { position: absolute; left: 0; right: 0; bottom: 12px; display: flex; justify-content: center; gap: max(18px, 2.5%); }
.sil { position: relative; background: none; border: 0; cursor: pointer; width: 110px; height: 230px; display: flex; flex-direction: column; align-items: center; justify-content: flex-end; color: inherit; transition: transform 0.2s, filter 0.2s; filter: brightness(0.65); }
.sil:hover:not(:disabled), .sil.on { transform: translateY(-8px); filter: brightness(1) drop-shadow(0 0 14px var(--c)); }
.sil.talking .head { animation: talk 0.3s infinite alternate; }
@keyframes talk { to { transform: translateY(-3px); } }
.sil .head { width: 54px; height: 60px; border-radius: 50% 50% 46% 46%; background: linear-gradient(#1a1030, #0a0618); border: 2px solid var(--c); display: grid; place-items: center; font: 700 0.9rem var(--display); color: var(--c); z-index: 1; }
.sil .body { width: 96px; height: 120px; border-radius: 48px 48px 6px 6px; background: linear-gradient(#1a1030, #07040f); border: 2px solid var(--c); border-bottom: 0; margin-top: -6px; }
.nameplate { position: absolute; bottom: -2px; left: 50%; transform: translateX(-50%); width: 128px; background: rgba(5, 2, 20, 0.88); border: 1px solid var(--c); border-radius: 6px; padding: 3px 6px; font-size: 0.68rem; display: flex; flex-direction: column; line-height: 1.25; }
.nameplate span { color: var(--ink-dim); }
.room-hint { position: absolute; bottom: 12px; left: 12px; }
.rooms .searched { opacity: 0.7; }
.log { max-height: 320px; overflow-y: auto; display: grid; gap: 10px; }
.line { display: grid; grid-template-columns: 130px 1fr; gap: 12px; }
.line .who { font-weight: 700; color: var(--mystery); font-size: 0.88rem; }
.line.me .who { color: var(--cyan); }
.line.narr .who { color: var(--yellow); }
.line.files .who { color: var(--green); }
.line.narr .text { font-style: italic; }
.caret { animation: flicker 1s infinite; color: var(--mystery); }
.actions .tabs { display: flex; gap: 6px; margin-bottom: 10px; }
.actions .tabs button { background: transparent; border: 1px solid var(--panel-edge); color: var(--ink-dim); border-radius: 8px; padding: 6px 12px; cursor: pointer; font: 600 0.9rem var(--font); }
.actions .tabs button.on { color: var(--mystery); border-color: var(--mystery); }
.clues { padding-left: 18px; margin: 0; display: grid; gap: 8px; font-size: 0.88rem; }
.meter { height: 10px; border-radius: 6px; background: rgba(255,255,255,0.08); overflow: hidden; }
.meter div { height: 100%; background: linear-gradient(90deg, var(--pink), var(--mystery)); box-shadow: 0 0 10px var(--mystery); transition: width 0.4s; }
.result.won { border-color: var(--green); } .result.won h2 { color: var(--green); }
.result.lost { border-color: var(--red); } .result.lost h2 { color: var(--red); }
.overlay { position: fixed; inset: 0; background: rgba(3, 1, 12, 0.78); display: grid; place-items: center; z-index: 200; }
.modal { width: 460px; max-width: 92vw; }
.confirm { border-color: var(--yellow); box-shadow: 0 0 40px rgba(255, 225, 77, 0.25); }
@media (max-width: 1050px) { .play { grid-template-columns: 1fr; } }
</style>
