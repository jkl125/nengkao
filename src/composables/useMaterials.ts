import { ref } from 'vue'

export interface MapNodeVM {
  id: string
  title: string
  ability_goal: string
  page_no: number
  evidence_quote: string
  evidence_verified: boolean
  legacy_point_id: string | null
  is_new: boolean
  status: string
  evidence: string
  errorPattern?: string | null
  statusRule?: string | null
  streak?: number
  recent_correct?: number
  recent_total?: number
  last_practiced_at?: string | null
  distinct_questions?: number
  distinct_correct?: number
  independent_questions?: number
  independent_correct?: number
  assisted_correct_questions?: number
  hint_attempts?: number
  hint_correct?: number
  legacy_attempts?: number
  legacy_correct_questions?: number
  recovered_after_error?: boolean
  redo_attempts?: number
  redo_correct?: number
  last_outcome?: string | null
  history: any[]
  questions_count?: number
}
export interface MapEdgeVM {
  id: string
  from_node_id: string
  to_node_id: string
  fromTitle: string
  toTitle: string
  suggested: boolean
  confirmed: boolean
}
export interface PlanTaskVM {
  key: string
  title: string
  minutes: number
  nodeId?: string
  materialId?: string
  pointName: string
  basis: string
  action?: string
  available?: boolean
  note?: string | null
  reason?: string
  status?: string
  review?: boolean
  reviewEarly?: boolean
  reviewStatus?: string
  lastPracticedAt?: string | null
  nextReviewAt?: string | null
  reviewIntervalDays?: number
  reviewDue?: boolean | null
}
export interface PlanVM {
  fitted: PlanTaskVM[]
  deferred: PlanTaskVM[]
  review_scheduled?: PlanTaskVM[]
  exempted: { pointName: string; reason: string }[]
  total: number
  budget: number
  days?: number
  today?: string
  note?: string
  capacityNote?: string
  statusRule?: string
  scope?: string
  plan_scope?: string
  exam_total?: number
  exam_budget?: number
  material_note?: string
  fitted_count?: number
  deferred_count?: number
  scheduled_count?: number
  scope_task_count?: number
  groups?: any[]
  urgency?: {
    level: string
    label: string
    days: number
    budget: number
    remainingTasks: number
    remainingMinutes: number
    requiredDays: number
    note: string
  }
}
export interface ExamContextVM {
  exam: {
    id: string
    name: string
    description: string
    scope_titles: string[]
    courses: { id: string; name: string }[]
    settings: { exam_date: string | null; daily_minutes: number } | null
    in_exam: boolean
    days_left: number
    budget: number
  } | null
  budget: number
  days: number
  scope_titles: string[]
  course_ids: string[]
  in_exam: boolean
  applied: boolean
  plan_note: string
}
export interface ShareInfoVM {
  course_id: string | null
  status: string
  can_edit: boolean
  course_name: string | null
  submitter_label: string
  courses: { id: string; name: string }[]
  page_count?: number
  imported_pages?: number[]
  shared_pages?: number[] | null
  scope_known?: boolean
  source_note?: string
}
export interface QuestionVM {
  id: string
  stem: string
  options: string[]
  page_no: number
  evidence_quote: string
  node_id: string
  material_id: string
  source?: string
  model?: string | null
  created_at?: string | null
  page_text?: string | null
  answered: boolean
  selected_index?: number
  correct?: boolean
  correct_index?: number
  explanation?: string
  answered_at?: string | null
}
export interface MaterialState {
  material: {
    id: string
    filename: string
    page_count: number
    page_start?: number | null
    page_end?: number | null
    extraction_method: string
    is_real_ai: boolean
    is_current: boolean
    is_owner?: boolean
    share_status?: string
    course_id?: string | null
    course_name?: string | null
    source_available?: boolean
    source_saved_at?: string | null
    exam_enrolled_ids?: string[]
  }
  nodes: MapNodeVM[]
  edges: MapEdgeVM[]
  pages: { page_no: number; text: string }[]
  plan: PlanVM
  budget: number
  exam?: ExamContextVM
  share?: ShareInfoVM
  plan_note?: string
  extraction_method: string
  is_real_ai: boolean
  extraction_note: string | null
  model?: string | null
  reused?: boolean
  extraction_stats?: ExtractionStats | null
}

