import '@testing-library/jest-dom/vitest'
import { act, fireEvent, render, screen, waitFor } from '@testing-library/react'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { api, type PackageSummary, type PackagesResponse } from '../lib/api'
import { nearestScrollOffset } from '../lib/scroll'
import { ReviewView } from '../views/ReviewView'

vi.mock('../components/ResumeWysiwygEditor', () => ({
  ResumeWysiwygEditor: ({ packageId }: { packageId: number }) => (
    <div data-testid="resume-editor">{packageId}</div>
  ),
}))

const CARD_WIDTH = 225
const CARD_GAP = 8
const CARD_HEIGHT = 44
const INITIAL_IDS = [101, 102, 103, 104, 105, 106, 107, 108]
const geometryCleanups: Array<() => void> = []

function makePackage(id: number): PackageSummary {
  return {
    package_id: id,
    job_id: id,
    match_id: id,
    resume_pdf_path: '',
    diff_md_path: '',
    qa: {},
    greeting: '',
    retry_count: 0,
    factcheck_status: 'pass',
    package_created_at: '2026-12-30T00:00:00Z',
    score: 90,
    reasons: [],
    gaps: [],
    strategy: {},
    model: 'test',
    source: 'test',
    company: `公司 ${id}`,
    title: `岗位 ${id}`,
    cities: ['北京'],
    job_type: '校招',
    deadline: '2026-12-31',
    url: `https://example.test/jobs/${id}`,
    apply_channel: 'official',
    job_status: 'active',
    jd_text: `职位详情 ${id}`,
    decision: 'pending',
    decision_reason: '',
    application_status: '',
  }
}

function packageResponse(ids: number[]): PackagesResponse {
  return {
    packages: ids.map(makePackage),
    applications_count: 0,
    campus_count: ids.length,
    intern_count: 0,
    available_cities: [],
    global_filter_active: false,
    global_filter_summary: '',
  }
}

function deferred<T>() {
  let resolve!: (value: T) => void
  const promise = new Promise<T>((r) => {
    resolve = r
  })
  return { promise, resolve }
}

const cards = () => Array.from(document.querySelectorAll<HTMLButtonElement>('[data-package-id]'))

async function waitForCards(count: number) {
  await waitFor(() => {
    expect(document.querySelectorAll('[data-package-id]')).toHaveLength(count)
  })
}

/**
 * jsdom has no layout engine. Model a single horizontal scroll viewport whose
 * cards move with strip.scrollLeft, and apply scrollTo offsets immediately.
 */
function installFilmstripGeometry(viewportWidth = 700) {
  const strip = screen.getByLabelText('投递包胶片') as HTMLDivElement
  const scrollTo = vi.fn((options?: ScrollToOptions) => {
    strip.scrollLeft = options?.left ?? strip.scrollLeft
    strip.scrollTop = options?.top ?? strip.scrollTop
  })
  Object.defineProperty(strip, 'scrollTo', { configurable: true, writable: true, value: scrollTo })
  Object.defineProperty(strip, 'clientWidth', { configurable: true, get: () => viewportWidth })
  Object.defineProperty(strip, 'scrollWidth', {
    configurable: true,
    get: () => {
      const count = strip.querySelectorAll('[data-package-id]').length
      return count === 0 ? 0 : count * CARD_WIDTH + (count - 1) * CARD_GAP
    },
  })
 Object.defineProperty(strip, 'scrollHeight', { configurable: true, get: () => CARD_HEIGHT })
 Object.defineProperty(strip, 'clientHeight', { configurable: true, get: () => CARD_HEIGHT })
 Object.defineProperty(strip, 'clientLeft', { configurable: true, get: () => 0 })
 Object.defineProperty(strip, 'clientTop', { configurable: true, get: () => 0 })
  let scrollLeftValue = 0
  Object.defineProperty(strip, 'scrollLeft', {
    configurable: true,
    get: () => {
      const count = strip.querySelectorAll('[data-package-id]').length
      const max = count === 0 ? 0 : Math.max(0, count * CARD_WIDTH + (count - 1) * CARD_GAP - viewportWidth)
      return Math.min(Math.max(scrollLeftValue, 0), max)
    },
    set: (value: number) => {
      scrollLeftValue = value
    },
  })

  const rect = (left: number, width: number, height = CARD_HEIGHT): DOMRect =>
    ({
      left,
      right: left + width,
      top: 0,
      bottom: height,
      width,
      height,
      x: left,
      y: 0,
      toJSON: () => ({}),
    }) as DOMRect

  const originalGetBoundingClientRect = HTMLElement.prototype.getBoundingClientRect
  Object.defineProperty(HTMLElement.prototype, 'getBoundingClientRect', {
    configurable: true,
    writable: true,
    value: function (this: HTMLElement): DOMRect {
      if (this === strip) return rect(0, viewportWidth)
      if (this.matches('[data-package-id]') && this.closest('[aria-label="投递包胶片"]') === strip) {
        const siblings = Array.from(strip.querySelectorAll<HTMLElement>('[data-package-id]'))
        return rect(siblings.indexOf(this) * (CARD_WIDTH + CARD_GAP) - strip.scrollLeft, CARD_WIDTH)
      }
      return originalGetBoundingClientRect.call(this)
    },
  })
  geometryCleanups.push(() => {
    Object.defineProperty(HTMLElement.prototype, 'getBoundingClientRect', {
      configurable: true,
      writable: true,
      value: originalGetBoundingClientRect,
    })
  })
  return { strip, scrollTo }
}

