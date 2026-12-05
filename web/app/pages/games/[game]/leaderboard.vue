<script setup lang="ts">
const route = useRoute()
const game = computed(() => String(route.params.game))
const meta = computed(() => gameById(game.value))
if (!meta.value) navigateTo('/')
</script>

<template>
  <div v-if="meta" class="wrap page" style="max-width: 860px">
    <div class="row" style="margin-bottom: 16px">
      <NuxtLink :to="`/games/${game}`" class="btn small ghost">← Back to {{ meta.name }}</NuxtLink>
      <span class="spacer" />
      <NuxtLink to="/" class="btn small ghost">All games</NuxtLink>
    </div>
    <div class="panel" :style="{ borderColor: meta.color }">
      <h1 class="neon" :style="{ color: meta.color }">🏆 {{ meta.name }} leaderboard</h1>
      <LeaderboardTable :game="game" />
      <p class="dim small" style="margin-top: 12px">Top 10 by username and Game ID only. Scores come from the game servers, never from this page. Boards refresh every 30 seconds.</p>
    </div>
  </div>
</template>
