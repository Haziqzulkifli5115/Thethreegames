<script setup lang="ts">
const props = defineProps<{ game: string; compact?: boolean }>()
const data = ref<any>(null)
const error = ref('')
const LABELS: Record<string, [string, string]> = {
  mystery: ['Solved', 'Questions'],
  kitchen: ['Critic total', 'Redos'],
  quiz: ['Points', 'Games'],
}
async function load() {
  error.value = ''
  try { data.value = await api(`leaderboard/${props.game}`) } catch (e: any) { error.value = e.message }
}
onMounted(load)
defineExpose({ load })
const labels = computed(() => LABELS[props.game] || ['Points', 'Effort'])
const second = (row: any) => (props.game === 'quiz' ? row.games : row.effort)
const meOutside = computed(() => data.value?.me && !data.value.top.some((r: any) => r.game_id === data.value.me.game_id))
</script>

<template>
  <div>
    <div v-if="error" class="notice error">{{ error }}</div>
    <template v-else-if="data">
      <p v-if="!compact" class="dim small">Ranking: {{ data.rule }}</p>
      <table class="board">
        <thead><tr><th>#</th><th>Player</th><th v-if="!compact">Game ID</th><th>{{ labels[0] }}</th><th>{{ labels[1] }}</th></tr></thead>
        <tbody>
          <tr v-if="!data.top.length"><td colspan="5" class="dim">No finished games yet. Be the first!</td></tr>
          <tr v-for="r in data.top" :key="r.game_id" :class="{ me: data.me && r.game_id === data.me.game_id }">
            <td class="mono">{{ r.rank === 1 ? '👑' : r.rank }}</td><td>{{ r.username }}</td><td v-if="!compact" class="mono small">{{ r.game_id }}</td>
            <td class="mono">{{ r.points }}</td><td class="mono">{{ second(r) }}</td>
          </tr>
          <tr v-if="meOutside" class="me">
            <td class="mono">{{ data.me.rank }}</td><td>{{ data.me.username }} (you)</td><td v-if="!compact" class="mono small">{{ data.me.game_id }}</td>
            <td class="mono">{{ data.me.points }}</td><td class="mono">{{ second(data.me) }}</td>
          </tr>
        </tbody>
      </table>
    </template>
    <div v-else class="dim"><span class="spinner" /> Loading…</div>
  </div>
</template>
