<script setup lang="ts">
const props = defineProps<{ game: string }>()
const emit = defineEmits<{ help: [] }>()
const meta = computed(() => gameById(props.game)!)
const { play } = useSfx()
</script>

<template>
  <div class="row gh">
    <NuxtLink to="/" class="btn small ghost" @click="play('click')">← Back to games</NuxtLink>
    <h1 class="neon" :style="{ color: meta.color }">{{ meta.icon }} {{ meta.name }}</h1>
    <span class="spacer" />
    <slot />
    <button class="btn small" :style="{ '--c': meta.color }" @click="play('click'); emit('help')">How to play</button>
    <NuxtLink :to="`/games/${game}/leaderboard`" class="btn small yellow" @click="play('click')">🏆 Leaderboard</NuxtLink>
  </div>
</template>

<style scoped>
.gh { margin-bottom: 18px; flex-wrap: wrap; }
.gh h1 { margin: 0; font-size: 1.6rem; }
</style>
