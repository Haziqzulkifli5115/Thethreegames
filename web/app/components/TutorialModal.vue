<script setup lang="ts">
defineProps<{ open: boolean; title: string; color: string; steps: { icon: string; text: string }[] }>()
const emit = defineEmits<{ close: [] }>()
const step = ref(0)
function onKey(e: KeyboardEvent) { if (e.key === 'Escape') emit('close') }
onMounted(() => window.addEventListener('keydown', onKey))
onBeforeUnmount(() => window.removeEventListener('keydown', onKey))
</script>

<template>
  <Teleport to="body">
    <div v-if="open" class="overlay" role="dialog" aria-modal="true" :aria-label="`How to play ${title}`" @click.self="emit('close')">
      <div class="panel modal" :style="{ '--c': color }">
        <h2 class="neon" :style="{ color }">How to play: {{ title }}</h2>
        <ol class="steps">
          <li v-for="(s, i) in steps" :key="i" :class="{ on: i === step }" @mouseenter="step = i">
            <span class="ic" aria-hidden="true">{{ s.icon }}</span><span>{{ s.text }}</span>
          </li>
        </ol>
        <div class="row">
          <span class="dim small">You can open this again with "How to play".</span>
          <span class="spacer" />
          <button class="btn" :style="{ '--c': color }" autofocus @click="emit('close')">Let's play</button>
        </div>
      </div>
    </div>
  </Teleport>
</template>

<style scoped>
.overlay { position: fixed; inset: 0; background: rgba(3, 1, 12, 0.75); display: grid; place-items: center; z-index: 200; padding: 20px; }
.modal { max-width: 620px; width: 100%; border-color: var(--c); box-shadow: 0 0 40px color-mix(in srgb, var(--c) 30%, transparent); }
.steps { list-style: none; padding: 0; margin: 0 0 18px; display: grid; gap: 10px; }
.steps li { display: flex; gap: 14px; align-items: flex-start; padding: 10px 12px; border-radius: 10px; border: 1px solid transparent; }
.steps li.on { border-color: color-mix(in srgb, var(--c) 50%, transparent); background: color-mix(in srgb, var(--c) 8%, transparent); }
.ic { font-size: 1.5rem; line-height: 1; }
</style>
