<script setup lang="ts">
// Shows the rules before the player types and ticks each one live.
// The gateway checks the same rules again: this is only a guide.
const props = defineProps<{ password: string; again?: string; email?: string; username?: string; showAgain?: boolean }>()
const COMMON = ['password123', '1234567890', 'qwertyuiop', 'iloveyou123', 'letmein1234', 'welcome1234', 'passwordpassword', 'changeme123']
const rules = computed(() => {
  const p = props.password || ''
  const low = p.toLowerCase()
  const list = [
    { ok: p.length >= 10, text: 'At least 10 characters' },
    { ok: p.length > 0 && p.length <= 256, text: 'At most 256 characters' },
    { ok: !!p && low !== (props.email || '').trim().toLowerCase() && low !== (props.username || '').trim().toLowerCase(), text: 'Not the same as your email or username' },
    { ok: !!p && !COMMON.includes(low), text: 'Not a common password' },
  ]
  if (props.showAgain) list.push({ ok: !!p && p === props.again, text: 'Both passwords match' })
  return list
})
const allOk = computed(() => rules.value.every((r) => r.ok))
defineExpose({ allOk })
</script>

<template>
  <ul class="rules" aria-live="polite">
    <li v-for="r in rules" :key="r.text" :class="{ ok: r.ok }">
      <span aria-hidden="true">{{ r.ok ? '✔' : '○' }}</span> {{ r.text }}
    </li>
    <li v-if="allOk" class="all">Meets the rules</li>
  </ul>
</template>

<style scoped>
.rules { list-style: none; padding: 0; margin: 8px 0 0; font-size: 0.82rem; color: var(--ink-dim); display: grid; gap: 2px; }
.rules li.ok { color: var(--green); }
.rules .all { color: var(--green); font-weight: 700; text-shadow: 0 0 8px var(--green); }
</style>
