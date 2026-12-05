// Quiz Showdown calls. The server owns the timer and the score; we only display them.
export function useQuiz() {
  const { user } = useAuth()
  const info = ref<any>(null)
  const game = ref<any>(null)
  const busy = ref(false)
  const error = ref('')
  const storeKey = () => `arcade-quiz-${user.value?.game_id}`

  async function load() {
    info.value = await api('games/quiz/topics')
    const saved = localStorage.getItem(storeKey())
    if (saved && /^[0-9a-f]{32}$/.test(saved)) {
      try { game.value = await api(`games/quiz/games/${saved}`) } catch { localStorage.removeItem(storeKey()) }
    }
  }
  async function run(fn: () => Promise<any>) {
    error.value = ''
    busy.value = true
    try { game.value = await fn() } catch (e: any) { error.value = e.message } finally { busy.value = false }
  }
  const start = (topic: string) => run(async () => {
    const g = await api('games/quiz/games', { body: { topic } })
    localStorage.setItem(storeKey(), g.id)
    return g
  })
  const answer = (choice: number) => run(() => api(`games/quiz/games/${game.value.id}/answer`, { body: { choice } }))
  const next = () => run(() => api(`games/quiz/games/${game.value.id}/next`, { body: {} }))
  function reset() { game.value = null; localStorage.removeItem(storeKey()) }
  return { info, game, busy, error, load, start, answer, next, reset }
}
