<script setup lang="ts">
// The token arrives after '#' so it is never sent to any server in the address.
// We read it, then remove it from the address bar and history.
const token = ref('')
const password = ref('')
const again = ref('')
const done = ref('')
const error = ref('')
const busy = ref(false)
const rulesRef = ref<{ allOk: boolean } | null>(null)
onMounted(() => {
  const m = location.hash.match(/token=([A-Za-z0-9_\-]+)/)
  if (m) token.value = m[1]
  history.replaceState(null, '', location.pathname)
})
async function submit() {
  busy.value = true; error.value = ''
  try {
    done.value = (await api('auth/reset', { body: { token: token.value, password: password.value, password_again: again.value } })).message
    useState('user').value = null
  } catch (e: any) { error.value = e.message }
  finally { busy.value = false }
}
</script>

<template>
  <div class="wrap page narrow">
    <form class="panel glow-cyan" @submit.prevent="submit">
      <h2 class="neon neon-cyan">Choose a new password</h2>
      <div v-if="!token && !done" class="notice warn">This link is missing its token. Ask for a new link from the sign-in page.</div>
      <template v-if="!done">
        <label for="pw">New password</label>
        <input id="pw" v-model="password" type="password" autocomplete="new-password" required maxlength="256">
        <label for="again">Type it again</label>
        <input id="again" v-model="again" type="password" autocomplete="new-password" required maxlength="256">
        <PasswordRules ref="rulesRef" :password="password" :again="again" show-again />
        <div v-if="error" class="notice error" role="alert">{{ error }}</div>
        <button class="btn" style="margin-top: 16px" :disabled="busy || !token || !rulesRef?.allOk" type="submit">Change password</button>
      </template>
      <template v-else>
        <div class="notice ok">{{ done }} Every device has been signed out.</div>
        <NuxtLink to="/login" class="btn">Sign in</NuxtLink>
      </template>
    </form>
  </div>
</template>

<style scoped>.narrow { max-width: 480px; }</style>
