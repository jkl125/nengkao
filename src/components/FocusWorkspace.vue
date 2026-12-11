<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useFocus, type FocusTaskVM, type FocusSessionVM } from '../composables/useFocus'
import { useCourses } from '../composables/useCourses'
import { useWorkspace } from '../composables/useWorkspace'
import AppIcon from './AppIcon.vue'

const focus = useFocus()
const { selectedExam, examPlan } = useCourses()
const { navigate, workspace } = useWorkspace()

const modeMinutes = ref(25)
const customMinutes = ref(25)
const useCustom = ref(false)
const activeTab = ref<'countdown' | 'stopwatch'>('countdown')
const selectedTaskId = ref('')
const taskTitle = ref('')
const taskCategory = ref('')
const taskMinutes = ref(25)
const categoryName = ref('')
const categoryColor = ref('pink')
const showCategoryForm = ref(false)
const showTaskForm = ref(false)
const editingTask = ref('')
const actionError = ref('')
const actionOk = ref('')
const lastFinished = ref<FocusSessionVM | null>(null)
const view = ref<'home' | 'manage'>('home')
const actionBusy = ref(false)
const settleTried = ref('')
const settleError = ref('')
const anchorPerf = ref(0)
const nowTick = ref(0)
let ticker: number | undefined
let settleTimer: number | undefined

const colors = ['blue', 'pink', 'purple', 'green']
const presets = [5, 15, 25, 45]
const activeTasks = computed(() => focus.tasks.value.filter((t) => t.status === 'active'))
const activeSession = computed(() => focus.current.value?.active || null)
const paused = computed(() => activeSession.value?.status === 'paused')
const countdownCurrent = computed(() => focus.countdowns.value.find((e) => selectedExam.value ? e.id === selectedExam.value.id : e.current) || null)
const planTasks = computed(() => (examPlan.value?.fitted || []).slice(0, 4))
const categoryOptions = computed(() => focus.categories.value.filter((c) => !c.archived))

function syncAnchor() { anchorPerf.value = performance.now() }
function displaySeconds() {
  const s = activeSession.value
  if (!s) return 0
  if (s.status === 'paused') return s.mode === 'countdown' ? s.remaining_seconds : s.actual_seconds
  const extra = anchorPerf.value ? Math.max(0, Math.floor((performance.now() - anchorPerf.value) / 1000)) : 0
  nowTick.value
  return s.mode === 'countdown' ? Math.max(0, s.remaining_seconds - extra) : s.actual_seconds + extra
}
function clock(seconds: number) {
  const s = Math.max(0, Math.round(seconds || 0))
  return `${String(Math.floor(s / 60)).padStart(2, '0')}:${String(s % 60).padStart(2, '0')}`
}
function fmtMin(seconds: number) {
  const s = Math.max(0, Math.round(seconds || 0))
  if (s < 60) return `${s} 秒`
  return `${Math.round(s / 60)} 分钟`
}
function progressPct(t: FocusTaskVM) {
  const target = Math.max(1, (t.target_minutes || 25) * 60)
  return Math.min(100, Math.round(((t.today_seconds || 0) / target) * 100))
}
const taskGroups = computed(() => {
  const groups: { name: string; color: string; tasks: FocusTaskVM[] }[] = []
  for (const t of activeTasks.value) {
    const name = t.category_name || '未分类'
    let g = groups.find((x) => x.name === name)
    if (!g) { g = { name, color: t.category_color || 'blue', tasks: [] }; groups.push(g) }
    g.tasks.push(t)
  }
  return groups
})
function colorClass(c: string) { return `c-${c || 'blue'}` }
function clearMsg() { actionError.value = ''; actionOk.value = '' }

