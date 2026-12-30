import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'
import { fireEvent, render, screen, waitFor } from '@testing-library/react'
import { ResumeWysiwygEditor } from '../components/ResumeWysiwygEditor'
import { api, type ResumeDocumentData } from '../lib/api'

const TEMPLATES = [
  {
    id: 'obsidian_column',
    name: '曜石双栏（侧栏结构）',
    tagline: '左暗黑信息侧栏 × 右白编号主栏',
    best_for: '互联网、管培生、财务BP',
    style_note: '双栏',
    accent_hex: '#1B2430',
  },
  {
    id: 'executive_classic',
    name: '经典商务（单栏结构）',
    tagline: '顶栏饰条',
    best_for: '金融、审计',
    style_note: '单栏',
    accent_hex: '#1A365D',
  },
  {
    id: 'ats_plain_single',
    name: '底稿蓝 · 财会 ATS 单栏',
    tagline: '深海军蓝线性单栏 × 黑白正文 · 参考高校职业指南与 ATS 解析建议',
    best_for: '会计/审计/税务/财务管理及财务管培生、四大/八大事务所、银行与央国企校招网申',
    style_note: '参考 USC / UCLA / SDSU / Harvard 公开指南与 Greenhouse 解析建议，独立实现。',
    accent_hex: '#17324D',
  },
]

const PHOTO_DATA_URL = 'data:image/png;base64,AAAA'
const DEMO_URL = 'https://demo.example.com/finance-showcase'

const DEMO_DOC: ResumeDocumentData = {
  basic: {
    name: '张示例',
    targetRole: '财务管理培训生',
    companyTarget: '示例集团财务共享中心',
    location: '北京',
    phone: '138-0000-0000',
    email: 'demo.candidate@example.com',
    demoUrl: DEMO_URL,
    politicalStatus: '共青团员',
    status: '2027届本科学历（2023.09 - 2027.06）',
    photoDataUrl: PHOTO_DATA_URL,
    tagPills: ['初级会计专业技术资格证书', '意向区域：北京', '2027届会计学本科'],
  },
  education: [
    {
      id: 'edu_1',
      school: '示例财经大学',
      college: '会计学院',
      major: '会计学',
      degree: '本科',
      period: '2023.09 - 2027.06',
      courses: '中级财务会计、审计学、财务管理',
    },
  ],
  internships: [
    {
      id: 'intern_1',
      org: '示例会计师事务所',
      role: '审计助理实习生',
      period: '2025.07 - 2025.10',
      bullets: [
        { id: 'b1', original: '', text: '使用 Excel 与用友U8 完成 120 份审计底稿核对。' },
        { id: 'b2', original: '', text: '使用 Python 清洗 3 家客户往来数据。' },
      ],
    },
  ],
  projects: [
    {
      id: 'proj_1',
      org: '财务共享服务中心实训系统',
      role: '项目负责人',
      period: '2025.03 - 2025.06',
      bullets: [{ id: 'b3', original: '', text: '搭建费用报销审批原型，覆盖 5 类业务单据。' }],
    },
  ],
  skills: [
    { id: 'sk_1', category: '财税与ERP系统', name: '用友U8（熟练）、金蝶EAS（熟练）', level: '' },
    { id: 'sk_2', category: '数据与分析', name: 'Excel（熟练）、SQL（熟练）', level: '' },
  ],
  certifications: ['初级会计专业技术资格证书', '大学英语六级（CET-6）'],
  summary: '',
  customSections: [],
  style: {
    templateId: 'ats_plain_single',
    accentColor: '#17324D',
    fontFamily: 'sans',
    fontSize: 10.5,
    lineHeight: 1.4,
    sectionGap: 10,
    pagePadding: 22,
  },
  modules: [
    { id: 'education', label: '教育背景', visible: true },
    { id: 'internships', label: '实习经历', visible: true },
    { id: 'projects', label: '项目与实训', visible: true },
    { id: 'skills', label: '专业技能', visible: true },
    { id: 'certifications', label: '资格证书', visible: true },
    { id: 'summary', label: '自我定位', visible: false },
  ],
}

