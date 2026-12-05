<script setup lang="ts">
const email = ref('')
const sent = ref('')
const error = ref('')
const busy = ref(false)
async function submit() {
  busy.value = true; error.value = ''
  try { sent.value = (await api('auth/forgot', { body: { email: email.value } })).message }
  catch (e: any) { error.value = e.message }
  finally { busy.value = false }
}
</script>

<template>
  <div class="wrap page narrow">
    <form class="panel glow-cyan" @submit.prevent="submit">
      <h2 class="neon neon-cyan">Forgot password</h2>
      <p class="dim">Type your email. If it has an account, we'll send a link that works once, for 30 minutes.</p>
      <label for="email">Email</label>
      <input id="email" v-model="email" type="email" autocomplete="email" required maxlength="320">
      <div v-if="sent" class="notice ok" role="status">{{ sent }}</div>
      <div v-if="error" class="notice error" role="alert">{{ error }}</div>
      <div class="row" style="margin-top: 16px">
        <button class="btn" :disabled="busy" type="submit">Send link</button>
        <NuxtLink to="/login">Back to sign in</NuxtLink>
      </div>
    </form>
  </div>
</template>

<style scoped>.narrow { max-width: 480px; }</style>