async function loadAll() {
  focus.loading.value = true
  clearMsg()
  try {
    await Promise.all([focus.loadCategories(), focus.loadTasks(), focus.loadCurrent(), focus.loadCountdowns()])
    if (focus.current.value) {
      syncAnchor()
      if (focus.current.value.active) view.value = 'home'
    }
    if (!selectedTaskId.value && activeTasks.value.length) selectedTaskId.value = activeTasks.value[0].id
    if (!taskCategory.value && categoryOptions.value.length) taskCategory.value = categoryOptions.value[0].id
  } catch (e: any) {
    actionError.value = e?.message || '加载专注数据失败'
  } finally {
    focus.loading.value = false
  }
}
async function reloadCurrent() {
  try {
    await focus.loadCurrent()
    syncAnchor()
  } catch (e: any) {
    actionError.value = e?.message || '刷新专注状态失败'
  }
}
async function addCategory() {
  clearMsg()
  if (!categoryName.value.trim()) { actionError.value = '先写分类名称'; return }
  try {
    await focus.createCategory(categoryName.value.trim(), categoryColor.value)
    categoryName.value = ''
    showCategoryForm.value = false
    actionOk.value = '分类已创建'
  } catch (e: any) { actionError.value = e?.message || '创建分类失败' }
}
async function archiveCategory(id: string) {
  clearMsg()
  try { await focus.updateCategory(id, { archived: true }); actionOk.value = '分类已归档，历史专注保留' } catch (e: any) { actionError.value = e?.message || '归档分类失败' }
}
function editTask(t: FocusTaskVM) {
  editingTask.value = t.id
  taskTitle.value = t.title
  taskCategory.value = t.category_id || ''
  taskMinutes.value = t.target_minutes
  showTaskForm.value = true
}
async function saveTask() {
  clearMsg()
  if (!taskTitle.value.trim()) { actionError.value = '先写任务名称'; return }
  try {
    if (editingTask.value) {
      await focus.updateTask(editingTask.value, { title: taskTitle.value.trim(), category_id: taskCategory.value || null, target_minutes: taskMinutes.value })
      actionOk.value = '任务已更新'
    } else {
      await focus.createTask({ title: taskTitle.value.trim(), categoryId: taskCategory.value || undefined, targetMinutes: taskMinutes.value, examId: selectedExam.value?.id })
      actionOk.value = '任务已创建'
    }
    taskTitle.value = ''
    editingTask.value = ''
    showTaskForm.value = false
    await focus.loadTasks()
  } catch (e: any) { actionError.value = e?.message || '保存任务失败' }
}
async function archiveTask(t: FocusTaskVM) {
  clearMsg()
  try { await focus.updateTask(t.id, { status: 'archived' }); actionOk.value = '任务已归档，历史专注保留' } catch (e: any) { actionError.value = e?.message || '归档任务失败' }
}
async function completeTask(t: FocusTaskVM) {
  clearMsg()
  try { await focus.updateTask(t.id, { status: 'completed' }); actionOk.value = '任务已标记完成' } catch (e: any) { actionError.value = e?.message || '更新任务失败' }
}
async function startTimer() {
  clearMsg()
  if (actionBusy.value) return
  actionBusy.value = true
  try {
    const minutes = useCustom.value ? customMinutes.value : modeMinutes.value
    const data = await focus.startFocus({
      taskId: selectedTaskId.value || undefined,
      mode: activeTab.value,
      targetMinutes: Math.max(1, Math.min(600, Number(minutes) || 25))
    })
    syncAnchor()
    settleTried.value = ''
    settleError.value = ''
    actionOk.value = data.created ? '专注已开始，已保存，可在其他设备继续' : '继续上次专注'
  } catch (e: any) { actionError.value = e?.message || '开始专注失败' } finally { actionBusy.value = false }
}
function startTask(t: FocusTaskVM) {
  selectedTaskId.value = t.id
  activeTab.value = 'countdown'
  modeMinutes.value = t.target_minutes || 25
  useCustom.value = false
  void startTimer()
}
async function startFromPlan(t: any) {
  clearMsg()
  if (actionBusy.value) return
  actionBusy.value = true
  try {
    let task = focus.tasks.value.find((x) => x.status === 'active' && x.node_id && x.node_id === t.nodeId && x.material_id === t.materialId && x.exam_id === (selectedExam.value?.id || null))
    if (!task) {
      task = await focus.createTask({
        title: t.pointName || t.title || '计划专注',
        categoryId: taskCategory.value || undefined,
        targetMinutes: t.minutes || 25,
        examId: selectedExam.value?.id,
        materialId: t.materialId,
        nodeId: t.nodeId
      })
    }
    selectedTaskId.value = task.id
    modeMinutes.value = t.minutes || task.target_minutes || 25
    useCustom.value = false
    activeTab.value = 'countdown'
    await focus.startFocus({ taskId: task.id, mode: 'countdown', targetMinutes: modeMinutes.value })
    await focus.loadCurrent()
    syncAnchor()
    settleTried.value = ''
    actionOk.value = '已从计划考点开始专注'
  } catch (e: any) { actionError.value = e?.message || '从计划开始专注失败' } finally { actionBusy.value = false }
}
async function pause() {
  clearMsg()
  const s = activeSession.value
  if (!s || actionBusy.value) return
  actionBusy.value = true
  try {
    await focus.pauseFocus(s.id)
    syncAnchor()
    actionOk.value = '已暂停，暂停不计时'
  } catch (e: any) { actionError.value = e?.message || '暂停失败' } finally { actionBusy.value = false }
}
async function resume() {
  clearMsg()
  const s = activeSession.value
  if (!s || actionBusy.value) return
  actionBusy.value = true
  try {
    await focus.resumeFocus(s.id)
    syncAnchor()
    settleError.value = ''
    actionOk.value = '已继续，可以接着学'
  } catch (e: any) { actionError.value = e?.message || '继续失败' } finally { actionBusy.value = false }
}
async function finish() {
  clearMsg()
  const s = activeSession.value
  if (!s || actionBusy.value) return
  const id = s.id
  actionBusy.value = true
  try {
    const data = await focus.finishFocus(id)
    if (data.session.id === id) {
      lastFinished.value = data.session
      syncAnchor()
      await focus.loadTasks()
      settleTried.value = ''
      settleError.value = ''
      actionOk.value = data.already_finished ? '本次专注已结束' : '本次记录已保存'
    }
  } catch (e: any) { actionError.value = e?.message || '结束专注失败' } finally { actionBusy.value = false }
}
async function rest() {
  clearMsg()
  const s = activeSession.value
  if (!s) { actionOk.value = '现在没有进行中的专注'; return }
  if (s.status === 'paused') { actionOk.value = '已经在休息中，回来点“继续”'; return }
  if (actionBusy.value) return
  actionBusy.value = true
  try {
    await focus.pauseFocus(s.id)
    syncAnchor()
    actionOk.value = '已进入休息，休息时间不计入专注；回来点“继续”，或结束本次查看记录。'
  } catch (e: any) { actionError.value = e?.message || '休息操作没有成功，请重试' } finally { actionBusy.value = false }
}
async function settleExpired(id: string) {
  try {
    const cur = await focus.loadCurrent()
    syncAnchor()
    if (!cur?.active && cur?.last_finished?.id === id) {
      lastFinished.value = cur.last_finished
      settleError.value = ''
      actionOk.value = '本次专注已结束，记录已保存'
    } else if (cur?.active?.id === id) {
      settleError.value = '尚未同步结束，请联网后重试'
    } else {
      settleTried.value = ''
    }
  } catch (e: any) {
    settleError.value = '尚未同步结束，请联网后重试'
  }
}
function retrySettle() {
  const id = activeSession.value?.id
  if (!id) return
  settleTried.value = ''
  settleError.value = ''
  void settleExpired(id)
}
function openFocusRecords() {
  navigate('records')
  try { sessionStorage.setItem('nengkao_records_tab', 'focus') } catch { /* ignore */ }
  window.dispatchEvent(new CustomEvent('nengkao:records-tab', { detail: 'focus' }))
}
function checkExpiry() {
  const s = activeSession.value
  if (!s || s.status === 'paused' || s.mode !== 'countdown') return
  if (displaySeconds() > 0) return
  if (settleTried.value === s.id) return
  settleTried.value = s.id
  if (settleTimer) window.clearTimeout(settleTimer)
  settleTimer = window.setTimeout(() => {
    settleTimer = undefined
    if (activeSession.value?.id === s.id) void settleExpired(s.id)
  }, 2200)
}
function onVisibility() {
  if (!document.hidden) {
    settleTried.value = ''
    settleError.value = ''
    void reloadCurrent()
  }
}
function onOnline() {
  settleTried.value = ''
  const id = activeSession.value?.id
  if (id) void settleExpired(id)
}
onMounted(() => {
  void loadAll()
  ticker = window.setInterval(() => { nowTick.value += 1; checkExpiry() }, 1000)
  document.addEventListener('visibilitychange', onVisibility)
  window.addEventListener('online', onOnline)
})
watch(() => workspace.value, (value) => {
  if (value === 'focus') {
    settleTried.value = ''
    settleError.value = ''
    void loadAll()
  }
})
onBeforeUnmount(() => {
  if (ticker) window.clearInterval(ticker)
  if (settleTimer) window.clearTimeout(settleTimer)
  document.removeEventListener('visibilitychange', onVisibility)
  window.removeEventListener('online', onOnline)
})
</script>