export interface ExtractionStats {
  model_total: number
  verified: number
  dropped: number
  dropped_items: any[]
  edge_total: number
  edges_kept: number
  dropped_edges: any[]
}

export interface ConfigStatus {
  maas: { base_url: boolean; api_key: boolean; model: boolean }
  mode: string
}

export interface MistakeVM {
  question_id: string
  material_id: string
  material_filename: string
  node_id: string
  node_title: string
  page_no: number
  evidence_quote: string
  course_id: string | null
  course_name: string | null
  stem: string
  options: string[]
  selected_index: number
  correct_index: number
  correct: boolean
  explanation: string
  attempt_count: number
  wrong_at: string | null
  node_status: string
  node_evidence: string
  resolved?: boolean
  resolved_at?: string | null
  resolved_selected_index?: number | null
}

export interface CitationVM {
  page_no: number
  quote: string
}

export interface AssistantMessageVM {
  id: string
  role: 'user' | 'assistant'
  mode?: 'ask' | 'hint' | 'explain'
  content: string
  citations: CitationVM[]
  detail?: any
  supported: boolean | null
  model?: string | null
  created_at: string | null
}

const state = ref<MaterialState | null>(null)
const materials = ref<any[]>([])
const loading = ref(false)
const error = ref('')
const config = ref<ConfigStatus | null>(null)

