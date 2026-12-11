import { onMounted, onUnmounted, ref } from 'vue'

export interface AuthDataCounts {
  materials: number
  exams: number
  user_exams: number
  attempts: number
  generated_questions: number
  node_attempts: number
  assistant_messages: number
  learning_notes: number
  companion_events: number
  companion_profiles: number
  study_windows: number
  focus_categories: number
  focus_tasks: number
  focus_sessions: number
  focus_segments: number
  total: number
}

export interface AuthStatus {
  authenticated: boolean
  username: string | null
  data_counts: AuthDataCounts
  can_migrate: boolean
  migrated: boolean
  message: string
}

const emptyCounts = (): AuthDataCounts => ({
  materials: 0,
  exams: 0,
  user_exams: 0,
  attempts: 0,
  generated_questions: 0,
  node_attempts: 0,
  assistant_messages: 0,
  learning_notes: 0,
  companion_events: 0,
  companion_profiles: 0,
  study_windows: 0,
  focus_categories: 0,
  focus_tasks: 0,
  focus_sessions: 0,
  focus_segments: 0,
  total: 0
})

async function req(path: string, opts?: RequestInit): Promise<any> {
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
  return data
}

const status = ref<AuthStatus>({
  authenticated: false,
  username: null,
  data_counts: emptyCounts(),
  can_migrate: false,
  migrated: false,
  message: ''
})
const loading = ref(false)
const error = ref('')
const message = ref('')

async function ensureGuestSession() {
  try {
    await fetch('/api/session', { method: 'POST', credentials: 'include' })
  } catch {
    /* status will show the backend error */
  }
}

async function loadStatus() {
  error.value = ''
  try {
    await ensureGuestSession()
    status.value = await req('/api/auth/status')
  } catch (e: any) {
    error.value = e?.message || '无法读取账号状态'
  }
}

async function login(username: string, password: string, migrateGuest: boolean) {
  loading.value = true
  error.value = ''
  message.value = ''
  try {
    const data = await req('/api/auth/login', {
      method: 'POST',
      body: JSON.stringify({ username, password, migrate_guest: migrateGuest })
    })
    status.value = data
    window.dispatchEvent(new Event('nengkao:auth-changed'))
    message.value = data.migrated ? '登录成功，访客数据已迁移。' : '登录成功。'
    window.setTimeout(() => window.location.reload(), 400)
    return true
  } catch (e: any) {
    error.value = e?.message || '登录失败'
    return false
  } finally {
    loading.value = false
  }
}

async function register(username: string, password: string, migrateGuest: boolean) {
  loading.value = true
  error.value = ''
  message.value = ''
  try {
    const data = await req('/api/auth/register', {
      method: 'POST',
      body: JSON.stringify({ username, password, migrate_guest: migrateGuest })
    })
    status.value = data
    window.dispatchEvent(new Event('nengkao:auth-changed'))
    message.value = data.migrated ? '注册成功，访客数据已迁移。' : '注册成功。'
    window.setTimeout(() => window.location.reload(), 400)
    return true
  } catch (e: any) {
    error.value = e?.message || '注册失败'
    return false
  } finally {
    loading.value = false
  }
}

async function logout() {
  loading.value = true
  error.value = ''
  message.value = ''
  try {
    const data = await req('/api/auth/logout', { method: 'POST' })
    status.value = data
    window.dispatchEvent(new Event('nengkao:auth-changed'))
    message.value = '已退出账号，当前为访客。'
    window.setTimeout(() => window.location.reload(), 300)
  } catch (e: any) {
    error.value = e?.message || '退出失败'
  } finally {
    loading.value = false
  }
}

export function useAccount() {
  onMounted(() => {
    loadStatus()
    window.addEventListener('nengkao:data-changed', loadStatus)
  })
  onUnmounted(() => window.removeEventListener('nengkao:data-changed', loadStatus))
  return { status, loading, error, message, loadStatus, login, register, logout }
}