<template>
  <div class="focus-page" :class="{ 'is-running': activeSession, 'is-managing': view==='manage' }">
    <header class="focus-head">
      <div>
        <h1>{{ activeSession ? '正在专注' : '专注' }}</h1>

      </div>
      <button class="chip-btn" @click="openFocusRecords">查看专注记录</button>
    </header>

    <p v-if="actionError" class="focus-alert" role="alert">{{ actionError }}</p>
    <p v-if="settleError" class="focus-alert" role="alert">{{ settleError }} <button class="text-action" @click="retrySettle">重试</button></p>
    <p v-if="actionOk" class="focus-ok">{{ actionOk }}</p>

    <template v-if="activeSession">
      <section class="focus-card timer-card tide-band">
        <div class="timer-active">
          <div class="timer-meta">
            <span class="timer-task">{{ activeSession.task_title }}</span>
            <span class="timer-cat" :class="colorClass(activeSession.category_color)">{{ activeSession.category_name }}</span>
            <span class="timer-mode">{{ activeSession.mode === 'countdown' ? '倒计时' : '正计时' }}</span>
          </div>
          <div class="timer-orbit" :class="{ paused }"><svg class="timer-ring" viewBox="0 0 240 240" aria-hidden="true"><circle cx="120" cy="120" r="112"/><circle class="ring-progress" cx="120" cy="120" r="112" :style="{strokeDasharray:704,strokeDashoffset:activeSession.mode==='countdown'?704*(1-displaySeconds()/activeSession.target_seconds):0}"/></svg><div class="timer-clock" role="timer" aria-label="本次专注时间">{{ clock(displaySeconds()) }}</div><span class="timer-orbit-status">{{ paused ? '暂停一下，也没关系' : '专注眼前这一件事' }}</span></div>
          <div class="timer-sub">
            <span v-if="activeSession.mode === 'countdown'">计划 {{ Math.round(activeSession.target_seconds / 60) }} 分钟</span>
            <span v-else>已专注 {{ fmtMin(displaySeconds()) }}</span>
            <span v-if="paused">已暂停，暂停不计时</span>
          </div>
          <div class="timer-actions">
            <button v-if="paused" class="primary-btn" :disabled="actionBusy" @click="resume">继续</button>
            <button v-else class="chip-btn" :disabled="actionBusy" @click="pause">暂停</button>
            <button class="chip-btn danger" :disabled="actionBusy" @click="finish">结束本次</button>
            <button class="text-action" :disabled="actionBusy" @click="rest">休息一下</button>
          </div>
        </div>
        <div v-if="lastFinished" class="focus-summary">
          <h3>本次记录</h3>
          <p><b>{{ lastFinished.task_title }}</b> · {{ lastFinished.category_name }} · 实际 {{ fmtMin(lastFinished.actual_seconds) }} / 计划 {{ Math.round(lastFinished.target_seconds / 60) }} 分钟</p>
          <span class="muted">专注时长不等于注意力或学习效果测量；未写入掌握度。</span>
        </div>
      </section>
    </template>

    <template v-else-if="view === 'home'">
      <div v-if="countdownCurrent" class="countdown-card compact-countdown">
        <div>
          <AppIcon name="courses" :size="20"/>
          <h2>{{ countdownCurrent.name }}</h2>
        </div>
        <div v-if="countdownCurrent.status === 'upcoming'" class="countdown-days"><b>{{ countdownCurrent.days }}</b><span>天后</span></div>
        <div v-else-if="countdownCurrent.status === 'today'" class="countdown-days today"><b>今天</b></div>
        <div v-else-if="countdownCurrent.status === 'ended'" class="countdown-days ended"><b>已结束</b></div>
        <div v-else class="countdown-days none"><b>未设置日期</b></div>
      </div>

      <section class="focus-card timer-card tide-band">
        <div class="timer-setup">
          <div class="timer-tabs" role="group" aria-label="计时方式">
            <button :class="{ active: activeTab === 'countdown' }" @click="activeTab = 'countdown'">倒计时</button>
            <button :class="{ active: activeTab === 'stopwatch' }" @click="activeTab = 'stopwatch'">正计时</button>
          </div>
          <div class="timer-ready"><span>{{ activeTab==='countdown'?'给这一段留出':'从现在开始' }}</span><strong>{{ activeTab==='countdown'?clock((useCustom?customMinutes:modeMinutes)*60):'00:00' }}</strong></div><div v-if="activeTab === 'countdown'" class="preset-row">
            <button v-for="m in presets" :key="m" :class="{ active: !useCustom && modeMinutes === m }" @click="modeMinutes = m; useCustom = false">{{ m }} 分钟</button>
            <button type="button" class="preset-custom" :class="{ active: useCustom }" @click="useCustom = true">自定义</button>
          </div>
          <label v-if="activeTab === 'countdown' && useCustom" class="custom-min"><span>自定义</span><input aria-label="自定专注分钟" v-model.number="customMinutes" type="number" min="1" max="600" /> 分钟</label>
          <div class="start-row">
            <label class="task-pick"><span>关联任务</span>
              <select v-model="selectedTaskId">
                <option value="">不关联任务</option>
                <option v-for="t in activeTasks" :key="t.id" :value="t.id">{{ t.title }} · {{ t.target_minutes }} 分钟</option>
              </select>
            </label>
            <button class="primary-btn big" :disabled="actionBusy" @click="startTimer">开始专注</button>
          </div>
          <details class="focus-rules">
            <summary>计时规则</summary>
            <p>暂停时不计时；离开后回来会重新校准。正计时单次最长 4 小时。</p>
          </details>
        </div>
        <div v-if="lastFinished" class="focus-summary">
          <h3>本次记录</h3>
          <p><b>{{ lastFinished.task_title }}</b> · {{ lastFinished.category_name }} · 实际 {{ fmtMin(lastFinished.actual_seconds) }} / 计划 {{ Math.round(lastFinished.target_seconds / 60) }} 分钟</p>
          <span class="muted">专注时长不等于注意力或学习效果测量；未写入掌握度。</span>
        </div>
      </section>
    </template>

    <template v-if="!activeSession && view === 'home'">
      <section class="focus-card">
        <div class="card-head">
          <h2>我的任务</h2>
          <button class="chip-btn" @click="view = 'manage'">管理任务与分类</button>
        </div>
        <div v-if="taskGroups.length" class="task-groups">
          <div v-for="g in taskGroups" :key="g.name" class="task-group">
            <div class="group-head"><span class="cat-chip" :class="colorClass(g.color)">{{ g.name }}</span><small>{{ g.tasks.length }} 项</small></div>
            <div v-for="t in g.tasks" :key="t.id" class="task-row task-color-card" :class="colorClass(t.category_color)">
              <span class="task-dot" :class="colorClass(t.category_color)"></span>
              <div class="task-main">
                <b>{{ t.title }}</b>
                <small>今日 {{ fmtMin(t.today_seconds) }} / 目标 {{ t.target_minutes }} 分钟 · 累计 {{ fmtMin(t.total_seconds) }}</small>
                <div class="task-progress"><i :style="{ width: progressPct(t) + '%' }"></i></div>
              </div>
              <button class="chip-btn mini" :disabled="actionBusy" @click="startTask(t)">专注</button>
            </div>
          </div>
        </div>
        <p v-else class="muted">还没有任务。到“管理任务与分类”新建，或从下方今日计划开始。</p>
      </section>

      <section class="focus-card">
        <div class="card-head">
          <h2>从今日计划开始</h2>
          <span class="muted small">预计分钟，不是实际时长</span>
        </div>
        <div v-if="planTasks.length" class="plan-list">
          <div v-for="t in planTasks" :key="t.nodeId" class="plan-row">
            <div><b>{{ t.pointName }}</b><small>{{ t.minutes }} 分钟 · 预计值</small></div>
            <button class="chip-btn mini" @click="startFromPlan(t)">开始专注</button>
          </div>
        </div>
        <p v-else class="muted">当前考试没有可用今日计划任务；可在资料/课程里选择考点。</p>
      </section>
    </template>

    <template v-else-if="!activeSession">
      <div class="manage-head">
        <h2>管理任务与分类</h2>
        <button class="chip-btn" @click="view = 'home'">返回专注</button>
      </div>
      <div class="focus-grid">
        <section class="focus-card">
          <div class="card-head">
            <h2>我的任务</h2>
            <button class="chip-btn" @click="showTaskForm = !showTaskForm; editingTask = ''">{{ showTaskForm ? '收起' : '新建任务' }}</button>
          </div>
          <div v-if="showTaskForm" class="mini-form">
            <input v-model="taskTitle" placeholder="任务名称，例如：导数专项" maxlength="120" />
            <div class="form-row">
              <select v-model="taskCategory"><option value="">无分类</option><option v-for="c in categoryOptions" :key="c.id" :value="c.id">{{ c.name }}</option></select>
              <input v-model.number="taskMinutes" type="number" min="1" max="600" /> 分钟
              <button class="chip-btn" @click="saveTask">{{ editingTask ? '保存' : '创建' }}</button>
            </div>
          </div>
          <div class="task-list">
            <div v-for="t in activeTasks" :key="t.id" class="task-row">
              <span class="task-dot" :class="colorClass(t.category_color)"></span>
              <div class="task-main">
                <b>{{ t.title }}</b>
                <small>{{ t.category_name || '无分类' }} · 目标 {{ t.target_minutes }} 分钟 · 累计 {{ fmtMin(t.total_seconds) }}</small>
              </div>
              <button class="text-action" @click="editTask(t)">编辑</button>
              <button class="text-action" @click="completeTask(t)">完成</button>
              <button class="text-action danger" @click="archiveTask(t)">归档</button>
            </div>
            <p v-if="!activeTasks.length" class="muted">还没有任务。</p>
          </div>
        </section>

        <section class="focus-card">
          <div class="card-head">
            <h2>分类</h2>
            <button class="chip-btn ghost" @click="showCategoryForm = !showCategoryForm">{{ showCategoryForm ? '收起' : '+ 分类' }}</button>
          </div>
          <div class="category-bar">
            <span v-for="c in categoryOptions" :key="c.id" class="cat-chip" :class="colorClass(c.color)">
              {{ c.name }}<small>{{ c.task_count }}</small>
              <button aria-label="归档分类" @click="archiveCategory(c.id)">×</button>
            </span>
            <span v-if="!categoryOptions.length" class="muted">还没有分类。</span>
          </div>
          <div v-if="showCategoryForm" class="mini-form">
            <input v-model="categoryName" placeholder="分类名称" maxlength="40" />
            <div class="form-row">
              <button v-for="c in colors" :key="c" class="color-dot" :class="`c-${c}`" :aria-label="c" @click="categoryColor = c"></button>
              <button class="chip-btn" @click="addCategory">创建分类</button>
            </div>
          </div>
        </section>
      </div>
      <p class="muted small">归档任务或分类不会删除历史专注记录；历史里的分类名与任务名保持当时快照。</p>
    </template>


  </div>