function spyOnScrollIntoView() {
  const original = Element.prototype.scrollIntoView
  const spy = vi.fn()
  Object.defineProperty(Element.prototype, 'scrollIntoView', { configurable: true, writable: true, value: spy })
  geometryCleanups.push(() => {
    Object.defineProperty(Element.prototype, 'scrollIntoView', { configurable: true, writable: true, value: original })
  })
  return spy
}

describe('nearestScrollOffset', () => {
  it('keeps a fully visible target in place, then aligns only the crossed edge', () => {
    const viewport = { viewportStart: 100, viewportEnd: 300, max: 500 }
    expect(nearestScrollOffset({ ...viewport, targetStart: 150, targetEnd: 250, current: 40 })).toBe(40)
    expect(nearestScrollOffset({ ...viewport, targetStart: 40, targetEnd: 90, current: 150 })).toBe(90)
    expect(nearestScrollOffset({ ...viewport, targetStart: 250, targetEnd: 340, current: 120 })).toBe(160)
  })

  it('clamps the result to the valid scroll range', () => {
    const viewport = { viewportStart: 100, viewportEnd: 300, max: 500 }
    expect(nearestScrollOffset({ ...viewport, targetStart: 40, targetEnd: 90, current: 20 })).toBe(0)
    expect(nearestScrollOffset({ ...viewport, targetStart: 550, targetEnd: 650, current: 450 })).toBe(500)
  })
})

