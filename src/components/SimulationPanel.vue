<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useSimulation } from '../composables/useSimulation'
import type { SimItem } from '../composables/useSimulation'
import { openStudy } from '../logic/pointRoute'

const {
  simulations,
  exams,
  courses,
  current,
  loading,
  creating,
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
} = useSimulation()

const showCreate = ref(false)
const sourceType = ref<'course' | 'exam'>('course')
const selectedCourseId = ref('')
const selectedExamId = ref('')
const questionCount = ref(3)
const durationMinutes = ref(5)
const title = ref('')
const scopeInput = ref('')
const createError = ref('')

const activeItemId = ref('')
const prepFailing = ref<{ node_id: string; node_title: string; reason: string }[]>([])
const prepMessage = ref('')

function openPoint(item: SimItem) {
  const anyItem = item as any
  if (!anyItem.material_id || !anyItem.node_id) return
  openStudy({
    materialId: anyItem.material_id,
    nodeId: anyItem.node_id,
    pageNo: anyItem.page_no,
    tab: 'source',
    source: 'simulation',
  })
}

const remaining = ref(0)
const online = ref(typeof navigator === 'undefined' ? true : navigator.onLine)
const pendingSubmit = ref(false)
const clockStale = ref(false)
const autoSubmitting = ref(false)
let timer: number | null = null
let baseRemaining = 0
let basePerf = 0

onMounted(async () => {
  await Promise.all([loadSources(), loadList()])
  if (!selectedCourseId.value) selectedCourseId.value = courses.value[0]?.id || ''
  if (!selectedExamId.value) selectedExamId.value = exams.value[0]?.id || ''
  window.addEventListener('online', onOnline)
  window.addEventListener('offline', onOffline)
  window.addEventListener('focus', onFocus)
  document.addEventListener('visibilitychange', onVisibility)
  window.addEventListener('nengkao:context-changed', onContextChanged)
})

onBeforeUnmount(() => {
  stopTimer()
  window.removeEventListener('online', onOnline)
  window.removeEventListener('offline', onOffline)
  window.removeEventListener('focus', onFocus)
  document.removeEventListener('visibilitychange', onVisibility)
  window.removeEventListener('nengkao:context-changed', onContextChanged)
})

const scopeTitles = computed(() =>
  scopeInput.value
    .split(/[,，、]/)
    .map((s) => s.trim())
    .filter(Boolean)
)

const answeredCount = computed(() => current.value?.items.filter((i) => i.answered).length || 0)
const activeItem = computed<SimItem | null>(
  () => current.value?.items.find((i) => i.id === activeItemId.value) || current.value?.items[0] || null
)
const currentCoverage = computed(() => {
  const map = new Map<string, number>()
  for (const item of current.value?.items || []) {
    map.set(item.node_title, (map.get(item.node_title) || 0) + 1)
  }
  return Array.from(map.entries()).map(([title, count]) => ({ title, count }))
})
const prepPercent = computed(() => {
  const target = current.value?.target_count || 0
  if (!target) return 0
  return Math.min(100, Math.round(((current.value?.question_count || 0) / target) * 100))
})

function currentSourceBody() {
  return {
    course_id: sourceType.value === 'course' ? selectedCourseId.value : null,
    exam_id: sourceType.value === 'exam' ? selectedExamId.value : null,
    scope_titles: scopeTitles.value,
    question_count: questionCount.value,
    duration_minutes: durationMinutes.value,
    title: title.value.trim() || undefined
  }
}

function toggleCreate() {
  showCreate.value = !showCreate.value
  createError.value = ''
  if (showCreate.value && !selectedCourseId.value) selectedCourseId.value = courses.value[0]?.id || ''
  if (showCreate.value && !selectedExamId.value) selectedExamId.value = exams.value[0]?.id || ''
}

function validateSource(): string {
  if (sourceType.value === 'course' && !selectedCourseId.value) return '请选择课程'
  if (sourceType.value === 'exam' && !selectedExamId.value) return '请选择考试'
  if (!(questionCount.value >= 1 && questionCount.value <= 20)) return '题目数量需在 1–20 道之间'
  if (!(durationMinutes.value >= 5 && durationMinutes.value <= 180)) return '答题时长需在 5–180 分钟之间'
  return ''
}

