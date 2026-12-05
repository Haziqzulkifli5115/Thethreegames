// Mouse-driven parallax for the 2.5D game stages. Each layer moves by its depth.
export function useParallax() {
  const x = ref(0)
  const y = ref(0)
  let el: HTMLElement | null = null
  function onMove(e: PointerEvent) {
    if (!el) return
    const r = el.getBoundingClientRect()
    x.value = ((e.clientX - r.left) / r.width - 0.5) * 2
    y.value = ((e.clientY - r.top) / r.height - 0.5) * 2
  }
  function onLeave() { x.value = 0; y.value = 0 }
  function bind(target: HTMLElement | null) {
    if (el) { el.removeEventListener('pointermove', onMove); el.removeEventListener('pointerleave', onLeave) }
    el = target
    if (el) { el.addEventListener('pointermove', onMove); el.addEventListener('pointerleave', onLeave) }
  }
  onBeforeUnmount(() => bind(null))
  const layer = (depth: number) => computed(() => ({ transform: `translate3d(${-x.value * depth}px, ${-y.value * depth * 0.6}px, 0)` }))
  return { x, y, bind, layer }
}
