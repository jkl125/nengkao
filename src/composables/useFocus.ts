import { ref, getCurrentScope, onScopeDispose } from 'vue'

export interface FocusCategoryVM {
  id: string
  name: string
  color: string
  sort: number
  archived: boolean
  task_count: number
}
export interface FocusTaskVM {
  id: string
  title: string
  category_id: string | null
  category_name: string
  category_color: string
  target_minutes: number
  exam_id: string | null
  material_id: string | null
  node_id: string | null
  status: string
  today_seconds: number
  total_seconds: number
  created_at?: string
}
export interface FocusSessionVM {
  id: string
  task_id: string | null
  task_title: string
  category_id: string | null
  category_name: string
  category_color: string
  mode: string
  target_seconds: number
  started_at: string
  finished_at?: string | null
  status: string
  actual_seconds: number
  /** 该会话在所选周内实际计入的秒数；旧接口缺失时不得用 actual_seconds 冒充。 */
  period_seconds?: number
  remaining_seconds: number
  paused: boolean
  server_now: string
}
export interface FocusCurrentVM {
  active: FocusSessionVM | null
  last_finished: FocusSessionVM | null
  server_now: string
}
export interface FocusStatsVM {
  timezone: string
  week_start: string
  today_seconds: number
  week_seconds: number
  today_sessions: number
  week_sessions: number
  planned_minutes: number
  categories: { name: string; color: string; seconds: number; sessions: number }[]
  days: { date: string; seconds: number; sessions: number }[]
  sessions: FocusSessionVM[]
  tasks: { active: number; completed: number; archived: number }
  note: string
  /** 以下为统计契约增量字段；旧接口可能缺失。 */
  today_date?: string
  week_end?: string
  as_of?: string
}
export interface CountdownExamVM {
  id: string
  name: string
  exam_date: string | null
  days: number | null
  status: string
  current: boolean
}

let authEpoch = 0
const resetters = new Set<() => void>()
window.addEventListener('nengkao:auth-changed', () => {
  authEpoch += 1
  for (const reset of resetters) reset()
})

async function api<T>(path: string, opts: RequestInit = {}, retried = false): Promise<T> {
  const epoch = authEpoch
  const res = await fetch(path, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    ...opts
  })
  const text = await res.text()
  if (epoch !== authEpoch) throw new Error('账号已切换，请重新操作')
  let data: any = {}
  try { data = text ? JSON.parse(text) : {} } catch { data = { detail: text } }
  if (!res.ok) {
    if (!retried && (!opts.method || opts.method === 'GET') && res.status === 401 && data?.detail === 'no valid session') {
      await fetch('/api/session', { method: 'POST', credentials: 'include' })
      if (epoch !== authEpoch) throw new Error('账号已切换，请重新操作')
      return api<T>(path, opts, true)
    }
    throw new Error(data?.detail || `HTTP ${res.status}`)
  }
  return data as T
}

export function useFocus() {
  const categories = ref<FocusCategoryVM[]>([])
  const tasks = ref<FocusTaskVM[]>([])
  const current = ref<FocusCurrentVM | null>(null)
  const stats = ref<FocusStatsVM | null>(null)
  const countdowns = ref<CountdownExamVM[]>([])
  const loading = ref(false)
  const error = ref('')
  const reads = { categories: 0, tasks: 0, current: 0, stats: 0, countdowns: 0 }
  const reset = () => {
    for (const key of Object.keys(reads) as (keyof typeof reads)[]) reads[key] += 1
    categories.value = []; tasks.value = []; current.value = null
    stats.value = null; countdowns.value = []; loading.value = false; error.value = ''
  }
  resetters.add(reset)
  if (getCurrentScope()) onScopeDispose(() => resetters.delete(reset))

  async function loadCategories() {
    const seq = ++reads.categories
    const data = await api<{ categories: FocusCategoryVM[] }>('/api/focus/categories')
    if (seq === reads.categories) categories.value = data.categories
  }
  async function createCategory(name: string, color: string) {
    const c = await api<FocusCategoryVM>('/api/focus/categories', { method: 'POST', body: JSON.stringify({ name, color }) })
    await loadCategories()
    return c
  }
  async function updateCategory(id: string, payload: Partial<FocusCategoryVM>) {
    const c = await api<FocusCategoryVM>(`/api/focus/categories/${id}`, { method: 'PATCH', body: JSON.stringify(payload) })
    await loadCategories()
    return c
  }
  async function loadTasks(status = '') {
    const q = status ? `?status=${status}` : ''
    const seq = ++reads.tasks
    const data = await api<{ tasks: FocusTaskVM[] }>(`/api/focus/tasks${q}`)
    if (seq === reads.tasks) tasks.value = data.tasks
  }
  async function createTask(payload: { title: string; categoryId?: string; targetMinutes?: number; examId?: string; materialId?: string; nodeId?: string }) {
    const t = await api<FocusTaskVM>('/api/focus/tasks', {
      method: 'POST',
      body: JSON.stringify({
        title: payload.title,
        category_id: payload.categoryId || null,
        target_minutes: payload.targetMinutes || 25,
        exam_id: payload.examId || null,
        material_id: payload.materialId || null,
        node_id: payload.nodeId || null
      })
    })
    await loadTasks()
    return t
  }
  async function updateTask(id: string, payload: Record<string, any>) {
    const t = await api<FocusTaskVM>(`/api/focus/tasks/${id}`, { method: 'PATCH', body: JSON.stringify(payload) })
    await loadTasks()
    return t
  }
  async function loadCurrent() {
    const seq = ++reads.current
    const data = await api<FocusCurrentVM>('/api/focus/current')
    if (seq !== reads.current) return undefined
    current.value = data
    return data
  }
  async function startFocus(payload: { taskId?: string; categoryId?: string; mode?: string; targetMinutes?: number }) {
    const data = await api<{ created: boolean; session: FocusSessionVM }>('/api/focus/start', {
      method: 'POST',
      body: JSON.stringify({
        task_id: payload.taskId || null,
        category_id: payload.categoryId || null,
        mode: payload.mode || 'countdown',
        target_minutes: payload.targetMinutes || 25
      })
    })
    await loadCurrent()
    return data
  }
  async function pauseFocus(sessionId: string) { await api('/api/focus/pause', { method: 'POST', body: JSON.stringify({ focus_session_id: sessionId }) }); await loadCurrent() }
  async function resumeFocus(sessionId: string) { await api('/api/focus/resume', { method: 'POST', body: JSON.stringify({ focus_session_id: sessionId }) }); await loadCurrent() }
  async function finishFocus(sessionId: string) {
    const data = await api<{ already_finished: boolean; session: FocusSessionVM }>('/api/focus/finish', {
      method: 'POST',
      body: JSON.stringify({ focus_session_id: sessionId })
    })
    await loadCurrent()
    return data
  }
  async function loadStats(weekStart = '') {
    const q = weekStart ? `?week_start=${weekStart}` : ''
    const seq = ++reads.stats
    const data = await api<FocusStatsVM>(`/api/focus/stats${q}`)
    if (seq === reads.stats) stats.value = data
    return data
  }
  async function loadCountdowns() {
    const seq = ++reads.countdowns
    const data = await api<{ exams: CountdownExamVM[] }>('/api/exams/countdowns')
    if (seq === reads.countdowns) countdowns.value = data.exams
    return countdowns.value
  }
  return {
    categories, tasks, current, stats, countdowns, loading, error,
    loadCategories, createCategory, updateCategory, loadTasks, createTask, updateTask,
    loadCurrent, startFocus, pauseFocus, resumeFocus, finishFocus, loadStats, loadCountdowns
  }
}