async function doPreview() {
  createError.value = validateSource()
  if (createError.value) return
  try {
    await preview(currentSourceBody())
  } catch (e: any) {
    createError.value = e?.message || '获取可用题量失败'
  }
}

async function doPrepare() {
  createError.value = validateSource()
  if (createError.value) return
  try {
    const paper = await create(currentSourceBody())
    prepFailing.value = []
    prepMessage.value = ''
    if (paper.status === 'ready') prepMessage.value = '试卷已准备好，可以开始考试。'
  } catch (e: any) {
    createError.value = e?.message || error.value || '准备试卷失败'
  }
}

async function runFill() {
  if (!current.value || filling.value) return
  prepFailing.value = []
  prepMessage.value = ''
  let guard = 0
  while (current.value && current.value.status === 'preparing' && current.value.missing_count > 0 && guard < 40) {
    guard += 1
    let res
    try {
      res = await fill(current.value.id, 1)
    } catch (e: any) {
      prepMessage.value = e?.message || error.value || '生成题目失败，可重试'
      return
    }
    if (res.generating) {
      prepMessage.value = '已有生成请求在处理，稍候自动继续…'
      await sleep(1200)
      continue
    }
    prepFailing.value = res.failed || []
    if (res.added === 0) {
      if (prepFailing.value.length) {
        prepMessage.value = `本轮未生成新题：当前 ${current.value.question_count}/${current.value.target_count} 道，可重试或调整题量/范围。`
      } else {
        prepMessage.value = `当前范围暂无更多可生成题目：已备 ${current.value.question_count}/${current.value.target_count} 道，可调整题量或范围。`
      }
      return
    }
    prepMessage.value = `已新增 ${res.added} 道，当前 ${res.paper.question_count}/${res.paper.target_count} 道`
  }
  if (current.value?.status === 'ready') prepMessage.value = '试卷已准备好，可以开始考试。'
}

async function adjustSettings() {
  if (!current.value) return
  try {
    const pid = current.value.id
    await discard(pid)
    clearCurrent()
    showCreate.value = true
  } catch {
    /* error surfaced */
  }
}

async function doStart() {
  if (!current.value || starting.value) return
  try {
    const paper = await startPaper(current.value.id)
    activeItemId.value = paper.items[0]?.id || ''
    startTimer()
  } catch {
    /* error surfaced */
  }
}

async function openPaper(id: string) {
  try {
    const paper = await open(id)
    activeItemId.value = paper.items[0]?.id || ''
    if (paper.status === 'draft') startTimer()
    else stopTimer()
  } catch {
    /* error surfaced */
  }
}

async function choose(item: SimItem, index: number) {
  if (!current.value || current.value.status !== 'draft' || saving.value) return
  if (remaining.value <= 0) return
  try {
    await answer(item.id, index)
    setBase(current.value?.remaining_seconds ?? remaining.value)
  } catch {
    /* error surfaced */
  }
}

async function doSubmit() {
  if (!current.value) return
  const unanswered = current.value.items.filter((i) => !i.answered).length
  if (unanswered > 0 && !window.confirm(`还有 ${unanswered} 题未作答，确定交卷吗？`)) return
  try {
    await submit()
    stopTimer()
    pendingSubmit.value = false
  } catch {
    pendingSubmit.value = true
  }
}

async function autoSubmit() {
  if (!current.value || current.value.status !== 'draft' || autoSubmitting.value) return
  autoSubmitting.value = true
  try {
    await submit()
    stopTimer()
    pendingSubmit.value = false
  } catch {
    pendingSubmit.value = true
  } finally {
    autoSubmitting.value = false
  }
}

function setBase(sec: number) {
  baseRemaining = Math.max(0, Math.floor(sec))
  basePerf = performance.now()
  remaining.value = baseRemaining
}

