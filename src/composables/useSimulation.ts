import { ref } from 'vue'
import { SimulationCreationIntent } from '../logic/simulationCreationIntent'

export type SimStatus = 'preparing' | 'ready' | 'draft' | 'submitted'

export interface SimSummary {
  id: string
  title: string
  status: SimStatus
  exam_id: string | null
  course_id: string | null
  target_count: number
  question_count: number
  missing_count: number
  duration_minutes: number
  created_at: string | null
  deadline_at: string | null
  score: number | null
}

export interface SimItem {
  id: string
  position: number
  question_id: string
  stem: string
  options: string[]
  material_id: string
  node_id: string
  node_title: string
  material_filename: string
  page_no: number
  evidence_quote: string
  selected_index: number | null
  answered: boolean
  correct_index?: number
  correct?: boolean | null
  explanation?: string
}

export interface SimPaper {
  id: string
  title: string
  status: SimStatus
  exam_id: string | null
  course_id: string | null
  scope_titles: string[]
  question_count: number
  target_count: number
  missing_count: number
  duration_minutes: number
  created_at: string | null
  started_at: string | null
  deadline_at: string | null
  submitted_at: string | null
  remaining_seconds: number
  server_now: string
  can_answer: boolean
  can_start: boolean
  items: SimItem[]
  score?: number
  correct_count?: number
  wrong_count?: number
  unanswered_count?: number
}

export interface SimPreviewNode {
  node_id: string
  node_title: string
  material_id: string
  material_filename: string
  page_no: number
  available_questions: number
}
export interface SimPreview {
  source_name: string
  target_count: number
  available_count: number
  missing_count: number
  scope_titles: string[]
  materials_count: number
  nodes: SimPreviewNode[]
}

export interface SimFillResult {
  generating: boolean
  added: number
  failed: { node_id: string; node_title: string; reason: string }[]
  paper: SimPaper
}

export interface SourceExam {
  id: string
  name: string
  courses: { id: string; name: string }[]
}
export interface SourceCourse {
  id: string
  name: string
}

export interface SimCreateBody {
  request_id?: string
  exam_id?: string | null
  course_id?: string | null
  scope_titles?: string[]
  question_count: number
  duration_minutes: number
  title?: string
}

class SimulationRequestError extends Error {
  constructor(message: string, readonly status: number) { super(message) }
}

async function req(path: string, opts?: RequestInit): Promise<any> {
  const res = await fetch(path, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    ...opts
  })
  if (!res.ok) {
    let detailText = 'HTTP ' + res.status
    try {
      const j = await res.json()
      if (j && j.detail) detailText = j.detail
    } catch {
      /* ignore */
    }
    throw new SimulationRequestError(detailText, res.status)
  }
  if (res.status === 204) return null
  return res.json()
}

const simulations = ref<SimSummary[]>([])
const exams = ref<SourceExam[]>([])
const courses = ref<SourceCourse[]>([])
const current = ref<SimPaper | null>(null)
const loading = ref(false)
const creating = ref(false)
const opening = ref(false)
const saving = ref(false)
const submitting = ref(false)
const previewing = ref(false)
const filling = ref(false)
const starting = ref(false)
const previewData = ref<SimPreview | null>(null)
const error = ref('')

let authGeneration = 0
let createJob: Promise<SimPaper> | undefined
let createSignature = ''
let intentStorage: Storage | undefined
try { if (typeof window !== 'undefined') intentStorage = window.sessionStorage } catch { /* Optional UI storage. */ }
const creationIntent = new SimulationCreationIntent(intentStorage)
function creationSignature(body: SimCreateBody): string {
  return JSON.stringify({ exam_id: body.exam_id || null, course_id: body.course_id || null,
    scope_titles: [...new Set(body.scope_titles || [])].filter(Boolean).sort(), question_count: body.question_count,
    duration_minutes: body.duration_minutes, title: body.title ?? '模拟考试' })
}


async function ensureSession() {
  try {
    await fetch('/api/session', { method: 'POST', credentials: 'include' })
  } catch {
    /* ignore */
  }
}

async function loadSources() {
  try {
    await ensureSession()
    const [examData, courseData] = await Promise.all([req('/api/exams'), req('/api/courses')])
    exams.value = examData.exams || []
    courses.value = courseData.courses || []
  } catch (e: any) {
    error.value = e?.message || '加载考试/课程失败'
  }
}

async function loadList() {
  const gen = authGeneration
  loading.value = true
  error.value = ''
  try {
    const data = await req('/api/simulations')
    if (gen !== authGeneration) return
    simulations.value = data.simulations || []
  } catch (e: any) {
    if (gen === authGeneration) error.value = e?.message || '加载模拟考试失败'
  } finally {
    if (gen === authGeneration) loading.value = false
  }
}

