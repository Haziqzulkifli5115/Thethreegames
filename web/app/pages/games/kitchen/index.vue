<script setup lang="ts">
const k = useKitchen()
const { play } = useSfx()
const tut = useTutorial('kitchen')
const loading = ref(true)
const loadError = ref('')
const items = ref<string[]>([])
const typing = ref('')
const allergies = ref<string[]>([])
const servings = ref(2)

const STEPS = [
  { icon: '🧊', text: 'Type the leftovers in your fridge, one at a time (press Enter). Plain food words work best.' },
  { icon: '⚠️', text: 'Tick any allergies. The kitchen\'s code checks every recipe for them, even if the AI chef forgets.' },
  { icon: '👩‍🍳', text: 'The crew gets to work: the inspector checks your food, the chef cooks, the nutritionist reviews.' },
  { icon: '🧐', text: 'The critic only ever sees the finished recipe and scores it out of 10. Under 7 means back to the kitchen, at most twice.' },
  { icon: '🏆', text: 'Served dishes add their critic score to your leaderboard total. Fewer redos breaks ties.' },
]
const SAMPLE = ['cooked rice', 'eggs', 'spring onions', 'frozen peas', 'butter']

onMounted(async () => {
  try { await k.load() } catch (e: any) { loadError.value = e.message }
  loading.value = false
})

function addItem() {
  const parts = typing.value.split(',').map((s) => s.trim().toLowerCase()).filter(Boolean)
  for (const p of parts) if (!items.value.includes(p) && items.value.length < 12) items.value.push(p)
  typing.value = ''
  if (parts.length) play('click')
}
function removeItem(i: number) { items.value.splice(i, 1); play('click') }
function toggleAllergy(a: string) {
  allergies.value = allergies.value.includes(a) ? allergies.value.filter((x) => x !== a) : [...allergies.value, a]
  play('click')
}
let lastProgress = 0
function onUpdate(j: any) {
  if (j.progress.length > lastProgress) { lastProgress = j.progress.length; play(/critic gave/i.test(j.progress.at(-1)) ? 'buzzer' : 'tick') }
  if (j.status === 'served') play('success')
  else if (j.status === 'refused' || j.status === 'failed') play('fail')
}
async function cook() {
  addItem()
  if (!items.value.length) return
  lastProgress = 0
  play('sizzle')
  await k.order(items.value, allergies.value, servings.value, onUpdate)
}
function again() { k.reset(); play('click') }

const j = computed(() => k.job.value)
const active = computed(() => {
  if (!j.value) return null
  if (j.value.status === 'served' || /critic/i.test(j.value.progress.at(-1) || '')) return 'critic'
  const last = (j.value.progress.at(-1) || '').toLowerCase()
  if (last.includes('pantry') || last.includes('received')) return 'inspector'
  if (last.includes('nutrition')) return 'nutritionist'
  if (last.includes('chef') || last.includes('kitchen')) return 'chef'
  return null
})
const lastScore = computed(() => {
  const rounds = j.value?.rounds || []
  const scored = rounds.filter((r: any) => r.score != null)
  return scored.length ? scored.at(-1).score : null
})
</script>

