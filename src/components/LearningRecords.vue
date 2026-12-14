<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import {
  useLearning,
  type EndSummary,
  type LearningNode,
  type LearningStats,
  type NoteVM
} from '../composables/useLearning'
import { useWorkspace } from '../composables/useWorkspace'
import { openStudy } from '../logic/pointRoute'
import {
  COMPANION_PLACEMENTS,
  placementLabel,
  resolvePlacement,
  type CompanionPlacement
} from '../logic/companionPlacement'
import FocusStats from './FocusStats.vue'

const {
  records, endSummary, notes, companion, error,
  loadRecords, endStudy, searchNotes, updateNote, deleteNote, loadCompanion, saveCompanion, recordEvent
} = useLearning()
const { navigate, workspace } = useWorkspace()

function initialRecordsTab(): 'learning' | 'notes' | 'companion' | 'focus' {
  try {
    const v = sessionStorage.getItem('nengkao_records_tab')
    if (v === 'focus' || v === 'notes' || v === 'companion' || v === 'learning') {
      sessionStorage.removeItem('nengkao_records_tab')
      return v
    }
  } catch { /* ignore */ }
  return 'learning'
}
const tab = ref<'learning' | 'notes' | 'companion' | 'focus'>(initialRecordsTab())
const q = ref('')
const kind = ref('')
const actionError = ref('')
const actionOk = ref('')
const finishing = ref(false)
const selectedDate = ref('')
const nickname = ref('小考')
const tone = ref('calm')
const motion = ref('standard')
const placement = ref<CompanionPlacement>('global')
const quiet = ref(false)
const hidden = ref(false)
const editingId = ref('')
const editBody = ref('')

const days = computed(() => records.value?.days || [])
const today = computed(() => records.value?.today || null)
const periodStats = computed(() => records.value?.period || null)
const companionFeeds = computed(() => (companion.value?.feeds || []).slice(0, 20))
const fedTodayCount = computed(() => Number(companion.value?.fed_today_count) || 0)

const summaryState = computed<'none' | 'open' | 'ended'>(() => {
  const declared = records.value?.summary_state
  if (declared === 'open' || declared === 'ended' || declared === 'none') return declared
  if (!endSummary.value) return 'none'
  return endSummary.value.ended_at ? 'ended' : 'open'
})
const canFinish = computed(() => summaryState.value === 'open')
const showSummary = computed(() => summaryState.value !== 'none')
const summaryForDisplay = computed<EndSummary | null>(() => (showSummary.value ? endSummary.value : null))
const summaryPeriodStats = computed(() => summaryForDisplay.value?.period || summaryForDisplay.value?.today || null)
const summaryHasAttempts = computed(() => Number(summaryPeriodStats.value?.attempts) > 0)
const summarySnapshotNote = computed(() => {
  if (summaryState.value !== 'ended' || !summaryForDisplay.value) return ''
  if (summaryForDisplay.value.snapshot_available === true) return ''
  if (summaryForDisplay.value.snapshot_available === false) {
    return '这条历史小结未保存当时的计划，计划与建议暂不展示。'
  }
  return '这条历史小结未保存当时的计划，计划与建议暂不展示。'
})
const nextTasks = computed(() => summaryState.value === 'open' || summaryForDisplay.value?.snapshot_available === true
  ? (summaryForDisplay.value?.next_tasks || []).slice(0, 2) : [])

const todayAttempts = computed(() => Number(today.value?.attempts) || 0)
const studyDays = computed(() => days.value.filter((d) => Number(d.attempts) > 0).length)
const maxDayQuestions = computed(() => Math.max(1, ...days.value.map((d) => Number(d.questions) || 0)))
const selectedDay = computed(() => days.value.find((d) => d.date === selectedDate.value) || null)

const todayDateLabel = computed(() => {
  const date = records.value?.today_date || today.value && (today.value as any).date
  return date ? longDate(date) : ''
})
const rangeLabel = computed(() => {
  const start = records.value?.range_start || days.value[0]?.date
  const end = records.value?.range_end || days.value[days.value.length - 1]?.date
  return start && end ? `${longDate(start)} – ${longDate(end)}` : '近 7 日'
})

function num(value: unknown) {
  const n = Number(value)
  return Number.isFinite(n) ? n : 0
}
function longDate(iso: string) {
  const [, m, d] = iso.split('-').map(Number)
  return m && d ? `${m} 月 ${d} 日` : iso
}
function shortDate(iso: string) {
  const [, m, d] = iso.split('-').map(Number)
  return m && d ? `${m}/${d}` : iso
}
function weekLabel(iso: string) {
  const date = new Date(`${iso}T00:00:00Z`)
  if (Number.isNaN(date.getTime())) return ''
  return `周${'日一二三四五六'[date.getUTCDay()]}`
}
function barHeight(questions: unknown) {
  const value = num(questions)
  if (value <= 0) return 0
  return value / maxDayQuestions.value * 100
}
function selectDay(date: string) {
  // 再次点选同一天收起明细，避免 7 日整段证据长期占屏。
  selectedDate.value = selectedDate.value === date ? '' : date
}
function groupsFor(stats: LearningStats | null | undefined) {
  if (!stats) return []
  return [
    { key: 'independent', label: '独立作答',
      detail: `${num(stats.independent_questions)} 道，答对过 ${num(stats.independent_correct)} 道`,
      definition: '系统内未记录提示或重做；按不同题目统计' },
    { key: 'hint', label: '提示辅助作答',
      detail: `${num(stats.hint_attempts)} 次，其中答对 ${num(stats.hint_correct)} 次`,
      definition: '提示后的作答次数，不是查看提示的次数' },
    { key: 'redo', label: '重做作答',
      detail: `${num(stats.redo_attempts)} 次，其中答对 ${num(stats.redo_correct)} 次`,
      definition: '看过解析或重新作答，不计入独立答对' },
    { key: 'legacy', label: '历史未区分',
      detail: `${num(stats.legacy_attempts)} 条`,
      definition: '旧记录未保存作答方式，不计入独立掌握证据' }
  ]
}
function groupNodes(nodes?: LearningNode[]) {
  const groups: { key: string; material: string; nodes: LearningNode[] }[] = []
  for (const node of nodes || []) {
    const key = node.material_id || node.material_filename || 'unknown'
    let group = groups.find((item) => item.key === key)
    if (!group) {
      group = { key, material: node.material_filename || '', nodes: [] }
      groups.push(group)
    }
    group.nodes.push(node)
  }
  return groups
}
function windowRange(summary: EndSummary | null) {
  if (!summary) return '未记录'
  if (!summary.started_at) return summary.ended_at ? fmtLocal(summary.ended_at) : '开始时间未记录'
  const start = fmtLocal(summary.started_at)
  const end = summary.ended_at ? fmtLocal(summary.ended_at) : '进行中'
  return `${start} → ${end}`
}

