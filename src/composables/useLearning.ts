import { ref } from 'vue'

export interface LearningNode {
  node_id: string
  node_title: string
  material_id: string
  material_filename: string
  page_no: number
}
export interface LearningStats {
  attempts: number
  questions: number
  independent_attempts: number
  independent_questions: number
  independent_correct: number
  hint_attempts: number
  hint_correct: number
  redo_attempts: number
  redo_correct: number
  legacy_attempts: number
  legacy_correct: number
  wrong: number
  resolved: number
  nodes?: LearningNode[]
}
export interface LearningRecords {
  timezone: string
  today: LearningStats
  days: ({ date: string } & LearningStats)[]
  note: string
  /** 以下为统计契约增量字段；旧接口可能缺失，页面按缺失显式处理，不猜。 */
  today_date?: string
  range_start?: string
  range_end?: string
  as_of?: string
  period?: LearningStats
  summary_state?: 'none' | 'open' | 'ended'
  latest_summary?: EndSummary | null
}
export interface EndSummaryTask {
  pointName?: string
  title?: string
  minutes?: number
  reason?: string
  nodeId?: string
  materialId?: string
}
export interface EndSummary {
  window_id?: string | null
  started_at?: string | null
  ended_at?: string | null
  period?: LearningStats
  today?: LearningStats
  planned_minutes?: number
  next_tasks?: EndSummaryTask[]
  note?: string
  summary_state?: 'none' | 'open' | 'ended'
  snapshot_available?: boolean
  already_ended?: boolean
}
export interface NoteVM {
  id: string
  material_id: string
  node_id: string
  material_filename: string
  node_title: string
  page_no: number
  quote: string
  body: string
  kind: string
  ref_type: string
  created_at?: string
  updated_at?: string
  source_available?: boolean
  source_warning?: string
}
export interface CompanionFeedVM {
  type?: string
  dedupe_key?: string
  meta?: Record<string, any>
  created_at?: string
  fed_at?: string
  fed_date?: string
  node_id?: string
  material_id?: string
  exam_id?: string
  title?: string
  material_filename?: string
  page_no?: number
  evidence_quote?: string
  source_available?: boolean
  note?: string
}

export interface CompanionVM {
  nickname: string
  appearance: Record<string, any>
  prefs: Record<string, any>
  quiet: boolean
  hidden: boolean
  milestones: { type: string; dedupe_key: string; meta: any; created_at?: string }[]
  feeds?: CompanionFeedVM[]
  fed_today_count?: number
  note: string
}

export interface CompanionKnowledgeItem {
  node_id: string
  material_id: string
  title: string
  page_no: number
  evidence_quote: string
  material_filename: string
  evidence_verified: boolean
  fed_today: boolean
}

export interface CompanionKnowledgeVM {
  exam_id: string
  items: CompanionKnowledgeItem[]
  fed_today_count: number
  note: string
}

export interface CompanionFeedResultVM {
  created: boolean
  item: CompanionKnowledgeItem
  fed_today_count: number
  note: string
}

async function api<T>(path: string, opts: RequestInit = {}): Promise<T> {
  const res = await fetch(path, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    ...opts
  })
  const text = await res.text()
  let data: any = {}
  try {
    data = text ? JSON.parse(text) : {}
  } catch {
    data = { detail: text }
  }
  if (!res.ok) throw new Error(data?.detail || `HTTP ${res.status}`)
  return data as T
}

const records = ref<LearningRecords | null>(null)
const endSummary = ref<EndSummary | null>(null)
const notes = ref<NoteVM[]>([])
const companion = ref<CompanionVM | null>(null)
const loading = ref(false)
const error = ref('')
let authToken = 0
// 同身份下仍可能有多次读取重叠：旧 GET 不能在结束 POST 或更新 GET 之后写入。
let recordsSeq = 0
let endSummarySeq = 0
function invalidateSummaryReads() {
  recordsSeq += 1
  endSummarySeq += 1
  loading.value = false
}
if (typeof window !== 'undefined') {
  window.addEventListener('nengkao:auth-changed', () => {
    authToken += 1
    invalidateSummaryReads()
    records.value = null
    endSummary.value = null
    notes.value = []
    companion.value = null
    sessionStorage.removeItem('nengkao:study-session-start')
  })
}

