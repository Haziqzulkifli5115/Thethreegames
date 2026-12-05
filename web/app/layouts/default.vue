<script setup lang="ts">
const { user, logout } = useAuth()
const { muted, toggle, play } = useSfx()
const route = useRoute()
const gameAccent = computed(() => {
  const m = route.path.match(/^\/games\/(mystery|kitchen|quiz)/)
  return m ? `var(--${m[1]})` : 'var(--pink)'
})
</script>

<template>
  <div class="shell">
    <header class="top" :style="{ '--accent': gameAccent }">
      <div class="wrap row">
        <NuxtLink to="/" class="logo mono" @click="play('click')">
          <span class="neon neon-pink flicker">AI</span><span class="neon neon-cyan">ARCADE</span>
        </NuxtLink>
        <nav v-if="user" class="row nav">
          <NuxtLink to="/" @click="play('click')">Games</NuxtLink>
          <NuxtLink to="/profile" @click="play('click')">Profile</NuxtLink>
        </nav>
        <div class="spacer" />
        <button class="btn ghost small" :aria-pressed="!muted" :title="muted ? 'Sound is off' : 'Sound is on'" @click="toggle">
          {{ muted ? '🔇 Sound off' : '🔊 Sound on' }}
        </button>
        <template v-if="user">
          <span class="who"><span class="dim small">Player</span> <strong>{{ user.username }}</strong> <span class="tag mono neon-yellow">{{ user.game_id }}</span></span>
          <button class="btn pink small" @click="play('click'); logout()">Sign out</button>
        </template>
      </div>
    </header>
    <main>
      <slot />
    </main>
    <footer class="wrap foot dim small">
      AI Arcade · the model writes the words, code decides who wins.
    </footer>
  </div>
</template>

<style scoped>
.shell { min-height: 100vh; display: flex; flex-direction: column; }
main { flex: 1; }
.top { position: sticky; top: 0; z-index: 50; background: rgba(7, 4, 26, 0.78); backdrop-filter: blur(10px); border-bottom: 1px solid color-mix(in srgb, var(--accent) 45%, transparent); box-shadow: 0 0 30px color-mix(in srgb, var(--accent) 18%, transparent); }
.top .row { height: 64px; }
.logo { font-size: 1.3rem; font-weight: 700; letter-spacing: 0.12em; display: flex; gap: 8px; text-decoration: none !important; }
.nav { gap: 18px; margin-left: 24px; }
.nav a { color: var(--ink-dim); font-weight: 600; }
.nav a.router-link-exact-active { color: var(--ink); text-shadow: 0 0 8px var(--accent); }
.who { display: flex; gap: 8px; align-items: center; }
.foot { padding: 18px 28px 26px; text-align: center; }
</style>