describe('ReviewView filmstrip reveal', () => {
  beforeEach(() => {
    vi.spyOn(api, 'fetchResumeTemplates').mockResolvedValue({
      status: 'ok',
      default_template: '',
      templates: [],
    })
    vi.spyOn(api, 'fetchPackages').mockResolvedValue(packageResponse(INITIAL_IDS))
    vi.spyOn(api, 'fetchPackageDetail').mockImplementation(async (id) => makePackage(id))
  })

  afterEach(() => {
    geometryCleanups.splice(0).forEach((cleanup) => cleanup())
    vi.restoreAllMocks()
    vi.unstubAllGlobals()
  })

  it('clicking an off-screen card selects it and scrolls the strip horizontally only', async () => {
    render(<ReviewView onToast={vi.fn()} />)
    await waitForCards(INITIAL_IDS.length)
    const { strip, scrollTo } = installFilmstripGeometry(700)
    const scrollIntoView = spyOnScrollIntoView()
    const windowScrollTo = vi.spyOn(window, 'scrollTo').mockImplementation(() => {})
    const windowScrollBy = vi.spyOn(window, 'scrollBy').mockImplementation(() => {})

    expect(cards()[0]).toHaveAttribute('aria-pressed', 'true')
    fireEvent.click(cards()[5])
    await waitFor(() => {
      expect(scrollTo).toHaveBeenCalledWith({ left: 690, top: 0, behavior: 'smooth' })
      expect(cards()[5]).toHaveAttribute('aria-pressed', 'true')
    })
    expect(cards()[5].getBoundingClientRect().left).toBeGreaterThanOrEqual(0)
    expect(cards()[5].getBoundingClientRect().right).toBeLessThanOrEqual(strip.clientWidth)

    // Repeated rightward navigation advances to the next card boundary.
    fireEvent.click(cards()[6])
    await waitFor(() => {
      expect(scrollTo).toHaveBeenLastCalledWith({ left: 923, top: 0, behavior: 'smooth' })
    })
    expect(strip.scrollLeft).toBe(923)

    // Moving left reveals the left edge of an earlier card without centering it.
    fireEvent.click(cards()[3])
    await waitFor(() => {
      expect(scrollTo).toHaveBeenLastCalledWith({ left: 699, top: 0, behavior: 'smooth' })
    })
    expect(strip.scrollLeft).toBe(699)

    // A fully visible card needs no motion and must not re-center the strip.
    fireEvent.click(cards()[4])
    await waitFor(() => {
      expect(scrollTo).toHaveBeenLastCalledWith({ left: 699, top: 0, behavior: 'auto' })
    })
    expect(strip.scrollLeft).toBe(699)
    expect(strip.scrollTop).toBe(0)
    expect(windowScrollTo).not.toHaveBeenCalled()
    expect(windowScrollBy).not.toHaveBeenCalled()
    expect(scrollIntoView).not.toHaveBeenCalled()
  })

  it('keyboard navigation selects the next/previous card and smoothly reveals it', async () => {
    render(<ReviewView onToast={vi.fn()} />)
    await waitForCards(INITIAL_IDS.length)
    const { scrollTo } = installFilmstripGeometry(300)

    fireEvent.keyDown(window, { key: 'ArrowRight' })
    await waitFor(() => {
      expect(scrollTo).toHaveBeenLastCalledWith({ left: 158, top: 0, behavior: 'smooth' })
      expect(cards()[1]).toHaveAttribute('aria-pressed', 'true')
    })
    expect(cards()[1].getBoundingClientRect().left).toBeGreaterThanOrEqual(0)
    expect(cards()[1].getBoundingClientRect().right).toBeLessThanOrEqual(300)

    fireEvent.keyDown(window, { key: 'ArrowLeft' })
    await waitFor(() => {
      expect(scrollTo).toHaveBeenLastCalledWith({ left: 0, top: 0, behavior: 'smooth' })
      expect(cards()[0]).toHaveAttribute('aria-pressed', 'true')
    })
  })

  it('reveals the default first result after search and job-type filter reloads', async () => {
    const searchResult = deferred<PackagesResponse>()
    const filterResult = deferred<PackagesResponse>()
   vi.mocked(api.fetchPackages).mockImplementation((params = {}) => {
     if (params.job_type === '实习') return filterResult.promise
      if (params.q === '只剩') return searchResult.promise
     return Promise.resolve(packageResponse(INITIAL_IDS))
   })
    render(<ReviewView onToast={vi.fn()} />)
    await waitForCards(INITIAL_IDS.length)
    const { strip, scrollTo } = installFilmstripGeometry(700)

    // Simulate a stale horizontal offset surviving the list replacement.
    strip.scrollLeft = 480
    fireEvent.change(screen.getByPlaceholderText('搜索公司、岗位名称或城市...'), { target: { value: '只剩' } })
    await waitFor(() => {
      expect(api.fetchPackages).toHaveBeenCalledWith(expect.objectContaining({ q: '只剩' }))
    })
    await act(async () => {
      searchResult.resolve(packageResponse([104, 105, 106, 107, 108, 109]))
      await searchResult.promise
    })
    await waitForCards(6)
    await waitFor(() => {
      expect(cards()[0]).toHaveAttribute('aria-pressed', 'true')
      expect(strip.scrollLeft).toBe(0)
      expect(scrollTo).toHaveBeenLastCalledWith({ left: 0, top: 0, behavior: 'smooth' })
    })

    strip.scrollLeft = 180
    fireEvent.click(screen.getByRole('tab', { name: /^实习/ }))
    await waitFor(() => {
      expect(api.fetchPackages).toHaveBeenCalledWith(expect.objectContaining({ job_type: '实习' }))
    })
    await act(async () => {
      filterResult.resolve(packageResponse([106, 107, 108, 109, 110, 111]))
      await filterResult.promise
    })
    await waitForCards(6)
    await waitFor(() => {
      expect(cards()[0]).toHaveAttribute('data-package-id', '106')
      expect(cards()[0]).toHaveAttribute('aria-pressed', 'true')
      expect(strip.scrollLeft).toBe(0)
      expect(scrollTo).toHaveBeenLastCalledWith({ left: 0, top: 0, behavior: 'smooth' })
    })
  })

  it('reveals an externally focused package when focusPackageId changes', async () => {
    const onToast = vi.fn()
    const onFocusPackageConsumed = vi.fn()
    const view = render(
      <ReviewView onToast={onToast} focusPackageId={null} onFocusPackageConsumed={onFocusPackageConsumed} />,
    )
    await waitForCards(INITIAL_IDS.length)
    const { scrollTo } = installFilmstripGeometry(700)

    view.rerender(
      <ReviewView onToast={onToast} focusPackageId={108} onFocusPackageConsumed={onFocusPackageConsumed} />,
    )
    await waitFor(() => {
      expect(cards()[7]).toHaveAttribute('aria-pressed', 'true')
      expect(scrollTo).toHaveBeenLastCalledWith({ left: 1156, top: 0, behavior: 'smooth' })
      expect(onFocusPackageConsumed).toHaveBeenCalledTimes(1)
    })
    expect(cards()[7].getBoundingClientRect().left).toBeGreaterThanOrEqual(0)
    expect(cards()[7].getBoundingClientRect().right).toBeLessThanOrEqual(700)
  })

  it('uses instant container scrolling when prefers-reduced-motion is set', async () => {
    vi.stubGlobal('matchMedia', vi.fn((query: string): MediaQueryList => ({
      matches: query === '(prefers-reduced-motion: reduce)',
      media: query,
      onchange: null,
      addEventListener: vi.fn(),
      removeEventListener: vi.fn(),
      addListener: vi.fn(),
      removeListener: vi.fn(),
      dispatchEvent: vi.fn(),
    }) as MediaQueryList))
    render(<ReviewView onToast={vi.fn()} />)
    await waitForCards(INITIAL_IDS.length)
    const { scrollTo } = installFilmstripGeometry(700)

    fireEvent.click(cards()[5])
    await waitFor(() => {
      expect(scrollTo).toHaveBeenLastCalledWith({ left: 690, top: 0, behavior: 'auto' })
    })
  })
})
