// "How to play" is shown automatically the first time a player opens each game.
export function useTutorial(game: string) {
  const open = ref(false)
  onMounted(() => {
    if (localStorage.getItem(`arcade-tutorial-${game}`) !== 'seen') open.value = true
  })
  function close() {
    open.value = false
    localStorage.setItem(`arcade-tutorial-${game}`, 'seen')
  }
  return { open, show: () => { open.value = true }, close }
}