function fmtLocal(iso?: string | null) {
  if (!iso) return '—'
  const normalized = /[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + 'Z'
  return new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(normalized))
}
function fmtClock(iso?: string | null) {
  if (!iso) return ''
  const normalized = /[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + 'Z'
  return new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(normalized))
}
function milestoneLabel(m: any) {
  const labels: Record<string, string> = {
    first_note: '第一次整理笔记',
    first_answer: '第一次完成作答',
    learning_event: '继续学习',
    focus_complete: '完成一次专注',
    rest: '主动休息',
    comeback: '回来继续'
  }
  return labels[m?.type] || '学习纪念'
}
function milestoneText(m: any) {
  const when = m?.created_at ? fmtLocal(m.created_at) : ''
  return when ? `${milestoneLabel(m)} · ${when}` : milestoneLabel(m)
}
function feedTitle(f: any) {
  return f?.title || f?.meta?.title || f?.meta?.node_title || '知识点'
}
function feedMaterial(f: any) {
  return f?.material_filename || f?.meta?.material_filename || ''
}
function feedPage(f: any) {
  const page = f?.page_no ?? f?.meta?.page_no
  return Number.isFinite(Number(page)) ? Number(page) : null
}
function feedNodeId(f: any) {
  return f?.node_id || f?.meta?.node_id || ''
}
function feedMaterialId(f: any) {
  return f?.material_id || f?.meta?.material_id || ''
}
function feedKey(f: any) {
  const direct = f?.dedupe_key || f?.fed_at || f?.created_at
  return direct || `${f?.node_id || ''}:${f?.fed_date || ''}`
}
function feedDate(f: any) {
  return f?.fed_at || f?.created_at || ''
}
function openFeed(f: any) {
  const materialId = feedMaterialId(f)
  const nodeId = feedNodeId(f)
  if (!materialId || !nodeId || f?.source_available === false) return
  openStudy({ materialId, nodeId, pageNo: feedPage(f) || 1, tab: 'practice', source: 'records-feed' })
}
function choosePlacement(value: CompanionPlacement) {
  const previous = placement.value
  placement.value = value
  if (value === 'hidden') hidden.value = true
  else if (previous === 'hidden') hidden.value = false
}
function openPractice() {
  navigate('practice')
  window.dispatchEvent(new CustomEvent('nengkao:practice-tab', { detail: 'practice' }))
}
function openMistakes() {
  navigate('practice')
  window.dispatchEvent(new CustomEvent('nengkao:practice-tab', { detail: 'mistakes' }))
}
function openNextTask(t: any) {
  if (!t?.materialId || !t?.nodeId) return
  openStudy({ materialId: t.materialId, nodeId: t.nodeId, tab: 'practice', source: 'records-summary' })
}

onMounted(async () => {
  window.addEventListener('nengkao:records-tab', onRecordsTab)
  window.addEventListener('hashchange', onReenter)
  document.addEventListener('visibilitychange', onReenter)
  await loadRecords(7)
  await searchNotes()
  const p = await loadCompanion()
  if (p) {
    nickname.value = p.nickname
    tone.value = p.appearance?.tone || 'calm'
    motion.value = p.prefs?.motion || 'standard'
    placement.value = resolvePlacement(p)
    quiet.value = p.quiet
    hidden.value = p.hidden
  }
})

