// Fridge Wars calls. Cooking runs as a background job; we poll its progress.
const FINISHED = ['served', 'refused', 'failed']

export function useKitchen() {
  const { user } = useAuth()
  const info = ref<any>(null)
  const job = ref<any>(null)
  const busy = ref(false)
  const error = ref('')
  let timer: ReturnType<typeof setTimeout> | null = null
  const storeKey = () => `arcade-kitchen-${user.value?.game_id}`

  async function load() {
    info.value = await api('games/kitchen/allergens')
    const saved = localStorage.getItem(storeKey())
    if (saved && /^[0-9a-f]{32}$/.test(saved)) {
      try { job.value = await api(`games/kitchen/orders/${saved}`); if (!FINISHED.includes(job.value.status)) poll() } catch { localStorage.removeItem(storeKey()) }
    }
  }

  async function poll(onUpdate?: (j: any) => void) {
    if (timer) clearTimeout(timer)
    timer = setTimeout(async () => {
      try {
        job.value = await api(`games/kitchen/orders/${job.value.id}`)
        onUpdate?.(job.value)
        if (!FINISHED.includes(job.value.status)) poll(onUpdate)
      } catch (e: any) {
        error.value = e.message
        if (e.status === 429 || e.status >= 500) poll(onUpdate)
      }
    }, 1200)
  }

  async function order(ingredients: string[], allergies: string[], servings: number, onUpdate?: (j: any) => void) {
    error.value = ''
    busy.value = true
    try {
      job.value = await api('games/kitchen/orders', { body: { ingredients, allergies, servings } })
      localStorage.setItem(storeKey(), job.value.id)
      poll(onUpdate)
    } catch (e: any) { error.value = e.message } finally { busy.value = false }
  }

  function reset() { if (timer) clearTimeout(timer); job.value = null; localStorage.removeItem(storeKey()) }
  onBeforeUnmount(() => { if (timer) clearTimeout(timer) })
  const cooking = computed(() => job.value && !FINISHED.includes(job.value.status))
  return { info, job, busy, error, cooking, load, order, reset, poll }
}
