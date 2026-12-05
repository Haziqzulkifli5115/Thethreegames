<script setup lang="ts">
const { user, loadMe, logout } = useAuth()
const { play } = useSfx()
const stats = ref<any>(null)
const error = ref('')
const msg = ref<Record<string, { ok: boolean; text: string }>>({})

const nameForm = reactive({ username: '', current: '' })
const pwForm = reactive({ current: '', password: '', again: '' })
const delForm = reactive({ password: '', sure: false })
const pwRules = ref<{ allOk: boolean } | null>(null)

onMounted(async () => {
  try { stats.value = await api('me/stats') } catch (e: any) { error.value = e.message }
})

async function act(key: string, fn: () => Promise<any>) {
  msg.value[key] = { ok: true, text: '…' }
  try {
    const res = await fn()
    msg.value[key] = { ok: true, text: res?.message || 'Saved.' }
    play('coin')
  } catch (e: any) { msg.value[key] = { ok: false, text: e.message }; play('fail') }
}
const changeName = () => act('name', async () => {
  const res = await api('me/username', { body: { ...nameForm } })
  nameForm.current = ''
  await loadMe(true)
  return { message: `You are now ${res.username}.` }
})
const changePw = () => act('pw', async () => {
  const res = await api('me/password', { body: { current: pwForm.current, password: pwForm.password, password_again: pwForm.again } })
  pwForm.current = pwForm.password = pwForm.again = ''
  return res
})
const deleteAccount = () => act('del', async () => {
  await api('me/delete', { body: { password: delForm.password } })
  user.value = null
  await navigateTo('/login')
})
const earned = computed(() => stats.value?.badges.filter((b: any) => b.earned).length || 0)
const BADGE_ICON: Record<string, string> = {
  case_closed: '🔎', sharp_eye: '👁️', first_plate: '🍽️', chefs_kiss: '💋', first_try: '🎯', showtime: '🎤', quiz_ace: '🧠', triple_threat: '🕹️', regular: '⭐',
}
</script>

<template>
  <div class="wrap page">
    <div class="row" style="margin-bottom: 18px">
      <h1 class="neon neon-pink">Player profile</h1>
      <span class="spacer" />
      <span v-if="user" class="tag mono neon-yellow">{{ user.game_id }}</span>
    </div>
    <div v-if="error" class="notice error">{{ error }}</div>

    <section v-if="stats" class="grid-3">
      <div v-for="(s, id) in stats.games" :key="id" class="panel stat" :style="{ borderColor: gameById(String(id))?.color }">
        <h3 class="neon" :style="{ color: gameById(String(id))?.color }">{{ gameById(String(id))?.icon }} {{ s.name }}</h3>
        <div class="nums">
          <div><span class="mono big">{{ s.finished }}</span><span class="dim small">finished</span></div>
          <div><span class="mono big">{{ s.won }}</span><span class="dim small">{{ id === 'mystery' ? 'solved' : id === 'kitchen' ? 'served' : 'completed' }}</span></div>
          <div><span class="mono big">{{ s.best_points }}</span><span class="dim small">best score</span></div>
        </div>
        <NuxtLink :to="`/games/${id}/leaderboard`" class="small">See leaderboard →</NuxtLink>
      </div>
    </section>

    <section v-if="stats" class="panel" style="margin-top: 20px">
      <h2>🏅 Achievements <span class="dim small">{{ earned }} / {{ stats.badges.length }}</span></h2>
      <div class="badges">
        <div v-for="b in stats.badges" :key="b.id" class="badge" :class="{ earned: b.earned }" :title="b.description">
          <div class="medal">{{ b.earned ? BADGE_ICON[b.id] || '🏅' : '🔒' }}</div>
          <strong>{{ b.name }}</strong>
          <span class="dim small">{{ b.description }}</span>
        </div>
      </div>
      <p class="dim small">Badges come from finished games recorded by the server.</p>
    </section>

    <section class="grid-2" style="margin-top: 20px">
      <form class="panel" @submit.prevent="changeName">
        <h3>Change username</h3>
        <label>New username</label>
        <input v-model="nameForm.username" required minlength="3" maxlength="20" pattern="[A-Za-z0-9_]{3,20}" autocomplete="username">
        <label>Current password</label>
        <input v-model="nameForm.current" type="password" required autocomplete="current-password">
        <button class="btn" style="margin-top: 12px">Save username</button>
        <div v-if="msg.name" class="notice" :class="msg.name.ok ? 'ok' : 'error'">{{ msg.name.text }}</div>
      </form>
      <form class="panel" @submit.prevent="changePw">
        <h3>Change password</h3>
        <label>Current password</label>
        <input v-model="pwForm.current" type="password" required autocomplete="current-password">
        <label>New password</label>
        <input v-model="pwForm.password" type="password" required autocomplete="new-password" maxlength="256">
        <label>Type it again</label>
        <input v-model="pwForm.again" type="password" required autocomplete="new-password" maxlength="256">
        <PasswordRules ref="pwRules" :password="pwForm.password" :again="pwForm.again" :username="user?.username" show-again />
        <button class="btn" style="margin-top: 12px" :disabled="!pwRules?.allOk">Change password</button>
        <div v-if="msg.pw" class="notice" :class="msg.pw.ok ? 'ok' : 'error'">{{ msg.pw.text }}</div>
      </form>
      <div class="panel">
        <h3>Sessions</h3>
        <p class="dim small">Signed in on a shared computer? End every session on every device.</p>
        <button class="btn yellow" @click="logout(true)">Sign out everywhere</button>
      </div>
      <form class="panel danger" @submit.prevent="deleteAccount">
        <h3 style="color: var(--red)">Delete account</h3>
        <p class="dim small">This removes your account, your results and you from every leaderboard. It cannot be undone.</p>
        <label>Password</label>
        <input v-model="delForm.password" type="password" required autocomplete="current-password">
        <label class="row" style="gap: 8px"><input v-model="delForm.sure" type="checkbox" style="width: auto"> I understand this cannot be undone</label>
        <button class="btn red" :disabled="!delForm.sure">Delete my account</button>
        <div v-if="msg.del" class="notice" :class="msg.del.ok ? 'ok' : 'error'">{{ msg.del.text }}</div>
      </form>
    </section>
  </div>
</template>

<style scoped>
.nums { display: grid; grid-template-columns: repeat(3, 1fr); gap: 8px; margin: 10px 0; }
.nums div { display: flex; flex-direction: column; }
.big { font-size: 1.8rem; font-weight: 800; }
.badges { display: grid; grid-template-columns: repeat(auto-fill, minmax(190px, 1fr)); gap: 12px; margin: 12px 0; }
.badge { display: flex; flex-direction: column; gap: 4px; padding: 12px; border-radius: 12px; border: 1px dashed rgba(160, 130, 255, 0.3); opacity: 0.55; }
.badge.earned { opacity: 1; border: 1px solid var(--yellow); box-shadow: 0 0 16px rgba(255, 225, 77, 0.2); }
.medal { font-size: 2rem; }
.badge.earned .medal { animation: pulse-glow 2.5s infinite; color: var(--yellow); }
.danger { border-color: rgba(255, 77, 106, 0.5); }
</style>