function clearMsg() { actionError.value = ''; actionOk.value = '' }
function onRecordsTab(e: Event) {
  const detail = (e as CustomEvent).detail
  if (detail === 'focus' || detail === 'notes' || detail === 'companion' || detail === 'learning') {
    tab.value = detail
    try { sessionStorage.removeItem('nengkao_records_tab') } catch { /* ignore */ }
  }
}
onBeforeUnmount(() => {
  window.removeEventListener('nengkao:records-tab', onRecordsTab)
  window.removeEventListener('hashchange', onReenter)
  document.removeEventListener('visibilitychange', onReenter)
})
function onReenter() {
  if (workspace.value !== 'records' || document.hidden) return
  void loadRecords(7)
}
async function doSearch() { clearMsg(); try { await searchNotes(q.value, kind.value) } catch (e: any) { actionError.value = e?.message || '搜索失败' } }
async function finish() {
  clearMsg()
  if (finishing.value) return
  finishing.value = true
  try {
    const result = await endStudy()
    await loadRecords(7)
    actionOk.value = result?.already_ended ? '本次学习已结束，记录已恢复。' : '本次学习小结已保存。'
  } catch (e: any) {
    actionError.value = e?.message || '结束本次学习失败'
    await loadRecords(7)
  } finally {
    finishing.value = false
  }
}
async function saveProfile() {
  clearMsg()
  try {
    const prefs = {
      ...(companion.value?.prefs || {}),
      motion: motion.value,
      placement: placement.value
    }
    const nextHidden = placement.value === 'hidden' ? true : hidden.value
    await saveCompanion({
      nickname: nickname.value,
      appearance: { theme: 'whale', tone: tone.value },
      prefs,
      quiet: quiet.value,
      hidden: nextHidden
    })
    hidden.value = nextHidden
    actionOk.value = `小考设置已保存；陪伴范围：${placementLabel(placement.value)}`
  } catch (e: any) { actionError.value = e?.message || '保存小考设置失败，输入已保留' }
}
async function takeRest() {
  clearMsg()
  try {
    await recordEvent('rest', 'client', { source: 'records' })
    actionOk.value = '已记录一次主动休息；休息不计分、不惩罚。'
    await loadCompanion()
  } catch (e: any) { actionError.value = e?.message || '休息记录失败' }
}
function openNode(n: LearningNode) { openStudy({ materialId: n.material_id, nodeId: n.node_id, pageNo: n.page_no, tab: 'practice', source: 'records' }) }
function openNote(n: NoteVM) { openStudy({ materialId: n.material_id, nodeId: n.node_id, pageNo: n.page_no || 1, tab: 'notes', source: 'records' }) }
function edit(n: NoteVM) { editingId.value = n.id; editBody.value = n.body }
async function saveEdit() {
  clearMsg()
  try {
    await updateNote(editingId.value, { body: editBody.value })
    editingId.value = ''
    await searchNotes(q.value, kind.value)
    actionOk.value = '笔记已更新'
  } catch (e: any) { actionError.value = e?.message || '修改失败，输入已保留' }
}
async function remove(n: NoteVM) {
  clearMsg()
  try { await deleteNote(n.id); await searchNotes(q.value, kind.value) } catch (e: any) { actionError.value = e?.message || '删除失败' }
}
</script>

