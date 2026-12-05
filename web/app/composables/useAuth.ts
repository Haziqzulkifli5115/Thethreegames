export type Player = { username: string; game_id: string; role: string; tokens_left_today?: number }

export function useAuth() {
  const user = useState<Player | null>('user', () => null)
  const checked = useState<boolean>('user-checked', () => false)

  async function loadMe(force = false) {
    if (checked.value && !force) return user.value
    try {
      user.value = await api<Player>('me')
    } catch {
      user.value = null
    }
    checked.value = true
    return user.value
  }

  async function login(email: string, password: string) {
    user.value = await api<Player>('auth/login', { body: { email, password } })
    checked.value = true
  }

  async function register(email: string, username: string, password: string, password_again: string) {
    user.value = await api<Player>('auth/register', { body: { email, username, password, password_again } })
    checked.value = true
  }

  async function logout(everywhere = false) {
    try { await api(everywhere ? 'auth/logout-all' : 'auth/logout', { body: {} }) } catch { /* signed out anyway */ }
    user.value = null
    await navigateTo('/login')
  }

  return { user, checked, loadMe, login, register, logout }
}
