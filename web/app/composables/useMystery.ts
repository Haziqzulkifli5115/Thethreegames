// Midnight Mansion calls. Suspect replies stream word by word (ndjson).
export function useMystery() {
  const { user } = useAuth()
  const caseInfo = ref<any>(null)
  const game = ref<any>(null)
  const streaming = ref('')
  const streamingWho = ref<string | null>(null)
  const busy = ref(false)
  const error = ref('')
  const storeKey = () => `arcade-mystery-${user.value?.game_id}`

  async function load() {
    error.value = ''
    caseInfo.value = await api('games/mystery/case')
    const saved = localStorage.getItem(storeKey())
    if (saved && /^[0-9a-f]{32}$/.test(saved)) {
      try { game.value = await api(`games/mystery/games/${saved}`); return } catch { localStorage.removeItem(storeKey()) }
    }
  }

  async function newGame() {
    error.value = ''
    busy.value = true
    try {
      game.value = await api('games/mystery/games', { body: {} })
      localStorage.setItem(storeKey(), game.value.id)
    } catch (e: any) { error.value = e.message } finally { busy.value = false }
  }

  async function streamAction(path: string, body: any, who: string | null, onToken?: () => void) {
    error.value = ''
    busy.value = true
    streaming.value = ''
    streamingWho.value = who
    try {
      const res = await apiFetch(`games/mystery/games/${game.value.id}/${path}`, { body: { ...body, stream: true } })
      if (!res.ok) throw await toApiError(res)
      for await (const ev of ndjson(res)) {
        if (ev.type === 'token') { streaming.value += ev.text; onToken?.() }
        else if (ev.type === 'error') error.value = ev.error?.message || 'Something went wrong. Try again.'
        else if (ev.type === 'game') game.value = ev.game
      }
    } catch (e: any) { error.value = e.message } finally {
      busy.value = false
      streaming.value = ''
      streamingWho.value = null
    }
  }

  const ask = (suspect: string, question: string, onToken?: () => void) => streamAction('ask', { suspect, question }, suspect, onToken)
  const search = (room: string, onToken?: () => void) => streamAction('search', { room }, 'room', onToken)
  const files = (question: string, onToken?: () => void) => streamAction('files', { question }, 'files', onToken)
  const confirm = (yes: boolean, onToken?: () => void) => streamAction('confirm', { yes }, 'narrator', onToken)

  async function accuse(suspect: string, weapon: string) {
    error.value = ''
    busy.value = true
    try { game.value = await api(`games/mystery/games/${game.value.id}/accuse`, { body: { suspect, weapon } }) }
    catch (e: any) { error.value = e.message } finally { busy.value = false }
  }

  function forget() { localStorage.removeItem(storeKey()); game.value = null }

  return { caseInfo, game, streaming, streamingWho, busy, error, load, newGame, ask, search, files, confirm, accuse, forget }
}