<template>
  <div class="records-page">
    <header class="records-head">
      <div>
        <h1>学习记录</h1>
        <p>全部学习记录按北京时间统计，不随当前考试切换。</p>
        <details class="scope-details">
          <summary>统计口径</summary>
          <p>“独立答对过”指本期曾独立答对的不同题目，不是正确率；独立作答的分母是独立作答题目数。提示辅助与重做按作答次数分开记录，历史记录未区分作答方式。专注时长来自「专注」页，和作答题数分开统计。</p>
        </details>
      </div>
    </header>
    <nav class="records-tabs" aria-label="记录子页面">
      <button :class="{ active: tab === 'learning' }" @click="tab = 'learning'">学习记录</button>
      <button :class="{ active: tab === 'notes' }" @click="tab = 'notes'">笔记与收藏</button>
      <button :class="{ active: tab === 'companion' }" @click="tab = 'companion'">小考设置</button>
      <button :class="{ active: tab === 'focus' }" @click="tab = 'focus'">专注统计</button>
    </nav>
    <p v-if="error" class="records-error" role="alert">{{ error }}</p>
    <p v-if="actionError" class="records-error" role="alert">{{ actionError }}</p>
    <p v-if="actionOk" class="records-ok">{{ actionOk }}</p>

    <template v-if="tab === 'learning'">
      <section class="today-snapshot" aria-label="今天">
        <header class="section-head">
          <div>
            <h2>今天的作答</h2>
          </div>
          <span class="range-label">{{ todayDateLabel }}</span>
        </header>
        <template v-if="today && todayAttempts > 0">
          <div class="snapshot-facts">
            <div class="snap-fact"><b>{{ today.questions }}</b><span>道 · 不同题目</span></div>
            <div class="snap-fact"><b>{{ today.independent_correct }}</b><span>道 · 独立答对过</span></div>
            <div class="snap-fact"><b>{{ today.wrong }}</b><span>次 · 答错记录</span></div>
          </div>
          <p class="snapshot-line">提示辅助作答 {{ today.hint_attempts }} 次，答对 {{ today.hint_correct }} 次；重做作答 {{ today.redo_attempts }} 次，答对 {{ today.redo_correct }} 次；历史未区分 {{ today.legacy_attempts }} 条。</p>
          <button v-if="Number(today.wrong) > 0" class="text-action action-row" @click="openMistakes">有 {{ today.wrong }} 次答错记录 → 去回顾错题</button>
          <button v-else class="text-action action-row" @click="openPractice">继续练习 →</button>
        </template>
        <p v-else-if="today" class="empty-note">今天还没有作答。<button class="text-action" @click="openPractice">去练习一道 →</button></p>
        <p v-else class="empty-note">今日记录尚未读取，请稍候或重新进入。</p>
      </section>

      <section class="week-block" aria-label="近七日">
        <header class="section-head">
          <div>
            <h2>近 7 日</h2>
          </div>
          <span class="range-label">{{ rangeLabel }}<template v-if="records?.as_of"> · 截至 {{ fmtClock(records.as_of) }}</template></span>
        </header>
        <p class="chart-key">整柱为练习题数，深蓝部分为其中独立答对过的题数。点选日期查看明细。</p>
        <div class="day-chart" role="group" aria-label="近 7 日每天练习的不同题目数">
          <button
            v-for="d in days"
            :key="d.date"
            class="day-col"
            :class="{ selected: selectedDay?.date === d.date }"
            :aria-label="`${d.date}，${d.questions} 道不同题目，其中独立答对过 ${d.independent_correct} 道`"
            :aria-pressed="selectedDay?.date === d.date"
            @click="selectDay(d.date)"
          >
            <span class="day-count">{{ d.questions }}</span>
            <span class="day-track"><i :style="{ height: barHeight(d.questions) + '%' }"></i><i class="independent" :style="{height: barHeight(d.independent_correct)+'%'}"></i></span>
            <span class="day-week">{{ weekLabel(d.date) }}</span>
            <span class="day-date">{{ shortDate(d.date) }}</span>
          </button>
        </div>
        <p v-if="periodStats && Number(periodStats.questions) > 0" class="period-summary">
          共 <b>{{ periodStats.questions }}</b> 道不同题目，独立答对过 <b>{{ periodStats.independent_correct }}</b> 道，<b>{{ studyDays }}</b> 天有作答。
        </p>
        <p v-else-if="periodStats" class="muted small">近 7 日还没有作答。</p>
        <p v-else class="muted small">整段汇总暂不可用，请刷新重试。</p>
        <div v-if="selectedDay" class="day-detail">
          <header><b>{{ selectedDay.date }}</b><span>{{ selectedDay.questions }} 道不同题目</span></header>
          <template v-if="Number(selectedDay.attempts) > 0">
            <div class="evidence-strip compact">
              <div v-for="g in groupsFor(selectedDay)" :key="g.key" class="evidence-group">
                <div class="evidence-line"><span class="evidence-label">{{ g.label }}</span><span>{{ g.detail }}</span></div>
                <p class="evidence-def">{{ g.definition }}</p>
              </div>
            </div>
            <p class="quiet-line">
              <span>答错记录 {{ selectedDay.wrong }} 次</span>
              <span>本期订正 {{ selectedDay.resolved }} 题</span>
            </p>
            <div v-if="selectedDay.nodes?.length" class="node-groups">
              <div v-for="group in groupNodes(selectedDay.nodes)" :key="group.key" class="node-group">
                <p class="node-material">{{ group.material || '未标注资料' }}</p>
                <div v-for="n in group.nodes" :key="n.node_id" class="node-row">
                  <span class="node-title">{{ n.node_title }}</span>
                  <span class="node-page">第 {{ n.page_no }} 页</span>
                  <button class="node-go" @click="openNode(n)">去练 <span aria-hidden="true">→</span></button>
                </div>
              </div>
            </div>
          </template>
          <p v-else class="muted">这一天没有作答。</p>
        </div>
      </section>

      <section v-if="showSummary" class="summary-band tide-band" aria-label="本次学习小结">
        <header class="summary-head">
          <div>
            <h2>本次小结</h2>
          </div>
          <span class="state-pill">
            <i class="dot" :class="{ live: summaryState === 'open' }"></i>{{ summaryState === 'open' ? '统计中' : '已结束' }}
          </span>
        </header>
        <p class="window-line">{{ windowRange(summaryForDisplay) }} · 北京时间</p>
        <p v-if="summarySnapshotNote" class="muted small">{{ summarySnapshotNote }}</p>
        <template v-if="summaryHasAttempts && summaryPeriodStats">
          <p class="narrative">练了 <b>{{ summaryPeriodStats.questions }}</b> 道不同题目，独立答对过 <b>{{ summaryPeriodStats.independent_correct }}</b> 道</p>
          <details class="evidence-details">
            <summary>分类证据</summary>
            <div class="evidence-strip compact">
              <div v-for="g in groupsFor(summaryPeriodStats)" :key="g.key" class="evidence-group">
                <div class="evidence-line"><span class="evidence-label">{{ g.label }}</span><span>{{ g.detail }}</span></div>
                <p class="evidence-def">{{ g.definition }}</p>
              </div>
            </div>
            <p class="quiet-line">
              <span>答错记录 {{ summaryPeriodStats.wrong }} 次</span>
              <span>本期订正 {{ summaryPeriodStats.resolved }} 题（含提示/重做，非独立掌握证明）</span>
            </p>
            <div v-if="summaryPeriodStats.nodes?.length" class="node-groups">
              <div v-for="group in groupNodes(summaryPeriodStats.nodes)" :key="group.key" class="node-group">
                <p class="node-material">{{ group.material || '未标注资料' }}</p>
                <div v-for="n in group.nodes" :key="n.node_id" class="node-row">
                  <span class="node-title">{{ n.node_title }}</span>
                  <span class="node-page">第 {{ n.page_no }} 页</span>
                  <span class="status-pill"><i class="dot known"></i>本次练过</span>
                  <button class="node-go" @click="openNode(n)">去练 <span aria-hidden="true">→</span></button>
                </div>
              </div>
            </div>
          </details>
        </template>
        <p v-else class="empty-note">本次窗口还没有作答{{ summaryState === 'open' ? '，结束后会保存这段小结。' : '。' }}</p>
        <div v-if="nextTasks.length" class="next-steps">
          <h3>接下来可以继续</h3>
          <button
            v-for="t in nextTasks"
            :key="(t.nodeId || '') + (t.materialId || '') + (t.pointName || t.title || '')"
            class="next-task"
            :disabled="!t.nodeId || !t.materialId"
            @click="openNextTask(t)"
          >
            <span>{{ t.pointName || t.title || '继续练习' }}</span>
            <small><template v-if="t.minutes !== undefined && t.minutes !== null">{{ t.minutes }} 分钟 · 预计</template><template v-else>预计分钟未记录</template></small>
          </button>
        </div>
        <div class="summary-actions">
          <button v-if="canFinish" class="primary-btn record-finish" :disabled="finishing" @click="finish">
            {{ finishing ? '正在结束…' : '结束本次学习' }}
          </button>
          <button v-else-if="!summaryHasAttempts" class="text-action" @click="openPractice">去练习一道 →</button>
        </div>
      </section>
    </template>

    <template v-else-if="tab === 'notes'">
      <section class="record-section">
        <div class="notes-toolbar">
          <h2>我的笔记与收藏</h2>
          <div class="notes-search">
            <input v-model="q" type="search" placeholder="搜索知识点评/来源/笔记内容" @keyup.enter="doSearch" />
            <select v-model="kind" @change="doSearch"><option value="">全部</option><option value="note">笔记</option><option value="favorite">收藏</option></select>
            <button class="text-action" @click="doSearch">搜索</button>
          </div>
        </div>
        <p class="muted small">只搜索本人笔记与收藏；个人笔记不进入公共课程；来源撤回后保留文字但原页/引用会明确不可用。</p>
        <div v-if="notes.length" class="note-list">
          <article v-for="n in notes" :key="n.id" class="note-item">
            <div class="note-title">
              <span class="link-like" @click="n.source_available !== false && openNote(n)">{{ n.node_title || '（来源不可用）' }}</span>
              <span class="note-kind" :class="n.kind">{{ n.kind === 'favorite' ? '收藏' : '笔记' }}</span>
              <span v-if="n.source_available !== false" class="muted">{{ n.material_filename }} · 第 {{ n.page_no }} 页</span>
              <span v-else class="source-warn">{{ n.source_warning }}</span>
            </div>
            <template v-if="editingId === n.id">
              <textarea v-model="editBody" rows="3"></textarea>
              <div class="note-actions"><button class="text-action" @click="saveEdit">保存</button><button class="text-action" @click="editingId=''">取消</button></div>
            </template>
            <template v-else>
              <p v-if="n.body" class="note-body">{{ n.body }}</p>
              <p v-if="n.quote && n.source_available !== false" class="note-quote">“{{ n.quote }}”</p>
              <div class="note-actions">
                <button v-if="n.kind === 'note' && n.source_available !== false" class="text-action" @click="edit(n)">编辑</button>
                <button class="text-action danger" @click="remove(n)">删除</button>
              </div>
            </template>
          </article>
        </div>
        <p v-else class="muted">还没有笔记。打开任意知识点，在“笔记”页签里记录。</p>
      </section>
    </template>

    <template v-else-if="tab === 'companion'">
      <section class="record-section companion-card">
        <h2>小考设置与纪念</h2>
        <p class="muted">陪伴成长与成绩、掌握度分开存储；真实笔记/作答/休息由服务端确认后生成纪念，重复请求不增加。</p>
        <div class="companion-form">
          <label>昵称<input v-model="nickname" maxlength="32" /></label>
          <label>外观语气<select v-model="tone"><option value="calm">安静</option><option value="standard">标准</option><option value="lively">活泼</option></select></label>
          <label>动效偏好<select v-model="motion"><option value="standard">标准</option><option value="reduce">减少动态</option><option value="off">关闭动效</option></select></label>
          <fieldset class="placement-field">
            <legend>陪伴范围</legend>
            <label v-for="option in COMPANION_PLACEMENTS" :key="option.value" class="placement-option" :class="{ active: placement === option.value }">
              <input
                type="radio"
                name="companion-placement"
                :value="option.value"
                :checked="placement === option.value"
                :data-testid="'placement-' + option.value"
                @change="choosePlacement(option.value)"
              />
              <span><b>{{ option.label }}</b><small>{{ option.summary }}</small></span>
            </label>
            <p class="placement-note">只在能考网页内显示，不覆盖其他软件；模拟作答或交卷期间会临时隐藏，结束后自动恢复，不改写这里的偏好。</p>
          </fieldset>
          <label class="check"><input v-model="quiet" type="checkbox" />安静陪伴（不主动说话）</label>
          <label class="check"><input v-model="hidden" type="checkbox" :disabled="placement === 'hidden'" />暂时收起小考（范围仍为{{ placementLabel(placement) }}）</label>
          <div class="companion-actions"><button class="primary-btn" data-testid="companion-save" @click="saveProfile">保存设置</button><button class="text-action" @click="takeRest">一起休息一下</button></div>
        </div>
        <div class="feed-summary">
          <div><span>今天投喂知识气泡</span><b>{{ fedTodayCount }}</b></div>
          <p>投喂只记录陪伴互动，不写入作答、错题、掌握度、计划或成绩；同一天同一知识点由服务端去重。</p>
        </div>
        <div v-if="companionFeeds.length" class="feed-history">
          <h3>最近投喂</h3>
          <ul>
            <li v-for="f in companionFeeds" :key="feedKey(f)">
              <button class="feed-title" :disabled="f.source_available === false || !feedNodeId(f)" @click="openFeed(f)">{{ feedTitle(f) }}</button>
              <span class="feed-meta">{{ feedMaterial(f) || (f.source_available === false ? '来源已不可用' : '材料已撤回') }}<template v-if="feedPage(f)"> · 第 {{ feedPage(f) }} 页</template></span>
              <span v-if="feedDate(f)" class="feed-date">{{ fmtLocal(feedDate(f)) }}</span>
              <span v-else-if="f.note" class="feed-meta">{{ f.note }}</span>
            </li>
          </ul>
        </div>
        <div v-if="companion?.milestones?.length" class="milestones"><h3>阶段纪念</h3><span v-for="m in companion.milestones" :key="m.dedupe_key" class="milestone">{{ milestoneText(m) }}</span></div>
        <p v-else class="muted">完成真实学习步骤后，这里会出现阶段纪念。</p>
      </section>
    </template>

    <template v-else>
      <FocusStats :active="tab === 'focus'" />
      <section class="record-section record-footnote">
        <h2>专注口径</h2>
        <p class="muted">专注时长来自服务端计时，按北京时间自然周分组；它与学习作答题数、计划预计分钟分开统计，不代表注意力或学习效果。今日没有专注数据时显示 0，可从「专注」页开始一次；进行中的专注结束后才计入。</p>
      </section>
    </template>
  </div>