function makeDoc(style: Partial<ResumeDocumentData['style']> = {}): ResumeDocumentData {
  return {
    ...structuredClone(DEMO_DOC),
    style: { ...DEMO_DOC.style, ...style },
  }
}

function renderEditor(doc: ResumeDocumentData = makeDoc()) {
  vi.spyOn(api, 'fetchPackageResumeDoc').mockResolvedValue({
    status: 'ok',
    package_id: 7,
    doc: structuredClone(doc),
    ats_report: {
      must_have: ['Excel'],
      nice_to_have: ['Python'],
      coverage_pct: 80,
      hit_keywords: ['Excel'],
      missing_keywords: [],
      gap_guidance: 'demo',
    },
  })
  const onSavedPdf = vi.fn()
  const onTemplateChange = vi.fn()
  const onToast = vi.fn()
  const utils = render(
    <ResumeWysiwygEditor
      packageId={7}
      templates={TEMPLATES}
      onSavedPdf={onSavedPdf}
      onTemplateChange={onTemplateChange}
      onToast={onToast}
    />,
  )
  return { ...utils, onSavedPdf, onTemplateChange, onToast }
}

beforeEach(() => {
  vi.stubGlobal(
    'ResizeObserver',
    class {
      observe() {}
      unobserve() {}
      disconnect() {}
    },
  )
})

afterEach(() => {
  vi.restoreAllMocks()
  vi.unstubAllGlobals()
})