function startTimer() {
  stopTimer()
  if (!current.value || current.value.status !== 'draft') return
  setBase(current.value.remaining_seconds)
  timer = window.setInterval(tick, 500)
}

function stopTimer() {
  if (timer !== null) {
    clearInterval(timer)
    timer = null
  }
}

function tick() {
  if (!current.value || current.value.status !== 'draft') {
    stopTimer()
    return
  }
  const elapsed = Math.floor((performance.now() - basePerf) / 1000)
  remaining.value = Math.max(0, baseRemaining - elapsed)
  if (remaining.value <= 0) {
    void autoSubmit()
  }
}

async function syncClock() {
  if (!current.value || current.value.status !== 'draft') return
  const pid = current.value.id
  try {
    const paper = await open(pid)
    if (paper.status === 'draft') {
      setBase(paper.remaining_seconds)
      clockStale.value = false
    } else {
      stopTimer()
    }
  } catch {
    clockStale.value = true
  }
}

function onOnline() {
  online.value = true
  if (pendingSubmit.value) {
    void autoSubmit()
  } else if (current.value?.status === 'draft') {
    void syncClock()
  }
}

function onOffline() {
  online.value = false
}

function onVisibility() {
  if (document.visibilityState === 'visible' && current.value?.status === 'draft') {
    void syncClock()
  }
}

function onFocus() {
  if (current.value?.status === 'draft') void syncClock()
}

function onContextChanged(event: Event) {
  const info = (event as CustomEvent).detail || {}
  if (info.courseId && sourceType.value === 'course') selectedCourseId.value = info.courseId
  if (info.examId) {
    selectedExamId.value = info.examId
    sourceType.value = 'exam'
  }
  previewData.value = null
  if (current.value && info.courseId && current.value.course_id && current.value.course_id !== info.courseId) {
    clearCurrent()
  }
}

async function retryPending() {
  if (current.value?.status === 'draft') {
    await syncClock()
  }
  if (pendingSubmit.value) await autoSubmit()
}

function backToList() {
  stopTimer()
  clearCurrent()
  activeItemId.value = ''
  prepFailing.value = []
  prepMessage.value = ''
}

function fmtTime(total: number) {
  const m = Math.floor(total / 60)
  const s = total % 60
  return `${String(m).padStart(2, '0')}:${String(s).padStart(2, '0')}`
}

function statusLabel(s: string) {
  if (s === 'submitted') return '已交卷'
  if (s === 'draft') return '进行中'
  if (s === 'ready') return '已准备'
  return '准备中'
}

function actionLabel(s: string) {
  if (s === 'submitted') return '查看结果'
  if (s === 'draft') return '继续作答'
  if (s === 'ready') return '开始考试'
  return '继续准备'
}

function sleep(ms: number) {
  return new Promise((resolve) => setTimeout(resolve, ms))
}

watch(
  () => (current.value ? `${current.value.id}:${current.value.status}` : ''),
  () => {
    if (current.value?.status === 'draft') startTimer()
    else stopTimer()
  }
)
</script>

