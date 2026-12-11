/** Temporary gesture ownership; never changes body overflow or the scroll offset. */
export function acquireDragScrollGuard(onInterrupt: () => void): () => void {
  const controller = new AbortController()
  const stopScroll = (event: Event) => { if (event.cancelable) event.preventDefault() }
  const interrupted = () => onInterrupt()
  const hidden = () => { if (document.hidden) onInterrupt() }
  window.addEventListener('wheel', stopScroll, { passive: false, capture: true, signal: controller.signal })
  window.addEventListener('touchmove', stopScroll, { passive: false, capture: true, signal: controller.signal })
  window.addEventListener('blur', interrupted, { signal: controller.signal })
  document.addEventListener('visibilitychange', hidden, { signal: controller.signal })
  return () => controller.abort()
}
