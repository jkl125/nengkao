import type { Workspace } from '../composables/useWorkspace'

export type StudyTab = 'practice' | 'source' | 'assistant' | 'notes'
export type MapView = 'graph' | 'tree'

export interface PointLink {
  examId?: string
  courseId?: string
  materialId?: string
  nodeId?: string
  pageNo?: number
  tab?: StudyTab
  source?: string
  view?: MapView
  graphScale?: number
  graphPanX?: number
  graphPanY?: number
}

export interface MapSnapshot {
  examId?: string
  courseId?: string
  materialId?: string
  source?: string
  view: MapView
  search: string
  status: string
  materialKey: string
  selectedId: string | null
  graph?: { scale: number; panX: number; panY: number; material: string; inScope: boolean; focusId?: string; suggestions?: boolean }
}

const MAP_STATE_KEY = 'nengkao:map-state:v2'
const memoryStates = new Map<string, MapSnapshot>()

let sessionPromise: Promise<boolean> | null = null

export function ensureSession(): Promise<boolean> {
  if (!sessionPromise) {
    sessionPromise = fetch('/api/session', { method: 'POST', credentials: 'include' })
      .then((r) => {
        if (!r.ok) sessionPromise = null
        return r.ok
      })
      .catch(() => {
        sessionPromise = null
        return false
      })
  }
  return sessionPromise
}

/** 带一次会话恢复的请求：401 时先建立/恢复会话再重试，缓解冷启动会话竞争。 */
export async function apiFetch(input: RequestInfo | URL, init: RequestInit = {}): Promise<Response> {
  let r = await fetch(input, { credentials: 'include', ...init })
  if (r.status === 401) {
    await ensureSession()
    r = await fetch(input, { credentials: 'include', ...init })
  }
  return r
}

function stateKey(scope = 'guest') {
  return `${MAP_STATE_KEY}:${scope || 'guest'}`
}

function hashPath(): { path: string; params: URLSearchParams } {
  const raw = (typeof window === 'undefined' ? '' : window.location.hash || '').replace(/^#\/?/, '')
  const [path, query = ''] = raw.split('?')
  return { path: path.split('/')[0], params: new URLSearchParams(query) }
}

export function currentWorkspace(): Workspace {
  const { path } = hashPath()
  const valid: Workspace[] = ['today', 'materials', 'courses', 'practice', 'mock', 'account', 'map', 'study']
  return valid.includes(path as Workspace) ? (path as Workspace) : 'today'
}

export function readPointLink(): PointLink {
  const { params } = hashPath()
  const tab = params.get('tab') as StudyTab | null
  return {
    examId: params.get('examId') || undefined,
    courseId: params.get('courseId') || undefined,
    materialId: params.get('materialId') || undefined,
    nodeId: params.get('nodeId') || undefined,
    pageNo: params.get('pageNo') ? Number(params.get('pageNo')) : undefined,
    tab: tab === 'source' || tab === 'assistant' || tab === 'notes' ? tab : 'practice',
    source: params.get('source') || undefined,
    view: params.get('view') === 'tree' ? 'tree' : params.get('view') === 'graph' ? 'graph' : undefined,
    graphScale: params.get('graphScale') ? Number(params.get('graphScale')) : undefined,
    graphPanX: params.get('graphPanX') ? Number(params.get('graphPanX')) : undefined,
    graphPanY: params.get('graphPanY') ? Number(params.get('graphPanY')) : undefined,
  }
}

function buildHash(path: string, params: Record<string, string | number | undefined | null>): string {
  const q = new URLSearchParams()
  for (const [k, v] of Object.entries(params)) {
    if (v !== undefined && v !== null && String(v) !== '') q.set(k, String(v))
  }
  const query = q.toString()
  return `#/${path}${query ? '?' + query : ''}`
}

export function buildStudyHash(link: PointLink): string {
  return buildHash('study', {
    examId: link.examId,
    courseId: link.courseId,
    materialId: link.materialId,
    nodeId: link.nodeId,
    pageNo: link.pageNo,
    tab: link.tab || 'practice',
    source: link.source,
  })
}

export function buildMapHash(link: Partial<PointLink> = {}): string {
  return buildHash('map', {
    examId: link.examId,
    courseId: link.courseId,
    materialId: link.materialId,
    nodeId: link.nodeId,
    source: link.source,
    view: link.view,
    graphScale: link.graphScale,
    graphPanX: link.graphPanX,
    graphPanY: link.graphPanY,
  })
}

export function openStudy(link: PointLink) {
  if (typeof window === 'undefined') return
  window.location.hash = buildStudyHash(link)
  window.scrollTo({ top: 0 })
}

export function openMap(link: Partial<PointLink> = {}) {
  if (typeof window === 'undefined') return
  window.location.hash = buildMapHash(link)
  window.scrollTo({ top: 0 })
}

export function saveMapState(snapshot: MapSnapshot, scope = 'guest') {
  try {
    memoryStates.set(scope || 'guest', snapshot)
    sessionStorage.setItem(stateKey(scope), JSON.stringify(snapshot))
  } catch {
    /* ignore quota */
  }
}

export function readMapState(scope = 'guest'): MapSnapshot | null {
  const keyed = scope || 'guest'
  if (memoryStates.has(keyed)) return memoryStates.get(keyed) || null
  try {
    const raw = sessionStorage.getItem(stateKey(scope))
    return raw ? (JSON.parse(raw) as MapSnapshot) : null
  } catch {
    return null
  }
}