<template>
  <section class="card">
    <h2 class="card-title">模拟考试 <span class="tag">准备 → 限时作答</span></h2>

    <!-- 列表 + 创建 -->
    <template v-if="!current">
      <div class="sim-toolbar">
        <button class="chip-btn" @click="toggleCreate">{{ showCreate ? '收起创建' : '创建模拟卷' }}</button>
        <button class="chip-btn ghost mini" :disabled="loading" @click="loadList">刷新列表</button>
        <span class="muted sim-hint">先准备题目，再开始限时作答；交卷前不显示正确答案。</span>
      </div>

      <div v-if="showCreate" class="sim-create">
        <div class="sim-row">
          <span>组卷来源：</span>
          <label class="sim-radio"><input v-model="sourceType" type="radio" value="course" /> 课程</label>
          <label class="sim-radio"><input v-model="sourceType" type="radio" value="exam" /> 考试</label>
        </div>
        <div v-if="sourceType === 'course'" class="sim-row">
          <span>选择课程：</span>
          <select v-model="selectedCourseId" class="sim-select">
            <option v-for="c in courses" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
        </div>
        <div v-else class="sim-row">
          <span>选择考试：</span>
          <select v-model="selectedExamId" class="sim-select">
            <option v-for="e in exams" :key="e.id" :value="e.id">{{ e.name }}</option>
          </select>
        </div>
        <div class="sim-row">
          <span>目标题量：</span>
          <input v-model.number="questionCount" type="number" min="1" max="20" class="sim-num" /> 道
          <span class="sim-gap">答题时长：</span>
          <input v-model.number="durationMinutes" type="number" min="5" max="180" class="sim-num" /> 分钟
        </div>
        <div class="sim-row">
          <span>范围（可选）：</span>
          <input v-model="scopeInput" class="sim-input" placeholder="用逗号分隔考点名称；留空=全部范围" />
        </div>
        <div class="sim-row">
          <span>试卷名称：</span>
          <input v-model="title" class="sim-input" placeholder="留空自动命名" />
        </div>
        <div v-if="createError" class="feedback err">{{ createError }}</div>
        <div v-if="error" class="feedback err">{{ error }}</div>
        <div class="sim-actions">
          <button class="chip-btn" :disabled="previewing || creating" @click="doPreview">
            {{ previewing ? '统计中…' : '查看可用题量' }}
          </button>
          <button class="primary-btn" :disabled="previewing || creating" @click="doPrepare">
            {{ creating ? '正在准备…' : '准备试卷' }}
          </button>
        </div>

        <div v-if="previewData" class="sim-preview">
          <div class="sim-preview-stats">
            <span>来源：<b>{{ previewData.source_name }}</b></span>
            <span>可用题目：<b>{{ previewData.available_count }}</b></span>
            <span>目标：<b>{{ previewData.target_count }}</b></span>
            <span :class="{ bad: previewData.missing_count > 0 }">缺少：<b>{{ previewData.missing_count }}</b></span>
          </div>
          <div class="sim-scope">
            <div class="mini-head">将使用的考点范围（{{ previewData.nodes.length }} 个考点 / {{ previewData.materials_count }} 份材料）</div>
            <div v-for="n in previewData.nodes" :key="n.node_id" class="sim-scope-row">
              {{ n.node_title }} · 第 {{ n.page_no }} 页 · {{ n.material_filename }} · 已有 {{ n.available_questions }} 题
            </div>
          </div>
          <div class="muted" v-if="previewData.missing_count > 0">点击“准备试卷”进入补题流程，准备期间不计答题时间。</div>
          <div class="muted" v-else>题目已充足，准备后可立即开始考试。</div>
        </div>
      </div>

      <div v-if="error && !showCreate" class="feedback err">{{ error }}</div>

      <div v-if="simulations.length" class="sim-list">
        <div v-for="p in simulations" :key="p.id" class="sim-list-row" :class="{ done: p.status === 'submitted' }">
          <div class="sim-list-main">
            <b>{{ p.title }}</b>
            <span class="sim-badge" :class="p.status">{{ statusLabel(p.status) }}</span>
            <span class="muted" v-if="p.status === 'preparing'">已备 {{ p.question_count }}/{{ p.target_count }} 题</span>
            <span class="muted" v-else>{{ p.question_count }} 题 · {{ p.duration_minutes }} 分钟</span>
          </div>
          <div class="sim-list-side">
            <span v-if="p.status === 'submitted'" class="sim-score">{{ p.score }} 分</span>
            <button class="chip-btn mini" @click="openPaper(p.id)">{{ actionLabel(p.status) }}</button>
          </div>
        </div>
      </div>
      <div v-else-if="!loading" class="muted sim-empty">还没有模拟卷。选择范围与题量后点击“准备试卷”。</div>
    </template>

    <!-- 当前试卷 -->
    <template v-else>
      <div class="sim-header">
        <div class="sim-title-bar">
          <b>{{ current.title }}</b>
          <span class="sim-badge" :class="current.status">{{ statusLabel(current.status) }}</span>
          <button class="link-btn" @click="backToList">返回列表</button>
        </div>
        <div v-if="current.status === 'draft'" class="sim-clock" :class="{ warn: remaining <= 60 }">
          <span v-if="clockStale" class="sim-stale">（网络恢复后校准）</span>
          剩余时间 {{ fmtTime(remaining) }}
        </div>
        <div v-else-if="current.status === 'submitted'" class="sim-clock done">
          得分 {{ current.score }} · 正确 {{ current.correct_count }} · 错误 {{ current.wrong_count }} · 未答 {{ current.unanswered_count }}
        </div>
      </div>

      <div v-if="!online || pendingSubmit" class="feedback warn-net">
        {{ !online ? '网络不可用，已保存的答案不受影响；恢复连接后将自动获取服务端最终结果。' : '交卷结果获取失败，恢复连接后将自动重试。' }}
        <button class="link-btn" @click="retryPending">立即重试</button>
      </div>
      <div v-if="error" class="feedback err">{{ error }}</div>

      <!-- 准备中 -->
      <div v-if="current.status === 'preparing'" class="sim-prep">
        <div class="sim-prep-stats">
          <div><span>目标题量</span><b>{{ current.target_count }}</b></div>
          <div><span>已准备</span><b>{{ current.question_count }}</b></div>
          <div><span>还缺</span><b class="bad">{{ current.missing_count }}</b></div>
          <div><span>答题时长</span><b>{{ current.duration_minutes }} 分钟</b></div>
        </div>
        <div class="sim-progress"><div class="sim-progress-bar" :style="{ width: prepPercent + '%' }"></div></div>
        <div class="sim-prep-actions">
          <button class="primary-btn" :disabled="filling" @click="runFill">
            {{ filling ? `正在生成第 ${current.question_count + 1} 道…` : '生成缺少题目' }}
          </button>
          <button class="chip-btn ghost" :disabled="filling || starting" @click="adjustSettings">调整题量/范围</button>
        </div>
        <div v-if="prepMessage" class="muted sim-prep-msg">{{ prepMessage }}</div>
        <div v-if="prepFailing.length" class="sim-fail">
          <div class="mini-head">部分题目生成失败（已成功保存的题目会保留，重试只补不足部分）</div>
          <div v-for="(f, i) in prepFailing" :key="i" class="sim-fail-row">
            {{ f.node_title || '题目' }}：{{ f.reason }}
          </div>
        </div>
        <div v-if="currentCoverage.length" class="sim-scope">
          <div class="mini-head">当前题目覆盖考点</div>
          <div v-for="g in currentCoverage" :key="g.title" class="sim-scope-row">{{ g.title }} · {{ g.count }} 题</div>
        </div>
        <div class="muted sim-prep-note">准备题目期间不计答题时间；题目满足后由你点击“开始考试”。</div>
      </div>

      <!-- 已准备好 -->
      <div v-else-if="current.status === 'ready'" class="sim-ready">
        <div class="sim-ready-badge">✓ 试卷已准备好</div>
        <div class="sim-prep-stats">
          <div><span>题目数量</span><b>{{ current.question_count }}</b></div>
          <div><span>答题时长</span><b>{{ current.duration_minutes }} 分钟</b></div>
        </div>
        <div class="sim-scope">
          <div class="mini-head">题目覆盖考点</div>
          <div v-for="g in currentCoverage" :key="g.title" class="sim-scope-row">{{ g.title }} · {{ g.count }} 题</div>
        </div>
        <div class="muted">开始考试后服务端才开始计时；重复开始不会重置截止时间。</div>
        <div class="sim-prep-actions">
          <button class="primary-btn" :disabled="starting" @click="doStart">
            {{ starting ? '正在开始…' : `开始考试（限时 ${current.duration_minutes} 分钟）` }}
          </button>
          <button class="chip-btn ghost" :disabled="starting" @click="adjustSettings">放弃并调整</button>
        </div>
      </div>

      <!-- 作答 -->
      <div v-else-if="current.status === 'draft'" class="sim-body">
        <div class="sim-nav">
          <span class="muted">题号导航（已答 {{ answeredCount }}/{{ current.items.length }}）</span>
          <div class="sim-nav-grid">
            <button
              v-for="item in current.items"
              :key="item.id"
              class="sim-nav-btn"
              :class="{ active: activeItemId === item.id, answered: item.answered }"
              @click="activeItemId = item.id"
            >
              {{ item.position }}
            </button>
          </div>
        </div>

        <div v-if="activeItem" class="sim-question">
          <div class="sim-q-head">
            <span class="sim-q-no">第 {{ activeItem.position }} 题</span>
            <span class="muted">考点：{{ activeItem.node_title }} · 出处：{{ activeItem.material_filename }} 第 {{ activeItem.page_no }} 页</span>
          </div>
          <div class="sim-stem">{{ activeItem.stem }}</div>
          <div class="sim-options">
            <button
              v-for="(opt, idx) in activeItem.options"
              :key="idx"
              class="sim-option"
              :class="{ picked: activeItem.selected_index === idx }"
              :disabled="saving"
              @click="choose(activeItem, idx)"
            >
              <span class="sim-opt-key">{{ String.fromCharCode(65 + idx) }}</span>
              <span>{{ opt }}</span>
            </button>
          </div>
          <div class="sim-foot">
            <span class="muted">{{ activeItem.answered ? '已作答，可继续修改' : '未作答' }}</span>
            <button class="primary-btn" :disabled="submitting" @click="doSubmit">
              {{ submitting ? '交卷中…' : '交卷' }}
            </button>
          </div>
        </div>
      </div>

      <!-- 结果 -->
      <div v-else class="sim-result">
        <div class="sim-result-summary">
          <div class="sim-result-item"><span>得分</span><b>{{ current.score }}</b></div>
          <div class="sim-result-item"><span>正确</span><b class="ok">{{ current.correct_count }}</b></div>
          <div class="sim-result-item"><span>错误</span><b class="bad">{{ current.wrong_count }}</b></div>
          <div class="sim-result-item"><span>未答</span><b class="muted">{{ current.unanswered_count }}</b></div>
        </div>

        <div v-for="item in current.items" :key="item.id" class="sim-review" :class="{ wrong: item.correct === false, unanswered: item.correct === null }">
          <div class="sim-q-head">
            <span class="sim-q-no">第 {{ item.position }} 题</span>
            <span class="sim-review-flag" :class="item.correct === true ? 'ok' : item.correct === false ? 'bad' : 'muted'">
              {{ item.correct === true ? '正确' : item.correct === false ? '错误' : '未作答' }}
            </span>
          </div>
          <div class="sim-stem">{{ item.stem }}</div>
          <div class="sim-options">
            <div
              v-for="(opt, idx) in item.options"
              :key="idx"
              class="sim-option review"
              :class="{
                correct: idx === item.correct_index,
                picked: item.selected_index === idx,
                wrongpick: item.selected_index === idx && idx !== item.correct_index
              }"
            >
              <span class="sim-opt-key">{{ String.fromCharCode(65 + idx) }}</span>
              <span>{{ opt }}</span>
            </div>
          </div>
          <div class="sim-meta">
            <div>正确答案：<b>{{ item.correct_index != null ? String.fromCharCode(65 + item.correct_index) : '—' }}</b>
              <span v-if="item.selected_index != null" class="muted"> · 你的选择：{{ String.fromCharCode(65 + item.selected_index) }}</span>
              <span v-else class="muted"> · 你的选择：未作答</span>
            </div>
            <div class="sim-explain">解析：{{ item.explanation || '暂无解析' }}</div>
            <div class="muted">考点：{{ item.node_title }} · 出处：{{ item.material_filename }} 第 {{ item.page_no }} 页</div>
            <button class="chip-btn mini" @click="openPoint(item)">打开知识点</button>
            <blockquote v-if="item.evidence_quote" class="quote">“{{ item.evidence_quote }}”</blockquote>
          </div>
        </div>

        <div class="sim-actions">
          <button class="primary-btn" @click="backToList">返回列表</button>
        </div>
      </div>
    </template>
  </section>