describe('Ledger Blue finance ATS template', () => {
  it('renders a single-column navy-header layout while keeping every resume field editable', async () => {
    const { container } = renderEditor()
    await screen.findByText('张示例')

    const page = container.querySelector('.resume-page') as HTMLElement
    expect(page).not.toBeNull()
    const header = page.querySelector('header') as HTMLElement
    expect(header.style.borderTop).toContain('2px solid')
    expect(header.style.borderBottom).toContain('1px solid')
    expect(Array.from(page.querySelectorAll<HTMLElement>('div')).some((el) => el.style.padding === '16mm')).toBe(true)
    expect(page.textContent).not.toContain('CURRICULUM VITAE')

    // Photo stays hidden by default even though the document carries a photo.
    expect(page.querySelector('img[alt="avatar"]')).toBeNull()

    const editables = Array.from(page.querySelectorAll<HTMLElement>('[contenteditable="true"]'))
    expect(editables.length).toBeGreaterThanOrEqual(26)
    const editableTexts = editables.map((el) => el.textContent || '')
    const requiredEditableValues = [
      '张示例',
      '财务管理培训生',
      '138-0000-0000',
      'demo.candidate@example.com',
      DEMO_URL,
      '2027届本科学历（2023.09 - 2027.06）',
      '示例财经大学',
      '会计学院',
      '会计学',
      '本科',
      '2023.09 - 2027.06',
      '中级财务会计、审计学、财务管理',
      '示例会计师事务所',
      '审计助理实习生',
      '2025.07 - 2025.10',
      '使用 Excel 与用友U8 完成 120 份审计底稿核对。',
      '使用 Python 清洗 3 家客户往来数据。',
      '财务共享服务中心实训系统',
      '项目负责人',
      '2025.03 - 2025.06',
      '搭建费用报销审批原型，覆盖 5 类业务单据。',
      '财税与ERP系统',
      '用友U8（熟练）、金蝶EAS（熟练）',
      '数据与分析',
      'Excel（熟练）、SQL（熟练）',
      '初级会计专业技术资格证书',
      '大学英语六级（CET-6）',
    ]
    for (const expected of requiredEditableValues) {
      expect(editableTexts.some((text) => text.includes(expected))).toBe(true)
    }
  })

  it('hides the optional photo by default and lets the editor explicitly opt in', async () => {
    const { container } = renderEditor()
    await screen.findByText('张示例')
    const page = container.querySelector('.resume-page') as HTMLElement

    expect(page.querySelector('img[alt="avatar"]')).toBeNull()
    expect(screen.queryByRole('button', { name: /证件照：显示/ })).toBeNull()

    fireEvent.click(screen.getByRole('button', { name: /证件照：隐藏/ }))
    await waitFor(() => expect(page.querySelector('img[alt="avatar"]')).not.toBeNull())
    expect(page.querySelector('img[alt="avatar"]')?.getAttribute('src')).toBe(PHOTO_DATA_URL)
    expect(screen.getByRole('button', { name: /证件照：显示/ })).toBeTruthy()

    fireEvent.click(screen.getByRole('button', { name: /证件照：显示/ }))
    await waitFor(() => expect(page.querySelector('img[alt="avatar"]')).toBeNull())
  })

  it('shows the navy ATS thumbnail and switches layout from another template', async () => {
    const { container, onTemplateChange } = renderEditor(makeDoc({ templateId: 'executive_classic', accentColor: '#1A365D' }))
    await screen.findByText('张示例')
    const initialPage = container.querySelector('.resume-page') as HTMLElement
    // The executive template still shows an uploaded photo.
    expect(initialPage.querySelector('img[alt="avatar"]')).not.toBeNull()

    fireEvent.click(screen.getByRole('button', { name: /更换模板/ }))
    const thumb = container.querySelector('[data-template-thumb="ats_plain_single"]') as HTMLElement
    expect(thumb).not.toBeNull()
    const swatches = Array.from(thumb.querySelectorAll<HTMLElement>('div')).map((el) => el.style.backgroundColor)
    expect(swatches.some((color) => color === 'rgb(23, 50, 77)' || color.toLowerCase() === '#17324d')).toBe(true)

    const card = screen.getByText('底稿蓝 · 财会 ATS 单栏').closest('button') as HTMLButtonElement
    expect(card).toBeTruthy()
    fireEvent.click(card)

    expect(onTemplateChange).toHaveBeenCalledWith('ats_plain_single')
    await waitFor(() => {
      const header = container.querySelector('.resume-page header') as HTMLElement | null
      expect(header?.style.borderTop).toContain('2px solid')
    })
    const switchedPage = container.querySelector('.resume-page') as HTMLElement
    expect(switchedPage.querySelector('img[alt="avatar"]')).toBeNull()
    expect(switchedPage.querySelectorAll('[contenteditable="true"]').length).toBeGreaterThanOrEqual(26)
  })

  it('exports print-safe A4 HTML without editor chrome while keeping photo, demo URL, certs, and projects', async () => {
    const saveSpy = vi.spyOn(api, 'savePackageResumeDoc').mockResolvedValue({
      status: 'ok',
      package_id: 7,
      template_id: 'ats_plain_single',
      pdf_meta: { page_count: 1, scroll_height_px: 1115 },
    })
    const { onSavedPdf, onToast } = renderEditor()
    await screen.findByText('张示例')

    // Explicitly opt in to the optional photo before exporting.
    fireEvent.click(screen.getByRole('button', { name: /证件照：隐藏/ }))
    await waitFor(() => expect(screen.getByRole('button', { name: /证件照：显示/ })).toBeTruthy())

    fireEvent.click(screen.getByRole('button', { name: /保存并生成 PDF/ }))
    await waitFor(() => expect(saveSpy).toHaveBeenCalledTimes(1))

    const payload = saveSpy.mock.calls[0][1]
    expect(payload.doc.style.templateId).toBe('ats_plain_single')
    expect(payload.doc.style.showPhoto).toBe(true)

    const html = payload.rendered_html
    expect(html).toContain('@page { size: A4; margin: 0; }')
    expect(html).toContain('width: 210mm')
    expect(html).toContain('padding: 16mm')
    expect(html).toContain(DEMO_URL)
    expect(html).toContain('初级会计专业技术资格证书')
    expect(html).toContain('示例财经大学')
    expect(html).toContain('财务共享服务中心实训系统')
    expect(html).toContain(PHOTO_DATA_URL)
    expect(html).not.toContain('contenteditable')
    expect(html).not.toContain('data-editor-only')
    expect(html).not.toContain('新增经历')
    expect(html).not.toContain('保存并生成 PDF')

    expect(onSavedPdf).toHaveBeenCalledWith('ats_plain_single')
    expect(onToast).toHaveBeenCalledWith(expect.stringContaining('单页 A4 PDF'), 'ok')
  })
})