</template>

<style scoped>
.records-page { display: flex; flex-direction: column; gap: 22px; max-width: 1040px; }
.records-head { display: flex; justify-content: space-between; gap: 20px; align-items: flex-end; flex-wrap: wrap; }
.records-head h1 { margin: 2px 0 6px; font-size: 30px; line-height: 1.25; letter-spacing: -.02em; }
.records-head p { margin: 0; font-size: 13px; line-height: 1.65; color: var(--muted); max-width: 68ch; }
.scope-kicker { display: inline-block; font-size: 12px; color: #6b5a92; letter-spacing: .04em; }
.scope-details { margin-top: 8px; font-size: 12px; line-height: 1.7; color: var(--muted); }
.scope-details summary { min-height: 44px; display: inline-flex; align-items: center; cursor: pointer; color: #5b4a82; }
.scope-details p { margin: 2px 0 0; max-width: 72ch; }
.record-finish { width: auto; max-width: 240px; flex: none; min-height: 48px; padding: 0 20px; }
.records-error { color: #b42318; background: #fdecee; border-radius: 9px; padding: 9px 12px; font-size: 13px; margin: 0; }
.records-ok { color: #1f7a4d; background: #eaf7ef; border-radius: 8px; padding: 8px 10px; font-size: 12px; margin: 0; }
.eyebrow { display: block; font-size: 12px; line-height: 1.6; color: var(--muted); }
.section-head { display: flex; justify-content: space-between; align-items: flex-end; gap: 12px 20px; flex-wrap: wrap; }
.section-head h2, .summary-head h2 { margin: 2px 0 0; font-size: 20px; line-height: 1.35; }
.range-label { font-size: 12px; color: var(--muted); }
.today-block, .week-block { display: flex; flex-direction: column; gap: 16px; }
.today-block { padding-bottom: 4px; }
.today-snapshot { display: flex; flex-direction: column; gap: 12px; }
.snapshot-facts { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.snap-fact { display: flex; flex-direction: column; gap: 2px; padding: 12px 14px; background: var(--recessed, #f4f6fb); border-radius: 10px; }
.snap-fact b { font-size: 24px; line-height: 1.2; font-weight: 650; color: var(--ink); font-variant-numeric: tabular-nums; }
.snap-fact span { font-size: 12px; color: var(--muted); }
.snapshot-line { margin: 0; font-size: 12px; line-height: 1.7; color: var(--muted); }
.week-block { border-top: 1px solid var(--line); padding-top: 24px; }
.narrative { margin: 2px 0 0; font-size: 19px; line-height: 1.65; color: var(--ink); }
.narrative b { font-size: 23px; font-weight: 650; color: #294781; font-variant-numeric: tabular-nums; }
.evidence-strip { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 10px; }
.evidence-group { background: var(--recessed, #f4f6fb); border-radius: 10px; padding: 12px 14px; min-width: 0; }
.evidence-label { display: flex; align-items: center; gap: 6px; font-size: 12px; color: #4b5a70; }
.evidence-dot { width: 7px; height: 7px; border-radius: 50%; background: #365fc1; flex: none; }
.evidence-dot.assisted { background: #b07d2f; }
.evidence-dot.legacy { background: #8b93a7; }
.evidence-count { margin: 6px 0 4px; display: flex; align-items: baseline; gap: 5px; }
.evidence-count b { font-size: 22px; line-height: 1.2; font-weight: 650; color: var(--ink); font-variant-numeric: tabular-nums; }
.evidence-count span { font-size: 12px; color: var(--muted); }
.evidence-none { margin: 6px 0 4px; font-size: 12px; color: var(--muted); }
.evidence-secondary { margin: 0 0 4px; font-size: 12px; color: #4b5a70; }
.evidence-def { margin: 0; font-size: 11px; line-height: 1.55; color: var(--muted); }
.evidence-details { border-top: 1px solid #cfdbee; padding-top: 4px; }
.evidence-details > summary { display: inline-flex; align-items: center; min-height: 44px; padding-right: 6px; cursor: pointer; font-size: 13px; color: #3f5680; }
.evidence-details[open] { display: flex; flex-direction: column; gap: 12px; }
.quiet-line { margin: 0; display: flex; gap: 4px 16px; flex-wrap: wrap; font-size: 12px; line-height: 1.6; color: var(--muted); }
.action-row { align-self: flex-start; margin-top: 2px; color: #45659a; }
.empty-note { margin: 0; padding: 10px 0; font-size: 15px; color: var(--muted); line-height: 1.7; }
.empty-note .text-action { margin-left: 4px; }
.node-groups { display: flex; flex-direction: column; gap: 10px; border-top: 1px solid var(--line); padding-top: 14px; }
.node-group { display: flex; flex-direction: column; }
.node-material { margin: 0; padding: 4px 0; font-size: 12px; color: var(--muted); overflow-wrap: anywhere; }
.node-row { display: flex; align-items: center; gap: 8px 10px; min-height: 44px; padding: 4px 0; border-bottom: 1px solid #edf0f6; flex-wrap: wrap; }
.node-row:last-child { border-bottom: 0; }
.node-title { font-size: 14px; line-height: 1.5; color: var(--ink); overflow-wrap: anywhere; }
.node-page { font-size: 12px; color: var(--muted); }
.node-go { border: 0; background: transparent; color: #45659a; font-size: 13px; min-height: 44px; padding: 6px 2px; margin-left: auto; white-space: nowrap; }
.node-go:hover { color: #2d4f8f; text-decoration: underline; text-underline-offset: 3px; }
.status-pill { display: inline-flex; align-items: center; gap: 5px; font-size: 11px; color: #5b6b83; background: #eef1f7; border-radius: 999px; padding: 2px 8px; white-space: nowrap; }
.status-pill .dot { width: 5px; height: 5px; border-radius: 50%; background: #7d8ba1; }
.day-chart { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 8px; align-items: end; padding: 4px 0 0; }
.day-col { display: flex; flex-direction: column; align-items: center; gap: 5px; border: 0; background: transparent; border-radius: 8px; padding: 8px 4px 6px; min-height: 144px; color: var(--ink); }
.day-col:hover { background: #f4f6fb; }
.day-col.selected { background: #eef2fa; }
.day-count { font-size: 12px; font-weight: 650; color: #4b5a70; font-variant-numeric: tabular-nums; }
.day-track { width: 100%; max-width: 26px; height: 92px; background: transparent; border-radius: 0; border-bottom: 1px solid var(--line); box-sizing: border-box; display: flex; align-items: flex-end; overflow: hidden; }
.chart-key{color:#536884;font-size:13px;line-height:1.6}
.day-track{position:relative}
.day-track i { position:absolute;bottom:0;left:0;display: block; width: 100%; background: #8ba6d1; border-radius: 4px 4px 0 0; transition: height .2s ease; }
.day-track i{background:#cbdef6}
.day-track i.independent{background:#365fc1}
.day-col.selected{box-shadow:inset 0 -3px #365fc1}
.day-week { font-size: 11px; color: #5b6b83; }
.day-date { font-size: 10px; color: var(--muted); font-variant-numeric: tabular-nums; }
.period-summary { margin: 2px 0 0; font-size: 14px; line-height: 1.7; color: #4b5a70; }
.period-summary b { font-size: 17px; color: var(--ink); font-variant-numeric: tabular-nums; }
.day-detail { background: var(--recessed, #f4f6fb); border-radius: 10px; padding: 14px 16px; display: flex; flex-direction: column; gap: 10px; }
.day-detail > header { display: flex; justify-content: space-between; gap: 10px; align-items: baseline; flex-wrap: wrap; font-size: 13px; }
.day-detail > header b { font-size: 14px; }
.day-detail > header span { color: var(--muted); font-size: 12px; }
.evidence-strip.compact .evidence-group { background: #fff; }
.evidence-strip.compact .evidence-count b { font-size: 19px; }
.summary-band { padding: 20px 22px 22px; display: flex; flex-direction: column; gap: 12px; }
.summary-actions { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; padding-top: 4px; }
.summary-head { display: flex; justify-content: space-between; align-items: flex-start; gap: 12px; flex-wrap: wrap; }
.summary-head .eyebrow { color: #4f6790; }
.state-pill { display: inline-flex; align-items: center; gap: 6px; font-size: 12px; color: #46618e; background: #f7faff; border-radius: 999px; padding: 3px 10px; }
.state-pill .dot { width: 6px; height: 6px; border-radius: 50%; background: #8a99b0; }
.state-pill .dot.live { background: #4b7fc4; }
.window-line { margin: 0; font-size: 12px; line-height: 1.6; color: #52678f; }
.summary-band .narrative b { color: #2b416b; }
.summary-band .evidence-group { background: #f7faff; }
.summary-action { align-self: flex-start; }
.next-steps { border-top: 1px solid #cfdbee; padding-top: 14px; display: flex; flex-direction: column; gap: 2px; }
.next-steps h3 { margin: 0 0 4px; font-size: 13px; color: #3f5680; font-weight: 600; }
.next-task { display: flex; justify-content: space-between; gap: 12px; align-items: baseline; min-height: 48px; padding: 10px 2px; border: 0; border-bottom: 1px solid #d8e2f1; background: transparent; color: #294781; text-align: left; }
.next-task:last-child { border-bottom: 0; }
.next-task:hover { color: #1f3c7a; }
.next-task span { font-size: 14px; line-height: 1.5; overflow-wrap: anywhere; }
.next-task small { font-size: 12px; color: #5c7294; white-space: nowrap; }
.next-task:disabled { color: #7d8ba1; }
.record-section { border-top: 1px solid var(--line); padding: 24px 0 4px; display: flex; flex-direction: column; gap: 10px; }
.record-section h2 { margin: 0; font-size: 19px; }
.record-footnote { border-top: 0; padding-top: 4px; }
.notes-toolbar { display: flex; justify-content: space-between; gap: 10px; align-items: flex-end; flex-wrap: wrap; }
.notes-search { display: flex; gap: 6px; flex-wrap: wrap; }
.notes-search input, .notes-search select, .companion-form input, .companion-form select, .note-item textarea { border: 1px solid var(--line); border-radius: 8px; padding: 8px 10px; font: inherit; font-size: 13px; background: #fff; }
.small { font-size: 11px; line-height: 1.6; }
.note-list { display: flex; flex-direction: column; gap: 2px; }
.note-item { border: 1px solid var(--line); border-radius: 10px; padding: 12px 14px; background: #fff; margin-top: 8px; }
.note-title { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; font-size: 12px; }
.link-like { border: 0; background: none; color: var(--brand); font-weight: 650; cursor: pointer; font-size: 13px; }
.note-kind { border-radius: 999px; padding: 1px 8px; background: var(--brand-soft); color: var(--brand); font-size: 11px; font-weight: 650; }
.note-kind.favorite { background: #fdf1dc; color: #9a6200; }
.source-warn { color: #9a6200; background: #fdf1dc; border-radius: 6px; padding: 1px 6px; font-size: 11px; }
.note-body { margin: 6px 0 4px; font-size: 13px; line-height: 1.7; white-space: pre-wrap; }
.note-quote { margin: 0; color: #48537a; font-size: 12px; background: #edf1f8; border-radius: 8px; padding: 10px 12px; }
.note-actions { display: flex; gap: 10px; margin-top: 6px; }
.danger { color: #a33c42; }
.companion-form { display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 12px; }
.companion-form label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); }
.companion-form .check { flex-direction: row; align-items: center; gap: 6px; }
.companion-actions { grid-column: 1 / -1; display: flex; gap: 10px; flex-wrap: wrap; align-items: center; }
.placement-field { grid-column: 1 / -1; border: 1px solid var(--line); border-radius: 12px; padding: 12px; margin: 0; display: grid; grid-template-columns: repeat(3, minmax(0, 1fr)); gap: 8px; background: #fff; }
.placement-field legend { padding: 0 6px; font-size: 12px; color: var(--muted); }
.placement-option { flex-direction: row !important; align-items: flex-start; gap: 8px; border: 1px solid var(--line); border-radius: 10px; padding: 10px; cursor: pointer; background: #fbfcff; color: var(--ink); }
.placement-option.active { border-color: #9db2e8; background: #eef3ff; }
.placement-option input { margin-top: 2px; accent-color: var(--brand); }
.placement-option span { display: flex; flex-direction: column; gap: 3px; min-width: 0; }
.placement-option b { font-size: 13px; }
.placement-option small { font-size: 11px; line-height: 1.55; color: var(--muted); }
.placement-note { grid-column: 1 / -1; margin: 2px 0 0; font-size: 11px; line-height: 1.6; color: var(--muted); }
.feed-summary { margin-top: 14px; display: flex; gap: 16px; align-items: flex-start; border-top: 1px solid var(--line); padding-top: 14px; }
.feed-summary > div { display: flex; flex-direction: column; gap: 2px; min-width: 96px; }
.feed-summary span { font-size: 11px; color: var(--muted); }
.feed-summary b { font-size: 22px; color: var(--ink); }
.feed-summary p { margin: 0; font-size: 12px; line-height: 1.65; color: var(--muted); }
.feed-history h3 { margin: 0 0 6px; font-size: 13px; }
.feed-history ul { list-style: none; margin: 0; padding: 0; }
.feed-history li { display: flex; gap: 8px; align-items: baseline; flex-wrap: wrap; padding: 7px 0; border-bottom: 1px solid #edf0f6; font-size: 12px; }
.feed-history li:last-child { border-bottom: 0; }
.feed-title { border: 0; background: none; padding: 0; color: var(--brand); font-size: 13px; font-weight: 650; cursor: pointer; text-align: left; min-height: 32px; }
.feed-title:disabled { color: var(--muted); cursor: default; }
.feed-meta { color: var(--muted); }
.feed-date { color: var(--muted); margin-left: auto; font-variant-numeric: tabular-nums; }
.milestones { margin-top: 10px; display: flex; gap: 8px; flex-wrap: wrap; align-items: center; }
.milestones h3 { margin: 0 8px 0 0; font-size: 13px; }
.milestone { font-size: 11px; background: #eef1f8; border-radius: 999px; padding: 2px 9px; color: #48537a; }

@media (max-width: 760px) {
  .records-head { align-items: flex-start; }
  .records-head h1 { font-size: 26px; }
  .record-finish { width: auto; max-width: 240px; }
  .snapshot-facts { gap: 8px; }
  .snap-fact { padding: 10px 10px; }
  .snap-fact b { font-size: 21px; }
  .summary-band { padding: 18px 16px 20px; }
  .narrative { font-size: 17px; }
  .narrative b { font-size: 21px; }
  .evidence-strip { grid-template-columns: 1fr; gap: 8px; }
  .evidence-group { display: grid; grid-template-columns: 1fr auto; column-gap: 12px; align-items: baseline; padding: 10px 12px; }
  .evidence-label { grid-column: 1; }
  .evidence-count { grid-column: 2; margin: 0; }
  .evidence-secondary, .evidence-def { grid-column: 1 / -1; }
  .evidence-def { margin-top: 2px; }
  .day-chart { gap: 4px; }
  .day-col { padding: 6px 2px 4px; min-height: 136px; }
  .day-track { height: 84px; max-width: 22px; }
  .node-row { gap: 4px 8px; }
  .node-go { margin-left: 0; }
  .companion-form { grid-template-columns: 1fr; }
  .placement-field { grid-template-columns: 1fr; }
  .feed-summary { flex-direction: column; gap: 8px; }
}

.evidence-strip.compact { display: flex; flex-direction: column; gap: 0; }
.evidence-strip.compact .evidence-group { display: block; padding: 10px 0; background: transparent; border: 0; border-bottom: 1px solid var(--line); border-radius: 0; }
.evidence-strip.compact .evidence-group:last-child { border-bottom: 0; }
.evidence-line { display: flex; flex-wrap: wrap; justify-content: space-between; gap: 4px 16px; font-size: 13px; line-height: 1.6; }
.evidence-line .evidence-label { font-weight: 600; color: var(--ink); }
.evidence-line + .evidence-def { margin: 4px 0 0; font-size: 12px; }
.day-week, .day-date { font-size: 12px; }
.records-head .scope-details summary { min-height: 44px; }
</style>
