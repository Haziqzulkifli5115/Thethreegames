// Comfort only: sends signed-out visitors to /login. The gateway still refuses
// every game call without a valid session, whatever the page does.
const PUBLIC = new Set(['/login', '/forgot', '/reset-password'])

export default defineNuxtRouteMiddleware(async (to) => {
  const { loadMe, user } = useAuth()
  const me = await loadMe()
  if (!me && !PUBLIC.has(to.path)) return navigateTo('/login')
  if (me && to.path === '/login') return navigateTo('/')
  void user
})
