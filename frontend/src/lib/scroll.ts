export type ScrollAxis = 'x' | 'y' | 'both'

export interface NearestScrollInput {
  targetStart: number
  targetEnd: number
  viewportStart: number
  viewportEnd: number
  current: number
  max: number
}

/** Compute the smallest offset change that reveals a whole target on one axis. */
export function nearestScrollOffset({
  targetStart,
  targetEnd,
  viewportStart,
  viewportEnd,
  current,
  max,
}: NearestScrollInput): number {
  let next = current
  if (targetStart < viewportStart) {
    next = current - (viewportStart - targetStart)
  } else if (targetEnd > viewportEnd) {
    next = current + (targetEnd - viewportEnd)
  }
  return Math.min(Math.max(next, 0), Math.max(max, 0))
}

export interface ContainerScrollOptions {
  /** Axis of this container that may move. Other axes and ancestors stay untouched. */
  axis?: ScrollAxis
  reducedMotion?: boolean
}

/** Read the user preference at scroll time so changes take effect without remounting. */
export function prefersReducedMotion(): boolean {
  return typeof window !== 'undefined' && typeof window.matchMedia === 'function' && window.matchMedia('(prefers-reduced-motion: reduce)').matches
}

/**
 * Reveal a descendant inside its own scroll container, using nearest-edge alignment.
 * Deliberately does not call target.scrollIntoView(): that would also scroll ancestors,
 * including the page vertically. This only changes the container's own scroll box.
 */
export function scrollIntoContainer(
  target: Element | null | undefined,
  container: Element | null | undefined,
  options: ContainerScrollOptions = {},
): boolean {
  if (!target || !container || target === container || !container.contains(target)) return false

  const axis = options.axis ?? 'x'
  const canScrollX = axis !== 'y' && container.scrollWidth > container.clientWidth
  const canScrollY = axis !== 'x' && container.scrollHeight > container.clientHeight
  if (!canScrollX && !canScrollY) return false

  const targetRect = target.getBoundingClientRect()
  const containerRect = container.getBoundingClientRect()
  const currentLeft = container.scrollLeft
  const currentTop = container.scrollTop
  let nextLeft = currentLeft
  let nextTop = currentTop

  if (canScrollX) {
    // Use the padding box, not the border box, so the full card clears borders too.
    const viewportLeft = containerRect.left + container.clientLeft
    nextLeft = nearestScrollOffset({
      targetStart: targetRect.left,
      targetEnd: targetRect.right,
      viewportStart: viewportLeft,
      viewportEnd: viewportLeft + container.clientWidth,
      current: currentLeft,
      max: container.scrollWidth - container.clientWidth,
    })
  }

  if (canScrollY) {
    const viewportTop = containerRect.top + container.clientTop
    nextTop = nearestScrollOffset({
      targetStart: targetRect.top,
      targetEnd: targetRect.bottom,
      viewportStart: viewportTop,
      viewportEnd: viewportTop + container.clientHeight,
      current: currentTop,
      max: container.scrollHeight - container.clientHeight,
    })
  }

  const shouldMove = Math.abs(nextLeft - currentLeft) > 0.01 || Math.abs(nextTop - currentTop) > 0.01
  const canScrollTo = typeof container.scrollTo === 'function'
  if (!shouldMove && !canScrollTo) return false

  const reduced = options.reducedMotion ?? prefersReducedMotion()
  const behavior: ScrollBehavior = reduced ? 'auto' : shouldMove ? 'smooth' : 'auto'
  if (canScrollTo) {
    // An instant scroll, even to the same offsets, aborts an in-flight smooth scroll.
    // Without that, rapid key navigation could let the previous animation carry the card away.
    container.scrollTo({ left: nextLeft, top: nextTop, behavior })
  } else {
    // jsdom and legacy engines have no Element.scrollTo; stay container-only and instant.
    container.scrollLeft = nextLeft
    container.scrollTop = nextTop
  }
  return true
}
