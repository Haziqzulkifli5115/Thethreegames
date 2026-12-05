<script setup lang="ts">
definePageMeta({ layout: 'default' })
const { login, register } = useAuth()
const { play } = useSfx()
const mode = ref<'signin' | 'signup'>('signin')
const email = ref('')
const username = ref('')
const password = ref('')
const again = ref('')
const busy = ref(false)
const message = ref('')
const rulesRef = ref<{ allOk: boolean } | null>(null)
const resetOn = ref(true)
onMounted(async () => {
  try { resetOn.value = (await api('health')).password_reset !== false } catch { /* keep default */ }
})

async function submit() {
  message.value = ''
  busy.value = true
  play('click')
  try {
    if (mode.value === 'signin') await login(email.value, password.value)
    else await register(email.value, username.value, password.value, again.value)
    play('coin')
    await navigateTo('/')
  } catch (e: any) {
    message.value = e.message
    play('fail')
  } finally {
    busy.value = false
    password.value = mode.value === 'signin' ? '' : password.value
  }
}
</script>

<template>
  <div class="wrap page login">
    <div class="hero">
      <h1 class="neon neon-pink flicker">INSERT COIN</h1>
      <p class="dim">Three AI games. One sign-in. Solve a murder at Shirayuki Manor, cook your leftovers on live TV, and outsmart a panel of AI contestants.</p>
      <div class="marquee mono">
        <span class="neon" style="color: var(--mystery)">MIDNIGHT MANSION</span>
        <span class="neon" style="color: var(--kitchen)">FRIDGE WARS</span>
        <span class="neon" style="color: var(--quiz)">QUIZ SHOWDOWN</span>
      </div>
    </div>
    <form class="panel glow-pink card" @submit.prevent="submit">
      <div class="tabs" role="tablist">
        <button type="button" role="tab" :aria-selected="mode === 'signin'" :class="{ on: mode === 'signin' }" @click="mode = 'signin'; message = ''">Sign in</button>
        <button type="button" role="tab" :aria-selected="mode === 'signup'" :class="{ on: mode === 'signup' }" @click="mode = 'signup'; message = ''">Create account</button>
      </div>

      <label for="email">Email</label>
      <input id="email" v-model="email" type="email" autocomplete="email" required maxlength="320">

      <template v-if="mode === 'signup'">
        <label for="username">Username</label>
        <input id="username" v-model="username" autocomplete="username" required minlength="3" maxlength="20" pattern="[A-Za-z0-9_]{3,20}" title="3 to 20 letters, numbers or underscores">
        <p class="dim small hint">3 to 20 letters, numbers or underscores. Shown on leaderboards.</p>
      </template>

      <label for="password">Password</label>
      <input id="password" v-model="password" type="password" :autocomplete="mode === 'signin' ? 'current-password' : 'new-password'" required maxlength="256">

      <template v-if="mode === 'signup'">
        <label for="again">Type the password again</label>
        <input id="again" v-model="again" type="password" autocomplete="new-password" required maxlength="256">
        <PasswordRules ref="rulesRef" :password="password" :again="again" :email="email" :username="username" show-again />
      </template>

      <div v-if="message" class="notice error" role="alert">{{ message }}</div>

      <button class="btn pink big full" :disabled="busy || (mode === 'signup' && !rulesRef?.allOk)" type="submit">
        <span v-if="busy" class="spinner" /> {{ mode === 'signin' ? 'Sign in' : 'Create account' }}
      </button>
      <p v-if="mode === 'signin'" class="small center">
        <NuxtLink v-if="resetOn" to="/forgot">Forgot your password?</NuxtLink>
        <span v-else class="dim">Password reset is off.</span>
      </p>
    </form>
  </div>
</template>

<style scoped>
.login { display: grid; grid-template-columns: 1.1fr 0.9fr; gap: 48px; align-items: center; min-height: calc(100vh - 140px); }
.hero h1 { font-size: 3.2rem; }
.hero p { font-size: 1.1rem; max-width: 520px; }
.marquee { display: flex; flex-direction: column; gap: 10px; margin-top: 24px; font-size: 1.15rem; }
.card { max-width: 440px; width: 100%; justify-self: end; }
.tabs { display: grid; grid-template-columns: 1fr 1fr; gap: 6px; margin-bottom: 8px; }
.tabs button { background: transparent; border: 1px solid var(--panel-edge); border-radius: 8px; color: var(--ink-dim); padding: 8px; font: 600 0.95rem var(--font); cursor: pointer; }
.tabs button.on { color: var(--pink); border-color: var(--pink); text-shadow: 0 0 8px var(--pink); }
.hint { margin: 4px 0 0; }
.full { width: 100%; margin-top: 18px; }
.center { text-align: center; margin-top: 12px; }
@media (max-width: 900px) { .login { grid-template-columns: 1fr; } .card { justify-self: stretch; max-width: none; } }
</style>