</template>

<style scoped>
.sim-toolbar { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-top: 10px; }
.sim-hint { font-size: 12px; }
.sim-create { margin-top: 12px; border: 1px dashed #c3cdf0; border-radius: 10px; padding: 12px; background: #f9fbff; display: flex; flex-direction: column; gap: 8px; }
.sim-row { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12px; color: #555f78; }
.sim-radio { margin-right: 8px; }
.sim-select, .sim-input, .sim-num { padding: 6px 8px; border: 1px solid var(--line); border-radius: 9px; font-size: 12px; background: #fff; }
.sim-num { width: 64px; }
.sim-input { flex: 1; min-width: 180px; }
.sim-gap { margin-left: 12px; }
.sim-actions { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-top: 4px; }
.sim-preview { margin-top: 8px; border-top: 1px dashed var(--line); padding-top: 8px; display: flex; flex-direction: column; gap: 6px; }
.sim-preview-stats { display: flex; gap: 14px; flex-wrap: wrap; font-size: 12px; color: #555f78; }
.sim-preview-stats .bad { color: #c0392b; }
.sim-scope { margin-top: 4px; }
.sim-scope-row { font-size: 12px; color: #48537a; padding: 3px 0; border-bottom: 1px dashed #e3e8f5; }
.sim-list { margin-top: 12px; display: flex; flex-direction: column; gap: 8px; }
.sim-list-row { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; border: 1px solid var(--line); border-radius: 10px; padding: 10px 12px; background: #fff; }
.sim-list-row.done { background: #f7f9ff; }
.sim-list-main { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 13px; }
.sim-list-side { display: flex; align-items: center; gap: 10px; }
.sim-score { font-weight: 700; color: var(--brand); font-size: 15px; }
.sim-badge { font-size: 11px; font-weight: 700; padding: 1px 8px; border-radius: 999px; }
.sim-badge.preparing { color: #9a6200; background: #fdf1dc; }
.sim-badge.ready { color: var(--brand); background: var(--brand-soft); }
.sim-badge.draft { color: #2c3f8f; background: #e8efff; }
.sim-badge.submitted { color: var(--mastered); background: var(--mastered-soft); }
.sim-empty { margin-top: 12px; font-size: 12px; }
.sim-header { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 12px; padding-bottom: 8px; border-bottom: 1px solid var(--line); }
.sim-title-bar { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 14px; }
.link-btn { color: var(--brand); font-size: 12px; text-decoration: underline; }
.sim-clock { font-size: 14px; font-weight: 700; color: #2c3f8f; }
.sim-clock.warn { color: #c0392b; }
.sim-clock.done { font-size: 13px; color: var(--ink); font-weight: 600; }
.sim-stale { font-size: 11px; color: #9a6200; font-weight: 600; margin-right: 6px; }
.warn-net { color: #9a6200; background: #fdf1dc; border-color: #f0d7a8; }
.sim-prep, .sim-ready { margin-top: 12px; }
.sim-prep-stats { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 10px; }
.sim-prep-stats > div { display: flex; flex-direction: column; align-items: center; gap: 2px; border: 1px solid var(--line); border-radius: 10px; padding: 10px; background: #f9fbff; }
.sim-prep-stats span { font-size: 11px; color: var(--muted); }
.sim-prep-stats b { font-size: 18px; }
.sim-prep-stats b.bad { color: #c0392b; }
.sim-progress { height: 10px; border-radius: 999px; background: #e7ebf6; overflow: hidden; margin-bottom: 10px; }
.sim-progress-bar { height: 100%; background: linear-gradient(90deg, #3b62f6, #35a06a); transition: width 0.4s ease; }
.sim-prep-actions { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; }
.sim-prep-msg { margin-top: 8px; font-size: 12px; }
.sim-prep-note { margin-top: 8px; font-size: 12px; }
.sim-fail { margin-top: 10px; border: 1px solid #f0d7a8; background: #fdf8ee; border-radius: 10px; padding: 8px 10px; }
.sim-fail-row { font-size: 12px; color: #9a6200; padding: 2px 0; }
.sim-ready-badge { display: inline-block; font-size: 13px; font-weight: 700; color: #1f7a4d; background: #e7f6ee; border: 1px solid #b9e3cc; border-radius: 999px; padding: 4px 14px; margin-bottom: 10px; }
.sim-body { margin-top: 12px; display: grid; grid-template-columns: 160px 1fr; gap: 14px; }
.sim-nav { font-size: 12px; }
.sim-nav-grid { display: flex; flex-wrap: wrap; gap: 6px; margin-top: 8px; }
.sim-nav-btn { width: 34px; height: 34px; border-radius: 8px; border: 1px solid var(--line); background: #fff; font-weight: 700; font-size: 12px; cursor: pointer; }
.sim-nav-btn.answered { background: #e7f6ee; border-color: #35a06a; color: #1f7a4d; }
.sim-nav-btn.active { outline: 2px solid var(--brand); border-color: var(--brand); }
.sim-question { border: 1px solid var(--line); border-radius: 12px; padding: 12px 14px; background: #fff; }
.sim-q-head { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; margin-bottom: 8px; }
.sim-q-no { font-weight: 700; color: var(--brand); }
.sim-stem { font-size: 14px; line-height: 1.6; margin-bottom: 10px; }
.sim-options { display: flex; flex-direction: column; gap: 8px; }
.sim-option { display: flex; gap: 8px; align-items: flex-start; text-align: left; border: 1px solid var(--line); border-radius: 10px; padding: 9px 12px; background: #fff; font-size: 13px; cursor: pointer; }
.sim-option.picked { border-color: var(--brand); background: var(--brand-soft); }
.sim-option.review { cursor: default; }
.sim-option.correct { border-color: #35a06a; background: #e7f6ee; }
.sim-option.wrongpick { border-color: #d9534f; background: #fdecea; }
.sim-opt-key { font-weight: 700; color: #555f78; }
.sim-foot { display: flex; justify-content: space-between; align-items: center; margin-top: 14px; gap: 10px; flex-wrap: wrap; }
.sim-result { margin-top: 12px; }
.sim-result-summary { display: grid; grid-template-columns: repeat(4, 1fr); gap: 8px; margin-bottom: 14px; }
.sim-result-item { display: flex; flex-direction: column; align-items: center; gap: 2px; border: 1px solid var(--line); border-radius: 10px; padding: 10px; background: #f9fbff; }
.sim-result-item span { font-size: 11px; color: var(--muted); }
.sim-result-item b { font-size: 20px; }
.sim-result-item b.ok { color: #1f7a4d; }
.sim-result-item b.bad { color: #c0392b; }
.sim-review { border: 1px solid var(--line); border-radius: 12px; padding: 12px 14px; background: #fff; margin-bottom: 10px; }
.sim-review.wrong { border-left: 4px solid #d9534f; }
.sim-review.unanswered { border-left: 4px solid #b0b7c9; }
.sim-review-flag { font-size: 11px; font-weight: 700; padding: 1px 8px; border-radius: 999px; }
.sim-review-flag.ok { color: #1f7a4d; background: #e7f6ee; }
.sim-review-flag.bad { color: #c0392b; background: #fdecea; }
.sim-meta { margin-top: 10px; font-size: 12px; color: #48537a; display: flex; flex-direction: column; gap: 4px; }
.sim-explain { color: #2c3f8f; }
.quote { border-left: 3px solid var(--brand); background: #f9fbff; margin: 6px 0; padding: 6px 10px; color: #464f66; font-size: 12px; border-radius: 0 8px 8px 0; }
@media (max-width: 720px) {
  .sim-body { grid-template-columns: 1fr; }
  .sim-result-summary { grid-template-columns: repeat(2, 1fr); }
  .sim-prep-stats { grid-template-columns: repeat(2, 1fr); }
}
</style>