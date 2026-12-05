<script setup lang="ts">
const { play } = useSfx()
const hovered = ref<string | null>(null)
// Decide once, before the scene mounts (the app is client-only). Release the probe context at once.
function hasWebGL() {
  try {
    const gl = document.createElement('canvas').getContext('webgl2') || document.createElement('canvas').getContext('webgl')
    gl?.getExtension('WEBGL_lose_context')?.loseContext()
    return !!gl
  } catch { return false }
}
const no3d = ref(!hasWebGL())
function go(id: string) { play('coin'); navigateTo(`/games/${id}`) }
watch(hovered, (v) => { if (v) play('hover') })
</script>

<template>
  <div>
    <section v-if="!no3d" class="lobby">
      <LobbyScene :games="[...GAMES]" :highlight="hovered" @hover="hovered = $event" @select="go" @failed="no3d = true" />
      <div class="lobby-title wrap">
        <h1 class="neon neon-cyan">CHOOSE YOUR GAME</h1>
        <p class="dim">Click a cabinet, or pick a card below.</p>
      </div>
    </section>
    <section v-else class="wrap" style="padding-top: 28px">
      <h1 class="neon neon-cyan">CHOOSE YOUR GAME</h1>
    </section>
    <section class="wrap cards">
      <article v-for="g in GAMES" :key="g.id" class="panel card" :class="{ on: hovered === g.id }" :style="{ '--c': g.color }"
        @mouseenter="hovered = g.id" @mouseleave="hovered = null" @focusin="hovered = g.id">
        <div class="icon" aria-hidden="true">{{ g.icon }}</div>
        <h2 class="neon" :style="{ color: g.color }">{{ g.name }}</h2>
        <p class="tagline">{{ g.tagline }}</p>
        <p class="dim small">{{ g.rules }}</p>
        <div class="row">
          <button class="btn big" :style="{ '--c': g.color }" @click="go(g.id)">▶ Play</button>
          <NuxtLink :to="`/games/${g.id}/leaderboard`" class="small">Leaderboard</NuxtLink>
          <span class="spacer" />
          <span class="tag dim">{{ g.framework }}</span>
        </div>
      </article>
    </section>
  </div>
</template>

<style scoped>
.lobby { position: relative; height: 62vh; min-height: 420px; max-height: 640px; border-bottom: 1px solid var(--panel-edge); }
.lobby-title { position: absolute; top: 18px; left: 0; right: 0; pointer-events: none; text-align: center; }
.lobby-title h1 { font-size: 2.2rem; margin: 0; }
.cards { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 22px; padding-top: 26px; padding-bottom: 20px; }
.card { border-color: color-mix(in srgb, var(--c) 40%, transparent); transition: transform 0.2s, box-shadow 0.2s; display: flex; flex-direction: column; }
.card.on { transform: translateY(-4px); box-shadow: 0 0 30px color-mix(in srgb, var(--c) 35%, transparent); }
.card .icon { font-size: 2.2rem; }
.card .tagline { font-weight: 600; }
.card .row { margin-top: auto; }
@media (max-width: 1000px) { .cards { grid-template-columns: 1fr; } }
</style>