</template>

<style scoped>
.focus-page { display: flex; flex-direction: column; gap: 14px; max-width: 1080px; }
.focus-head { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; align-items: flex-end; }
.focus-head h1 { margin: 0; font-size: 26px; color: var(--ink); }
.focus-head p { margin: 4px 0 0; font-size: 12px; color: var(--muted); }
.countdown-card { display: flex; justify-content: space-between; gap: 12px; align-items: center; background: #fff; border: 1px solid #dbe6ff; border-radius: 16px; padding: 16px 18px; }
.countdown-label { font-size: 11px; color: var(--brand); font-weight: 700; }
.countdown-card h2 { margin: 4px 0 0; font-size: 18px; }
.countdown-days { display: flex; align-items: baseline; gap: 4px; color: var(--brand); }
.countdown-days b { font-size: 30px; }
.countdown-days span { font-size: 12px; }
.countdown-days.today b, .countdown-days.ended b, .countdown-days.none b { font-size: 16px; }
.countdown-days.ended { color: #8a96aa; }
.countdown-days.none { color: #9a6200; }
.focus-alert { margin: 0; color: #b42318; background: #fdecee; border-radius: 9px; padding: 9px 12px; font-size: 13px; }
.focus-ok { margin: 0; color: #1f7a4d; background: #eaf7ef; border-radius: 9px; padding: 9px 12px; font-size: 13px; }
.focus-card { background: #fff; border: 1px solid var(--line); border-radius: 16px; padding: 16px; display: flex; flex-direction: column; gap: 12px; }
.timer-card { border-color: #c9d8ff; background: linear-gradient(180deg, #f8faff, #fff); }
.timer-active { display: flex; flex-direction: column; gap: 10px; align-items: center; }
.timer-meta { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; }
.timer-task { font-weight: 700; font-size: 15px; }
.timer-cat { border-radius: 999px; padding: 2px 9px; font-size: 11px; color: #fff; }
.timer-mode { font-size: 11px; color: var(--muted); }
.timer-clock { font-size: 56px; font-weight: 800; letter-spacing: 1px; color: var(--brand); font-variant-numeric: tabular-nums; }
.timer-sub { display: flex; gap: 12px; flex-wrap: wrap; justify-content: center; font-size: 11px; color: var(--muted); }
.timer-actions { display: flex; gap: 8px; flex-wrap: wrap; justify-content: center; }
.timer-tabs { display: flex; gap: 4px; background: #eef4ff; border-radius: 10px; padding: 3px; width: fit-content; }
.timer-tabs button { border: 0; background: transparent; border-radius: 8px; padding: 8px 16px; cursor: pointer; color: #4b5b7a; }
.timer-tabs button.active { background: #fff; color: var(--brand); font-weight: 700; }
.preset-row { display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
.preset-row button { border: 1px solid var(--line); background: #fff; border-radius: 9px; padding: 8px 12px; cursor: pointer; }
.preset-row button.active { border-color: var(--brand); color: var(--brand); background: #eef4ff; font-weight: 700; }
.custom-min { font-size: 12px; color: var(--muted); display: flex; align-items: center; gap: 4px; }
.custom-min input { width: 64px; border: 1px solid var(--line); border-radius: 8px; padding: 7px; }
.start-row { display: flex; gap: 10px; align-items: flex-end; flex-wrap: wrap; }
.start-row label { display: flex; flex-direction: column; gap: 4px; font-size: 11px; color: var(--muted); flex: 1; min-width: 200px; }
.start-row .task-pick { flex-direction: row; align-items: center; gap: 8px; flex: 1; min-width: 0; }
.start-row .task-pick span { flex: none; }
.start-row .task-pick select { flex: 1; min-width: 0; }
.focus-rules { font-size: 12px; line-height: 1.7; color: var(--muted); }
.focus-rules summary { min-height: 44px; display: inline-flex; align-items: center; cursor: pointer; color: #52678f; }
.focus-rules p { margin: 2px 0 0; max-width: 44ch; }
.start-row select, .mini-form input, .mini-form select, .form-row input { border: 1px solid var(--line); border-radius: 9px; padding: 8px 10px; font: inherit; font-size: 13px; background: #fff; }
.primary-btn.big { min-height: 46px; padding: 0 22px; }
.focus-summary { border-top: 1px dashed #dbe6ff; padding-top: 10px; }
.focus-summary h3 { margin: 0 0 4px; font-size: 14px; }
.focus-summary p { margin: 0 0 4px; font-size: 13px; }
.focus-grid { display: grid; grid-template-columns: 1.2fr 1fr; gap: 14px; }
.card-head { display: flex; justify-content: space-between; gap: 8px; align-items: center; flex-wrap: wrap; }
.card-head h2 { margin: 0; font-size: 18px; }
.mini-form { display: flex; flex-direction: column; gap: 6px; border: 1px solid var(--line); border-radius: 10px; padding: 10px; background: #f9fbff; }
.form-row { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.category-bar { display: flex; gap: 6px; flex-wrap: wrap; }
.cat-chip { border-radius: 999px; padding: 3px 9px; font-size: 11px; color: #fff; display: flex; align-items: center; gap: 4px; }
.cat-chip small { opacity: .8; }
.cat-chip button { border: 0; background: transparent; color: inherit; cursor: pointer; padding: 0 0 0 2px; }
.color-dot { width: 24px; height: 24px; border-radius: 50%; border: 2px solid #fff; cursor: pointer; }
.task-list { display: flex; flex-direction: column; gap: 6px; }
.task-row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; border-bottom: 1px dashed #e5ebf7; padding: 7px 0; }
.task-dot { width: 9px; height: 9px; border-radius: 50%; flex: 0 0 auto; }
.task-main { flex: 1; min-width: 150px; display: flex; flex-direction: column; gap: 2px; }
.task-main b { font-size: 13px; } .task-main small { font-size: 11px; color: var(--muted); }
.plan-list { display: flex; flex-direction: column; gap: 6px; }
.plan-row { display: flex; justify-content: space-between; gap: 10px; align-items: center; border: 1px solid var(--line); border-radius: 10px; padding: 9px 10px; background: #fbfdff; }
.plan-row div { display: flex; flex-direction: column; gap: 2px; }
.plan-row small { color: var(--muted); font-size: 11px; }
.c-blue { background: #2f6bff; } .c-pink { background: #e384ab; } .c-purple { background: #a58ae3; } .c-green { background: #5fbf8a; }
.focus-card .c-blue, .focus-card .c-pink, .focus-card .c-purple, .focus-card .c-green { color: #fff; }
.timer-cat.c-blue, .timer-cat.c-pink, .timer-cat.c-purple, .timer-cat.c-green { color: #fff; }
.muted { color: var(--muted); } .small { font-size: 11px; }
.danger { color: #b42318; }
.task-groups { display: flex; flex-direction: column; gap: 14px; }
.task-group { display: flex; flex-direction: column; gap: 4px; }
.group-head { display: flex; align-items: center; gap: 8px; }
.group-head small { font-size: 11px; color: var(--muted); }
.task-progress { height: 5px; border-radius: 999px; background: #edf2fb; overflow: hidden; margin-top: 3px; }
.task-progress i { display: block; height: 100%; background: #2f6bff; border-radius: 999px; }
.manage-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 4px; }
.manage-head h2 { margin: 0; font-size: 19px; }
.custom-min.active { color: var(--brand); font-weight: 700; }
.custom-min.active input { border-color: var(--brand); }
@media (max-width: 760px) {
  .focus-grid { grid-template-columns: 1fr; }
  .timer-clock { font-size: 48px; }
  .focus-head h1 { font-size: 23px; }
  .preset-row button { min-height: 42px; }
  .timer-tabs button { min-height: 42px; }
}
</style>