export function useLearning() {
  async function loadRecords(days = 7) {
    const token = authToken
    const seq = ++recordsSeq
    endSummarySeq += 1
    loading.value = true
    error.value = ''
    try {
      const data = await api<LearningRecords>(`/api/learning/records?days=${days}`)
      if (token !== authToken || seq !== recordsSeq) return
      records.value = data
      endSummarySeq += 1
      // 固定契约：records.latest_summary 是页面重进/刷新后的小结来源。
      // 旧接口没有该字段时，静默读取既有 end-summary；409「还没有窗口」不是业务故障。
      if (data.latest_summary !== undefined) {
        endSummary.value = data.latest_summary
      } else if (data.summary_state === 'none') {
        endSummary.value = null
      } else if (data.summary_state === undefined) {
        void loadEndSummary(true)
      }
    } catch (e: any) {
      if (token === authToken && seq === recordsSeq) error.value = e?.message || '加载学习记录失败'
    } finally {
      // 只有最新读取能解除 loading，避免旧请求提前结束加载态。
      if (token === authToken && seq === recordsSeq) loading.value = false
    }
  }
  async function loadEndSummary(silent = true) {
    const token = authToken
    const seq = ++endSummarySeq
    try {
      const data = await api<EndSummary>('/api/learning/end-summary')
      if (token !== authToken || seq !== endSummarySeq) return null
      endSummary.value = data
      return endSummary.value
    } catch (e: any) {
      if (token !== authToken || seq !== endSummarySeq) return null
      const message = e?.message || '加载结束小结失败'
      if (/还没有学习窗口|当前没有进行中|409/.test(message)) {
        endSummary.value = null
        return null
      }
      if (!silent) error.value = message
      return null
    }
  }
  async function startStudySession() {
    const token = authToken
    try {
      const data = await api<any>('/api/learning/session/start', { method: 'POST' })
      if (token !== authToken) return null
      // 新窗口开始后，先前发出的 records/小结读取代表旧状态，作废。
      invalidateSummaryReads()
      return data
    } catch {
      return null
    }
  }
  async function endStudy() {
    const token = authToken
    // 结束请求一旦发出，进行中的旧读取就不能再回写 open 状态。
    invalidateSummaryReads()
    try {
      const data = await api<any>('/api/learning/session/end', { method: 'POST' })
      if (token !== authToken) throw new Error('身份已切换，已忽略旧的学习结束结果')
      // A GET issued while this POST was in flight may still describe the open window.
      invalidateSummaryReads()
      endSummary.value = data
      if (records.value) {
        records.value = { ...records.value, summary_state: 'ended', latest_summary: data }
      }
      return data
    } catch (e: any) {
      if (token === authToken) error.value = e?.message || '结束本次学习失败'
      throw e
    }
  }
  async function searchNotes(q = '', kind = '') {
    loading.value = true
    error.value = ''
    try {
      const params = new URLSearchParams()
      if (q.trim()) params.set('q', q.trim())
      if (kind) params.set('kind', kind)
      const token = authToken
      const data = await api<{ notes: NoteVM[] }>(`/api/notes?${params.toString()}`)
      if (token !== authToken) return
      notes.value = data.notes
    } catch (e: any) {
      error.value = e?.message || '搜索笔记失败'
    } finally {
      loading.value = false
    }
  }
  async function contextNotes(materialId: string, nodeId: string) {
    const data = await api<{ notes: NoteVM[] }>(
      `/api/notes/context?materialId=${encodeURIComponent(materialId)}&nodeId=${encodeURIComponent(nodeId)}`
    )
    return data.notes
  }
  async function createNote(payload: {
    materialId: string
    nodeId: string
    pageNo: number
    quote?: string
    body?: string
    kind?: 'note' | 'favorite'
    refType?: string
  }) {
    const data = await api<any>('/api/notes', {
      method: 'POST',
      body: JSON.stringify({
        material_id: payload.materialId,
        node_id: payload.nodeId,
        page_no: payload.pageNo,
        quote: payload.quote || '',
        body: payload.body || '',
        kind: payload.kind || 'note',
        ref_type: payload.refType || 'node'
      })
    })
    if (payload.kind !== 'favorite') {
      window.dispatchEvent(new CustomEvent('nengkao:note-created', { detail: { materialId: payload.materialId, nodeId: payload.nodeId } }))
    }
    return data
  }
  async function updateNote(id: string, payload: { body?: string; quote?: string; pageNo?: number }) {
    return api<any>(`/api/notes/${id}`, {
      method: 'PATCH',
      body: JSON.stringify({ body: payload.body, quote: payload.quote, page_no: payload.pageNo })
    })
  }
  async function deleteNote(id: string) {
    return api<any>(`/api/notes/${id}`, { method: 'DELETE' })
  }
  async function loadCompanion() {
    const token = authToken
    try {
      const data = await api<CompanionVM>('/api/companion')
      if (token !== authToken) return null
      companion.value = data
      return companion.value
    } catch (e: any) {
      error.value = e?.message || '加载小考设置失败'
      return null
    }
  }
  async function saveCompanion(payload: Partial<CompanionVM>) {
    const token = authToken
    const data = await api<CompanionVM>('/api/companion', {
      method: 'PUT',
      body: JSON.stringify({
        nickname: payload.nickname,
        appearance: payload.appearance,
        prefs: payload.prefs,
        quiet: payload.quiet,
        hidden: payload.hidden
      })
    })
    if (token !== authToken) throw new Error('身份已切换，已忽略旧的伙伴设置结果')
    companion.value = data
    return data
  }
  async function loadCompanionKnowledge(examId: string) {
    const token = authToken
    const data = await api<CompanionKnowledgeVM>(
      `/api/companion/knowledge?exam_id=${encodeURIComponent(examId)}`
    )
    if (token !== authToken) throw new Error('身份已切换，已忽略旧的知识气泡结果')
    return data
  }
  async function feedCompanionKnowledge(examId: string, nodeId: string) {
    const token = authToken
    const data = await api<CompanionFeedResultVM>('/api/companion/feed', {
      method: 'POST',
      body: JSON.stringify({ exam_id: examId, node_id: nodeId })
    })
    if (token !== authToken) throw new Error('身份已切换，已忽略旧的投喂结果')
    return data
  }
  async function recordEvent(type: string, dedupeKey: string, meta: Record<string, any> = {}) {
    return await api<any>('/api/companion/events', {
      method: 'POST',
      body: JSON.stringify({ type, dedupe_key: dedupeKey, meta })
    })
  }
  return {
    records,
    endSummary,
    notes,
    companion,
    loading,
    error,
    loadRecords,
    loadEndSummary,
    startStudySession,
    endStudy,
    searchNotes,
    contextNotes,
    createNote,
    updateNote,
    deleteNote,
    loadCompanion,
    saveCompanion,
    loadCompanionKnowledge,
    feedCompanionKnowledge,
    recordEvent
  }
}