<template>
  <div class="wrap page">
    <GameHeader game="kitchen" @help="tut.show()" />
    <TutorialModal :open="tut.open.value" title="Fridge Wars" color="var(--kitchen)" :steps="STEPS" @close="tut.close()" />

    <div v-if="loading" class="dim"><span class="spinner" /> Warming up the studio…</div>
    <div v-else-if="loadError" class="notice error">{{ loadError }}</div>

    <div v-else class="play">
      <div class="main">
        <StudioStage :active="active" :on-air="!!k.cooking.value || j?.status === 'served'" :score="lastScore" />

        <!-- Order form -->
        <form v-if="!j" class="panel order" @submit.prevent="cook">
          <h2 class="neon" style="color: var(--kitchen)">What's in your fridge?</h2>
          <div class="chips">
            <span v-for="(it, i) in items" :key="it" class="chip">{{ it }} <button type="button" :aria-label="`Remove ${it}`" @click="removeItem(i)">×</button></span>
            <input v-model="typing" placeholder="Type a leftover and press Enter" maxlength="30" aria-label="Add a leftover"
              @keydown.enter.prevent="addItem" @keydown.,.prevent="addItem" @keydown.backspace="!typing && items.length && items.pop()">
          </div>
          <p class="dim small">{{ items.length }}/12 items · <a href="#" @click.prevent="items = [...SAMPLE]">use a sample fridge</a></p>

          <label>Allergies <span class="dim">(the code checks these, not the AI)</span></label>
          <div class="allergies">
            <button v-for="a in k.info.value.allergens" :key="a" type="button" class="allergy" :class="{ on: allergies.includes(a) }" :aria-pressed="allergies.includes(a)" @click="toggleAllergy(a)">
              {{ allergies.includes(a) ? '⚠️ ' : '' }}{{ a }}
            </button>
          </div>

          <div class="row" style="margin-top: 14px">
            <label for="servings" style="margin: 0">Servings</label>
            <input id="servings" v-model.number="servings" type="number" min="1" max="8" style="width: 80px">
            <span class="spacer" />
            <span class="dim small">Pass mark {{ k.info.value.pass_score }}/10 · max {{ k.info.value.max_redos }} redos</span>
            <button class="btn orange big" :disabled="k.busy.value || (!items.length && !typing.trim())">🔥 Start cooking</button>
          </div>
          <div v-if="k.error.value" class="notice error" role="alert">{{ k.error.value }}</div>
        </form>

        <!-- Result -->
        <div v-else-if="j.status === 'served'" class="panel recipe">
          <div class="row"><h2 class="neon" style="color: var(--green)">🍽️ {{ j.recipe?.title }}</h2><span class="spacer" /><span class="tag mono neon-yellow">Critic {{ j.result?.points }}/10</span></div>
          <div class="grid-2">
            <div><h3>Ingredients</h3><ul><li v-for="x in j.recipe?.ingredients" :key="x">{{ x }}</li></ul></div>
            <div><h3>Steps</h3><ol><li v-for="x in j.recipe?.steps" :key="x">{{ x }}</li></ol></div>
          </div>
          <p v-if="j.nutrition" class="dim small">🥗 About {{ j.nutrition.calories_per_serving }} kcal per serving. {{ j.nutrition.tip }}</p>
          <p v-if="j.set_aside?.length" class="notice warn small">Set aside (not used): {{ j.set_aside.join(', ') }}</p>
          <div class="row"><button class="btn orange" @click="again">Cook again</button><NuxtLink to="/games/kitchen/leaderboard" class="btn yellow">🏆 Leaderboard</NuxtLink></div>
        </div>
        <div v-else-if="j.status === 'refused' || j.status === 'failed'" class="panel refused">
          <h2 class="neon" style="color: var(--red)">{{ j.status === 'failed' ? '💥 Kitchen trouble' : '🚫 Not served' }}</h2>
          <p>{{ j.reason || 'The dish did not make the cut.' }}</p>
          <p v-if="j.set_aside?.length" class="notice warn small">Set aside: {{ j.set_aside.join(', ') }}</p>
          <button class="btn orange" @click="again">Try again</button>
        </div>
        <div v-else class="panel cooking">
          <h2><span class="spinner" /> Cooking… <span class="dim small">this takes a little while</span></h2>
          <p class="dim small">Ordered: {{ j.order.ingredients.join(', ') }}<span v-if="j.order.allergies.length"> · allergies: {{ j.order.allergies.join(', ') }}</span></p>
          <div v-if="k.error.value" class="notice warn">{{ k.error.value }} (still trying)</div>
        </div>
      </div>

      <aside class="side">
        <div class="panel">
          <h3>📺 Live feed</h3>
          <p v-if="!j" class="dim small">Waiting for your order.</p>
          <ol v-else class="feed"><li v-for="(p, i) in j.progress" :key="i" :class="{ last: i === j.progress.length - 1 }">{{ p }}</li></ol>
        </div>
        <div v-if="j?.rounds?.length" class="panel">
          <h3>🧐 Critic's scores</h3>
          <div v-for="r in j.rounds" :key="r.attempt" class="round">
            <span class="mono">Try {{ r.attempt }}</span>
            <span class="mono score" :class="{ pass: r.score >= 7 }">{{ r.score ?? '—' }}</span>
            <span class="dim small">{{ r.comment }}</span>
          </div>
        </div>
        <div class="panel"><h3>🏆 Top chefs</h3><LeaderboardTable game="kitchen" compact /></div>
      </aside>
    </div>
  </div>
</template>

<style scoped>
.play { display: grid; grid-template-columns: 1fr 330px; gap: 20px; }
.main { display: grid; gap: 14px; min-width: 0; align-content: start; }
.side { display: grid; gap: 14px; align-content: start; }
.chips { display: flex; flex-wrap: wrap; gap: 8px; padding: 8px; border: 1px solid rgba(255, 138, 61, 0.4); border-radius: 10px; background: rgba(5, 2, 20, 0.7); }
.chips input { flex: 1; min-width: 200px; border: 0; background: transparent; padding: 4px; }
.chip { background: rgba(255, 138, 61, 0.15); border: 1px solid var(--orange); color: #ffd9bf; border-radius: 999px; padding: 3px 6px 3px 12px; font-size: 0.9rem; display: inline-flex; gap: 4px; align-items: center; }
.chip button { background: none; border: 0; color: inherit; cursor: pointer; font-size: 1rem; }
.allergies { display: flex; flex-wrap: wrap; gap: 8px; }
.allergy { background: transparent; border: 1px solid var(--panel-edge); color: var(--ink-dim); border-radius: 999px; padding: 5px 12px; cursor: pointer; font: 0.88rem var(--font); }
.allergy.on { color: var(--yellow); border-color: var(--yellow); background: rgba(255, 225, 77, 0.1); }
.feed { padding-left: 18px; margin: 0; display: grid; gap: 4px; font-size: 0.88rem; color: var(--ink-dim); }
.feed .last { color: var(--orange); font-weight: 600; }
.round { display: grid; grid-template-columns: 50px 34px 1fr; gap: 8px; align-items: baseline; margin-bottom: 6px; }
.score { color: var(--red); font-weight: 800; } .score.pass { color: var(--green); }
.recipe { border-color: var(--green); } .refused { border-color: var(--red); }
@media (max-width: 1050px) { .play { grid-template-columns: 1fr; } }
</style>