async function req(path: string, opts?: RequestInit): Promise<any> {
  const res = await fetch(path, { credentials: 'include', ...options(opts) })
  if (!res.ok) {
    let detail = 'HTTP ' + res.status
    try {
      const j = await res.json()
      if (j && j.detail) detail = j.detail
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  return res.json()
}

function options(opts?: RequestInit): RequestInit {
  const o: RequestInit = { ...opts }
  if (opts && opts.body && typeof opts.body === 'string') {
    o.headers = { 'Content-Type': 'application/json' }
  }
  return o
}

async function uploadMaterialSource(id: string, file: File): Promise<any> {
  const fd = new FormData()
  fd.append('file', file)
  const res = await fetch(`/api/materials/${id}/source`, {
    method: 'POST',
    credentials: 'include',
    body: fd
  })
  if (!res.ok) {
    let detail = '重新上传原件失败'
    try {
      const j = await res.json()
      if (j && j.detail) detail = j.detail
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  const data = await res.json()
  if (data.state) state.value = data.state
  await loadList()
  window.dispatchEvent(new Event('nengkao:data-changed'))
  return data
}

async function loadList() {
  try {
    const data = await req('/api/materials')
    materials.value = data.materials
  } catch {
    /* ignore listing errors */
  }
}

async function loadConfig() {
  try {
    config.value = await req('/api/config')
  } catch {
    /* ignore config errors */
  }
}

async function loadState(id: string) {
  try {
    state.value = await req(`/api/materials/${id}/state`)
    error.value = ''
  } catch (e: any) {
    error.value = e?.message || '加载失败'
  }
}

async function upload(
  file: File,
  mode: string = 'auto',
  startPage?: number | null,
  endPage?: number | null
) {
  loading.value = true
  error.value = ''
  try {
    const fd = new FormData()
    fd.append('file', file)
    fd.append('mode', mode)
    if (startPage) fd.append('start_page', String(startPage))
    if (endPage) fd.append('end_page', String(endPage))
    const res = await fetch('/api/materials/upload', {
      method: 'POST',
      credentials: 'include',
      body: fd
    })
    if (!res.ok) {
      let detail = '导入失败'
      try {
        const j = await res.json()
        if (j && j.detail) detail = j.detail
      } catch {
        /* ignore */
      }
      error.value = detail
      return null
    }
    state.value = await res.json()
    await loadList()
    window.dispatchEvent(new Event('nengkao:data-changed'))
    return state.value
  } catch {
    error.value = '导入失败，请重试。'
    return null
  } finally {
    loading.value = false
  }
}

async function activate(id: string) {
  try {
    state.value = await req(`/api/materials/${id}/activate`, { method: 'POST' })
    error.value = ''
    await loadList()
  } catch (e: any) {
    error.value = e?.message || '切换失败'
  }
}

async function confirmEdge(id: string, confirmed: boolean) {
  try {
    state.value = await req(`/api/map-edges/${id}/confirm`, {
      method: 'POST',
      body: JSON.stringify({ confirmed })
    })
  } catch (e: any) {
    error.value = e?.message || '更新失败'
  }
}

async function deleteEdge(id: string) {
  try {
    state.value = await req(`/api/map-edges/${id}`, { method: 'DELETE' })
  } catch (e: any) {
    error.value = e?.message || '删除失败'
  }
}

async function shareMaterial(mid: string, courseId: string | null, action: string) {
  const data = await req(`/api/materials/${mid}/share`, {
    method: 'POST',
    body: JSON.stringify({ course_id: courseId, action })
  })
  state.value = data
  return data
}

async function setMaterialExam(mid: string, examId: string, enroll: boolean): Promise<any> {
  const data = enroll
    ? await req(`/api/materials/${mid}/exam`, {
        method: 'POST',
        body: JSON.stringify({ exam_id: examId })
      })
    : await req(`/api/materials/${mid}/exam/${examId}`, { method: 'DELETE' })
  state.value = data
  await loadList()
  window.dispatchEvent(new Event('nengkao:data-changed'))
  return data
}

async function generateQuestion(mid: string, nid: string): Promise<{ question: QuestionVM; state: MaterialState }> {
  return req(`/api/materials/${mid}/nodes/${nid}/questions`, { method: 'POST' })
}

async function listQuestions(mid: string, nid: string): Promise<QuestionVM[]> {
  const data = await req(`/api/materials/${mid}/nodes/${nid}/questions`)
  return data.questions || []
}

async function answerQuestion(
  qid: string,
  selectedIndex: number,
  submissionId?: string,
  flags?: { hintUsed?: boolean; explanationSeen?: boolean; isRedo?: boolean }
): Promise<any> {
  const body: Record<string, any> = { selectedIndex, submissionId }
  if (flags?.hintUsed) body.hint_used = true
  if (flags?.explanationSeen) body.explanation_seen = true
  if (flags?.isRedo) body.is_redo = true
  const data = await req(`/api/questions/${qid}/answer`, {
    method: 'POST',
    body: JSON.stringify(body)
  })
  window.dispatchEvent(new Event('nengkao:data-changed'))
  return data
}

async function listMistakes(): Promise<{
  mistakes: MistakeVM[]
  resolved: MistakeVM[]
  total: number
  resolved_total: number
}> {
  return req('/api/mistakes')
}

async function listAssistant(mid: string, nid: string): Promise<AssistantMessageVM[]> {
  const data = await req(`/api/materials/${mid}/nodes/${nid}/assistant`)
  return data.messages || []
}

async function askAssistant(
  mid: string,
  nid: string,
  question: string,
  mode: 'ask' | 'hint' | 'explain' = 'ask',
  hintLevel = 1,
  questionId?: string | null
): Promise<{
  answer: any
  mode: string
  messages: AssistantMessageVM[]
}> {
  const data = await req(`/api/materials/${mid}/nodes/${nid}/assistant`, {
    method: 'POST',
    body: JSON.stringify({ question, mode, hint_level: hintLevel, question_id: questionId || null })
  })
  window.dispatchEvent(new Event('nengkao:data-changed'))
  return data
}

async function ensureSession() {
  try {
    await fetch('/api/session', { method: 'POST', credentials: 'include' })
  } catch {
    /* ignore */
  }
}

async function init() {
  await ensureSession()
  await loadList()
  await loadConfig()
  if (!state.value && materials.value.length > 0) {
    const cur = materials.value.find((m) => m.is_current) || materials.value[0]
    await loadState(cur.id)
  }
}

init()

if (typeof window !== 'undefined') {
  window.addEventListener('nengkao:auth-changed', () => {
    state.value = null
    materials.value = []
    error.value = ''
  })
}

export function useMaterials() {
  return {
    state,
    materials,
    loading,
    error,
    config,
    upload,
    activate,
    confirmEdge,
    deleteEdge,
    shareMaterial,
    setMaterialExam,
    generateQuestion,
    listQuestions,
    answerQuestion,
    listMistakes,
    listAssistant,
    askAssistant,
    uploadMaterialSource,
    loadList,
    loadState,
    loadConfig,
    init
  }
}