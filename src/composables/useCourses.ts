import { computed, ref } from 'vue'

export interface ExamVM {
  id: string
  name: string
  description: string
  scope_titles: string[]
  courses: { id: string; name: string }[]
  is_current: boolean
  visibility: 'public' | 'personal'
  is_public: boolean
  is_owner: boolean
  editable: boolean
  settings: { exam_date: string | null; daily_minutes: number } | null
}
export interface CourseListVM {
  id: string
  name: string
  description: string
  confirmed_material_count: number
  node_count: number
}
export interface CourseDetailVM {
  course: { id: string; name: string; description: string }
  materials: any[]
  nodes: any[]
  edges: any[]
  plan: any
  plan_scope?: string
  exam_plan?: any
  plan_note: string
  exam: any
  budget: number
  days: number
}

const exams = ref<ExamVM[]>([])
const currentExamId = ref<string | null>(null)
const courses = ref<CourseListVM[]>([])
const selectedExamId = ref('')
const selectedCourseId = ref('')
const detail = ref<CourseDetailVM | null>(null)
const examPlan = ref<any | null>(null)
const loading = ref(false)
const error = ref('')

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
    throw new Error(detailText)
  }
  return res.json()
}

function applyExamPayload(data: any) {
  exams.value = data.exams || []
  currentExamId.value = data.current_exam_id || null
}

const selectedExam = computed(() => exams.value.find((e) => e.id === selectedExamId.value) || null)
const examCourses = computed(() => {
  if (selectedExam.value) return selectedExam.value.courses
  return courses.value.map((c) => ({ id: c.id, name: c.name }))
})

async function loadCourse(id: string) {
  if (!id) return
  loading.value = true
  error.value = ''
  try {
    const query = selectedExamId.value ? `?exam_id=${encodeURIComponent(selectedExamId.value)}` : ''
    detail.value = await req(`/api/courses/${id}${query}`)
    selectedCourseId.value = id
  } catch (e: any) {
    error.value = e?.message || '加载课程失败'
  } finally {
    loading.value = false
  }
}

async function loadExamPlan() {
  if (!selectedExamId.value) {
    examPlan.value = null
    return
  }
  try {
    const data = await req(`/api/exams/${encodeURIComponent(selectedExamId.value)}/plan`)
    examPlan.value = data.plan || null
  } catch {
    examPlan.value = null
  }
}

async function ensureSession() {
  try {
    await fetch('/api/session', { method: 'POST', credentials: 'include' })
  } catch {
    /* ignore */
  }
}

async function loadAll() {
  loading.value = true
  error.value = ''
  try {
    await ensureSession()
    const [examData, courseData] = await Promise.all([req('/api/exams'), req('/api/courses')])
    applyExamPayload(examData)
    courses.value = courseData.courses || []
    if (!selectedExamId.value || !exams.value.some((e) => e.id === selectedExamId.value)) {
      selectedExamId.value = currentExamId.value || exams.value[0]?.id || ''
    }
    const candidateCourses = selectedExam.value?.courses || courses.value
    if (!selectedCourseId.value || !candidateCourses.some((c) => c.id === selectedCourseId.value)) {
      selectedCourseId.value = candidateCourses[0]?.id || ''
    }
    await loadExamPlan()
    if (selectedCourseId.value) await loadCourse(selectedCourseId.value)
  } catch (e: any) {
    error.value = e?.message || '加载课程/考试失败'
  } finally {
    loading.value = false
  }
}

async function setExam(id: string) {
  selectedExamId.value = id
  const target = exams.value.find((e) => e.id === id)
  try {
    const data = await req(`/api/exams/${id}/select`, {
      method: 'POST',
      body: JSON.stringify({
        exam_date: target?.settings?.exam_date || null,
        daily_minutes: target?.settings?.daily_minutes || 30
      })
    })
    applyExamPayload(data)
  } catch {
    /* 切换失败时仍按本地选中的考试展示，后端会回退当前考试 */
  }
  const courseList = selectedExam.value?.courses || courses.value
  if (!courseList.some((c) => c.id === selectedCourseId.value)) {
    selectedCourseId.value = courseList[0]?.id || ''
  }
  await loadExamPlan()
  if (selectedCourseId.value) await loadCourse(selectedCourseId.value)
}

async function selectCourse(id: string) {
  await loadCourse(id)
}

async function applyExam(id: string, examDate: string, dailyMinutes: number) {
  loading.value = true
  error.value = ''
  try {
    const data = await req(`/api/exams/${id}/select`, {
      method: 'POST',
      body: JSON.stringify({
        exam_date: examDate || null,
        daily_minutes: dailyMinutes
      })
    })
    applyExamPayload(data)
    selectedExamId.value = id
    await loadExamPlan()
    if (selectedCourseId.value) await loadCourse(selectedCourseId.value)
  } catch (e: any) {
    error.value = e?.message || '保存考试设置失败'
    throw e
  } finally {
    loading.value = false
  }
}

async function createExam(payload: {
  name: string
  exam_date: string
  daily_minutes: number
  course_ids: string[]
  scope_titles: string[]
  description?: string
}) {
  loading.value = true
  error.value = ''
  try {
    const data = await req('/api/exams', {
      method: 'POST',
      body: JSON.stringify(payload)
    })
    applyExamPayload(data)
    const created = exams.value.find((e) => e.name === payload.name) || null
    if (created) selectedExamId.value = created.id
    if (created) {
      try {
        const selected = await req(`/api/exams/${created.id}/select`, {
          method: 'POST',
          body: JSON.stringify({
            exam_date: payload.exam_date || null,
            daily_minutes: payload.daily_minutes
          })
        })
        applyExamPayload(selected)
      } catch {
        /* 创建后选择失败时仍展示新考试 */
      }
    }
    const courseList = created?.courses || courses.value
    selectedCourseId.value = courseList[0]?.id || ''
    await loadExamPlan()
    if (selectedCourseId.value) await loadCourse(selectedCourseId.value)
    window.dispatchEvent(new Event('nengkao:data-changed'))
  } catch (e: any) {
    error.value = e?.message || '创建考试失败'
    throw e
  } finally {
    loading.value = false
  }
}

async function updateExam(
  id: string,
  payload: {
    name?: string
    description?: string
    exam_date?: string | null
    daily_minutes?: number
    course_ids?: string[]
    scope_titles?: string[]
  }
) {
  loading.value = true
  error.value = ''
  try {
    const data = await req(`/api/exams/${id}`, {
      method: 'PUT',
      body: JSON.stringify(payload)
    })
    applyExamPayload(data)
    selectedExamId.value = id
    await loadExamPlan()
    if (selectedCourseId.value) await loadCourse(selectedCourseId.value)
  } catch (e: any) {
    error.value = e?.message || '保存考试信息失败'
    throw e
  } finally {
    loading.value = false
  }
}

if (typeof window !== 'undefined') {
  window.addEventListener('nengkao:auth-changed', () => {
    exams.value = []
    currentExamId.value = null
    courses.value = []
    selectedExamId.value = ''
    selectedCourseId.value = ''
    detail.value = null
    examPlan.value = null
    error.value = ''
  })
}

export function useCourses() {
  return {
    exams,
    currentExamId,
    courses,
    selectedExam,
    examCourses,
    selectedExamId,
    selectedCourseId,
    detail,
    examPlan,
    loading,
    error,
    loadAll,
    loadCourse,
    loadExamPlan,
    setExam,
    selectCourse,
    applyExam,
    createExam,
    updateExam
  }
}