async function preview(body: SimCreateBody) {
  previewing.value = true
  error.value = ''
  try {
    previewData.value = await req('/api/simulations/preview', {
      method: 'POST',
      body: JSON.stringify(body)
    })
    return previewData.value
  } catch (e: any) {
    error.value = e?.message || '获取可用题量失败'
    throw e
  } finally {
    previewing.value = false
  }
}

async function create(body: SimCreateBody): Promise<SimPaper> {
  const signature = creationSignature(body)
  if (createJob) {
    if (signature === createSignature) return createJob
    throw new Error('正在准备上一份试卷，请稍候再修改配置。')
  }
  const gen = authGeneration
  const requestId = creationIntent.begin(signature)
  creating.value = true
  createSignature = signature
  error.value = ''
  const task = (async () => {
    try {
      const paper: SimPaper = await req('/api/simulations', {
        method: 'POST', body: JSON.stringify({ ...body, request_id: requestId })
      })
      if (gen !== authGeneration) throw new Error('账号已切换，请在当前账号重新打开模拟考试。')
      creationIntent.complete(requestId)
      current.value = paper
      await loadList()
      if (gen === authGeneration) window.dispatchEvent(new Event('nengkao:data-changed'))
      return paper
    } catch (e: any) {
      if (gen === authGeneration) {
        if (e instanceof SimulationRequestError && e.status >= 400 && e.status < 500) creationIntent.complete(requestId)
        error.value = e?.message || '创建模拟考试失败'
      }
      throw e
    }
  })()
  createJob = task
  try { return await task }
  finally { if (createJob === task) { createJob = undefined; creating.value = false } }
}

async function fill(pid: string, maxNew = 1): Promise<SimFillResult> {
  filling.value = true
  error.value = ''
  try {
    const data: SimFillResult = await req(`/api/simulations/${pid}/fill`, {
      method: 'POST',
      body: JSON.stringify({ max_new: maxNew })
    })
    if (data.paper) current.value = data.paper
    return data
  } catch (e: any) {
    error.value = e?.message || '生成题目失败'
    throw e
  } finally {
    filling.value = false
  }
}

async function startPaper(pid: string) {
  starting.value = true
  error.value = ''
  try {
    const paper: SimPaper = await req(`/api/simulations/${pid}/start`, { method: 'POST' })
    current.value = paper
    await loadList()
    return paper
  } catch (e: any) {
    error.value = e?.message || '开始考试失败'
    throw e
  } finally {
    starting.value = false
  }
}

async function discard(pid: string) {
  error.value = ''
  try {
    await req(`/api/simulations/${pid}`, { method: 'DELETE' })
    if (current.value?.id === pid) current.value = null
    await loadList()
  } catch (e: any) {
    error.value = e?.message || '放弃模拟卷失败'
    throw e
  }
}

async function open(id: string): Promise<SimPaper> {
  opening.value = true
  error.value = ''
  try {
    const paper: SimPaper = await req(`/api/simulations/${id}`)
    current.value = paper
    return paper
  } catch (e: any) {
    error.value = e?.message || '打开模拟考试失败'
    throw e
  } finally {
    opening.value = false
  }
}

async function answer(itemId: string, selectedIndex: number) {
  if (!current.value) return
  saving.value = true
  error.value = ''
  try {
    const data = await req(`/api/simulations/${current.value.id}/answers`, {
      method: 'POST',
      body: JSON.stringify({ item_id: itemId, selected_index: selectedIndex })
    })
    current.value = data.paper
    return data
  } catch (e: any) {
    error.value = e?.message || '保存作答失败'
    throw e
  } finally {
    saving.value = false
  }
}

async function submit() {
  if (!current.value) return
  submitting.value = true
  error.value = ''
  try {
    current.value = await req(`/api/simulations/${current.value.id}/submit`, { method: 'POST' })
    await loadList()
    window.dispatchEvent(new Event('nengkao:data-changed'))
    return current.value
  } catch (e: any) {
    error.value = e?.message || '交卷失败'
    throw e
  } finally {
    submitting.value = false
  }
}

function clearCurrent() {
  current.value = null
  previewData.value = null
  error.value = ''
}

if (typeof window !== 'undefined') {
  window.addEventListener('nengkao:auth-changed', () => {
    authGeneration++
    creationIntent.clear()
    createJob = undefined
    creating.value = false
    loading.value = false
    simulations.value = []
    current.value = null
    previewData.value = null
    error.value = ''
  })
}

export function useSimulation() {
  return {
    simulations,
    exams,
    courses,
    current,
    loading,
    creating,
    opening,
    saving,
    submitting,
    previewing,
    filling,
    starting,
    previewData,
    error,
    loadSources,
    loadList,
    preview,
    create,
    fill,
    startPaper,
    discard,
    open,
    answer,
    submit,
    clearCurrent
  }
}