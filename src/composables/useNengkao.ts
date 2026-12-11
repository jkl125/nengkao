import { computed, reactive, ref } from 'vue'
import type { AppState, NodeState, PointId } from '../types'
import type { PlanResult } from '../logic/planEngine'

const blank = (): NodeState => ({ status: 'untested', evidence: '尚未作答相关题目' })

const state = reactive<AppState>({
  nodes: {
    'read-coords': blank(),
    slope: blank(),
    intercept: blank(),
    'two-point-form': blank()
  },
  logs: [],
  budget: 15
})

const serverPlan = ref<PlanResult | null>(null)
const serverRecommendation = ref('')
const ready = ref(false)
const saving = ref(false)
const saveError = ref('')

function uuid(): string {
  try {
    return crypto.randomUUID()
  } catch {
    return 'sub-' + Date.now() + '-' + Math.random().toString(16).slice(2)
  }
}

function applyState(payload: any) {
  state.nodes = payload.nodes
  state.logs = payload.logs
  state.budget = payload.budget
  serverPlan.value = payload.plan
  serverRecommendation.value = payload.recommendation
}

async function req(path: string, opts?: RequestInit): Promise<any> {
  const res = await fetch(path, {
    credentials: 'include',
    headers: { 'Content-Type': 'application/json' },
    ...opts
  })
  if (!res.ok) throw new Error('HTTP ' + res.status)
  return res.json()
}

async function initSession() {
  try {
    const data = await req('/api/session', { method: 'POST' })
    applyState(data)
    ready.value = true
    saveError.value = ''
  } catch {
    saveError.value = '无法连接后端，未保存。可点“重试”。'
  }
}

const QUESTION_BY_POINT: Record<PointId, string> = {
  'read-coords': 'ex-read-coords',
  slope: 'ex-slope',
  intercept: 'ex-intercept',
  'two-point-form': 'ex-two-point-form'
}

async function postAttempt(
  questionId: string,
  step: string,
  rawAnswer: string,
  usedHint: boolean
): Promise<any | null> {
  saving.value = true
  try {
    const data = await req('/api/attempts', {
      method: 'POST',
      body: JSON.stringify({ questionId, step, rawAnswer, usedHint, submissionId: uuid() })
    })
    if (!data || data.saved !== true) throw new Error('not saved')
    applyState(data.state)
    window.dispatchEvent(new Event('nengkao:data-changed'))
    saveError.value = ''
    return data
  } catch {
    saveError.value = '未保存，可重试。'
    return null
  } finally {
    saving.value = false
  }
}

async function submitSlope(expr: string, usedHint: boolean) {
  return postAttempt('diag-slope', 'slope', expr, usedHint)
}

async function submitIntercept(value: number, usedHint: boolean) {
  return postAttempt('diag-intercept', 'intercept', String(value), usedHint)
}

async function submitInterceptIsolated(value: number, usedHint: boolean) {
  return postAttempt('diag-intercept-isolated', 'intercept_isolated', String(value), usedHint)
}

async function submitExercise(pointId: PointId, value: number): Promise<boolean> {
  const data = await postAttempt(QUESTION_BY_POINT[pointId], 'exercise', String(value), false)
  return Boolean(data?.judgement?.correct)
}

async function setBudget(budget: 15 | 10) {
  try {
    const data = await req('/api/session/budget', { method: 'POST', body: JSON.stringify({ budget }) })
    applyState(data)
    saveError.value = ''
  } catch {
    saveError.value = '未保存，可重试。'
  }
}

async function reset() {
  try {
    const data = await req('/api/session/reset', { method: 'POST' })
    applyState(data)
    saveError.value = ''
  } catch {
    saveError.value = '未保存，可重试。'
  }
}

const plan = computed<PlanResult>(
  () => serverPlan.value ?? { fitted: [], deferred: [], exempted: [], total: 0, budget: state.budget }
)
const recommendation = computed(() => serverRecommendation.value)

initSession()

export function useNengkao() {
  return {
    state,
    plan,
    recommendation,
    ready,
    saving,
    saveError,
    submitSlope,
    submitIntercept,
    submitInterceptIsolated,
    submitExercise,
    setBudget,
    reset,
    initSession
  }
}