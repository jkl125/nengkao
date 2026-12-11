<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useFocus, type FocusSessionVM } from '../composables/useFocus'

const props = withDefaults(defineProps<{ active?: boolean }>(), { active: true })

const { stats, error, loadStats } = useFocus()
const loading = ref(false)
const loadError = ref('')
const weekStart = ref('')
// 连续翻周时，只有最后一次请求能更新局部周范围与 loading。
let loadSeq = 0

function fmtSec(seconds: unknown) {
  const s = Math.max(0, Math.round(Number(seconds) || 0))
  const h = Math.floor(s / 3600)
  const m = Math.floor((s % 3600) / 60)
  if (h) return m ? `${h} 小时 ${m} 分` : `${h} 小时`
  if (s < 60) return `${s} 秒`
  return `${m} 分钟`
}
function bjToday() {
  const parts = new Intl.DateTimeFormat('en-CA', { timeZone: 'Asia/Shanghai', year: 'numeric', month: '2-digit', day: '2-digit' }).formatToParts(new Date())
  const get = (type: string) => parts.find((p) => p.type === type)?.value || ''
  return `${get('year')}-${get('month')}-${get('day')}`
}
function shiftIso(iso: string, days: number) {
  const date = new Date(`${iso}T00:00:00Z`)
  date.setUTCDate(date.getUTCDate() + days)
  return date.toISOString().slice(0, 10)
}
function mondayOf(iso: string) {
  const date = new Date(`${iso}T00:00:00Z`)
  const offset = (date.getUTCDay() + 6) % 7
  date.setUTCDate(date.getUTCDate() - offset)
  return date.toISOString().slice(0, 10)
}
function longDate(iso?: string | null) {
  if (!iso) return '—'
  const [, m, d] = iso.split('-').map(Number)
  return m && d ? `${m} 月 ${d} 日` : iso
}
function shortDate(iso?: string) {
  if (!iso) return ''
  const [, m, d] = iso.split('-').map(Number)
  return m && d ? `${m}/${d}` : iso
}
function weekdayOf(iso?: string) {
  if (!iso) return ''
  const date = new Date(`${iso}T00:00:00Z`)
  if (Number.isNaN(date.getTime())) return ''
  return `周${'日一二三四五六'[date.getUTCDay()]}`
}
function shiftWeek(days: number) {
  if (!stats.value) return
  void load(shiftIso(stats.value.week_start, days))
}
async function load(start = '') {
  const seq = ++loadSeq
  loading.value = true
  loadError.value = ''
  try {
    const data = await loadStats(start)
    if (seq !== loadSeq) return
    weekStart.value = data?.week_start || ''
  } catch (e: any) {
    if (seq !== loadSeq) return
    loadError.value = e?.message || '统计暂时无法加载，请重试'
  } finally {
    // 旧请求的 finally 不能提前解除最新请求的加载态。
    if (seq === loadSeq) loading.value = false
  }
}
function goCurrent() { void load('') }
function onReenter() {
  if (props.active && !document.hidden) void load(weekStart.value)
}
onMounted(() => {
  void load()
  window.addEventListener('hashchange', onReenter)
  document.addEventListener('visibilitychange', onReenter)
})
watch(() => props.active, (value) => { if (value) void load(weekStart.value) })
onBeforeUnmount(() => {
  window.removeEventListener('hashchange', onReenter)
  document.removeEventListener('visibilitychange', onReenter)
})

function sessionTime(iso?: string | null) {
  if (!iso) return '—'
  return new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + 'Z'))
}
function clock(iso?: string | null) {
  if (!iso) return ''
  return new Intl.DateTimeFormat('zh-CN', { timeZone: 'Asia/Shanghai', hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date(/[zZ]|[+-]\d\d:\d\d$/.test(iso) ? iso : iso + 'Z'))
}
function periodSeconds(s: FocusSessionVM): number | null {
  return typeof s.period_seconds === 'number' && Number.isFinite(s.period_seconds) ? s.period_seconds : null
}
const weekEnd = computed(() => stats.value?.week_end || (stats.value?.week_start ? shiftIso(stats.value.week_start, 6) : ''))
const rangeLabel = computed(() => stats.value ? `${longDate(stats.value.week_start)} – ${longDate(weekEnd.value)}` : '所选周')
const isCurrentWeek = computed(() => !!stats.value && stats.value.week_start === mondayOf(stats.value.today_date || bjToday()))
const periodAvailable = computed(() => !stats.value?.sessions?.length || stats.value.sessions.some((s) => typeof s.period_seconds === 'number'))
const maxDay = computed(() => Math.max(1, ...(stats.value?.days || []).map((d) => Number(d.seconds) || 0)))
const maxCat = computed(() => Math.max(1, Number(stats.value?.week_seconds) || 0))
const hasWeekData = computed(() => (Number(stats.value?.week_seconds) || 0) > 0)
</script>

<template>
  <section class="focus-stat-page" aria-label="专注统计">
    <header class="focus-stat-head">
      <div>
        <h2>专注统计</h2>
        <p class="muted">按北京时间自然周统计。实际专注、计划预计与学习作答题数分开记录；进行中的专注结束后才计入。</p>
        <details class="focus-scope">
          <summary>统计口径</summary>
          <p>只统计已结束的专注；跨周会话按所选周内的实际时长计入，会话明细另列整次总计。计划分钟是专注目标，不是实际专注时长，也不代表学习效果。</p>
        </details>
      </div>
      <div class="week-nav" aria-label="选择周">
        <button class="week-arrow" aria-label="上一周" :disabled="loading || !stats" @click="shiftWeek(-7)">‹</button>
        <span class="week-range">{{ rangeLabel }}</span>
        <button class="week-arrow" aria-label="下一周" :disabled="loading || !stats" @click="shiftWeek(7)">›</button>
        <button v-if="stats && !isCurrentWeek" class="text-action week-current" @click="goCurrent">回到本周</button>
      </div>
    </header>
    <p v-if="loadError || error" class="focus-error" role="alert">{{ loadError || error }} <button class="text-action" @click="load(weekStart)">重试</button></p>
    <p v-if="loading" class="muted">正在加载专注统计…</p>
    <template v-else-if="stats">
      <div class="focus-facts">
        <div class="fact">
          <span class="fact-label"><i class="fact-dot today"></i>今天</span>
          <b>{{ fmtSec(stats.today_seconds) }}</b>
          <small>{{ stats.today_sessions }} 次已结束 · 不随翻周变化</small>
        </div>
        <div class="fact">
          <span class="fact-label"><i class="fact-dot"></i>所选周</span>
          <b>{{ fmtSec(stats.week_seconds) }}</b>
          <small>{{ stats.week_sessions }} 次已结束 · {{ rangeLabel }}</small>
        </div>
      </div>
      <p class="planned-note">专注目标：所选周计划 {{ stats.planned_minutes }} 分钟（按范围分摊），不是学习计划预算，也不是实际专注时长。<template v-if="stats.as_of"> · 统计截至 {{ clock(stats.as_of) }}</template></p>
      <p class="task-note">当前任务：{{ stats.tasks.active ?? '—' }} 个进行中 · {{ stats.tasks.completed ?? '—' }} 个完成 · {{ stats.tasks.archived ?? '—' }} 个归档。任务状态与所选周无关。</p>

      <div class="focus-columns">
        <div class="focus-panel">
          <div class="block-head">
            <h3>所选周每日</h3>
            <span class="muted small">实际专注时长</span>
          </div>
          <div class="week-chart" role="img" :aria-label="`${rangeLabel}每日实际专注时长`">
            <div v-for="d in stats.days" :key="d.date" class="day-col" :aria-label="`${d.date}，${d.sessions} 次，${fmtSec(d.seconds)}`">
              <span class="day-value">{{ d.seconds > 0 ? fmtSec(d.seconds) : '0' }}</span>
              <div class="day-track"><span class="day-fill" :style="{ height: `${d.seconds > 0 ? Math.max(4, Math.round((d.seconds / maxDay) * 100)) : 0}%` }"></span></div>
              <span class="day-week">{{ weekdayOf(d.date) }}</span>
              <span class="day-date">{{ shortDate(d.date) }}</span>
            </div>
          </div>
          <p v-if="!hasWeekData" class="muted small">所选周还没有已结束的专注。完成一次专注后会显示在这里。</p>
        </div>

        <div class="focus-panel">
          <div class="block-head">
            <h3>分类分布</h3>
            <span class="muted small">分母为所选周总时长</span>
          </div>
          <div v-if="hasWeekData && stats.categories.length" class="focus-cat-list">
            <div v-for="c in stats.categories" :key="c.name" class="focus-cat-row">
              <span class="focus-cat-dot" :class="`c-${c.color}`"></span>
              <span class="focus-cat-name">{{ c.name }}</span>
              <span class="focus-cat-count">{{ fmtSec(c.seconds) }} / 共 {{ fmtSec(stats.week_seconds) }}</span>
              <div class="focus-cat-bar"><i :style="{ width: `${Math.max(2, Math.round((c.seconds / maxCat) * 100))}%` }"></i></div>
            </div>
          </div>
          <p v-else class="muted small">{{ hasWeekData ? '所选周暂无分类专注记录。' : '所选周总时长为 0，暂不显示分类占比。' }}</p>
        </div>
      </div>

      <div class="focus-sessions">
        <div class="block-head">
          <h3>会话明细</h3>
          <span class="muted small">跨周会话分别列出计入时长和整次时长</span>
        </div>
        <p v-if="!periodAvailable" class="muted small">这条旧记录没有保存范围时长，明细只显示整次时长。</p>
        <div v-if="stats.sessions.length" class="session-list">
          <div v-for="s in stats.sessions" :key="s.id" class="focus-session-row">
            <div class="session-title">
              <b>{{ s.task_title || '专注' }}</b>
              <span class="status-pill">{{ s.category_name || '未分类' }}</span>
            </div>
            <div class="session-numbers">
              <span v-if="periodSeconds(s) !== null" class="session-primary">所选周计入 {{ fmtSec(periodSeconds(s)) }}</span>
              <span v-else class="session-primary">未保存所选周计入时长</span>
              <span class="session-total">整次实际 {{ fmtSec(s.actual_seconds) }} · 专注目标 {{ Math.round((s.target_seconds || 0) / 60) }} 分钟</span>
              <span class="session-time">{{ sessionTime(s.finished_at) }}</span>
            </div>
          </div>
        </div>
        <p v-else class="muted">所选周暂无已完成专注会话；进行中的专注结束后才计入。</p>
      </div>
    </template>
  </section>
</template>

<style scoped>
.focus-stat-page { display: flex; flex-direction: column; gap: 18px; border-top: 1px solid var(--line); padding-top: 24px; }
.focus-stat-head { width: 100%; box-sizing: border-box; display: flex; justify-content: space-between; gap: 16px; flex-wrap: wrap; align-items: flex-start; }
.focus-eyebrow { display: block; font-size: 12px; color: #3d6b58; }
.focus-stat-head > div:first-child { flex: 1 1 300px; min-width: 0; }
.focus-stat-head h2 { margin: 2px 0 5px; font-size: 20px; line-height: 1.35; }
.focus-stat-head p { margin: 0; font-size: 12px; line-height: 1.65; max-width: 62ch; }
.focus-scope { margin-top: 6px; font-size: 11px; line-height: 1.7; color: var(--muted); }
.focus-scope summary { min-height: 44px; display: inline-flex; align-items: center; cursor: pointer; color: #3f5c74; padding-right: 4px; }
.focus-scope p { margin: 2px 0 0; max-width: 66ch; }
.week-nav { display: flex; align-items: center; gap: 2px; flex-wrap: wrap; }
.week-arrow { min-width: 44px; min-height: 44px; border: 0; border-radius: 8px; background: transparent; color: #45659a; font-size: 20px; line-height: 1; }
.week-arrow:hover { background: #eef2fa; }
.week-range { font-size: 13px; color: #3f5680; min-width: 112px; text-align: center; font-variant-numeric: tabular-nums; }
.week-current { min-height: 44px; }
.focus-error { margin: 0; color: #b42318; background: #fdecee; padding: 8px 10px; border-radius: 8px; font-size: 12px; }
.focus-facts { display: grid; grid-template-columns: repeat(2, minmax(0, 1fr)); gap: 12px; }
.fact { background: #f4f6fb; border-radius: 10px; padding: 14px 16px; display: flex; flex-direction: column; gap: 4px; }
.fact-label { display: flex; align-items: center; gap: 6px; font-size: 12px; color: #4b5a70; }
.fact-dot { width: 6px; height: 6px; border-radius: 50%; background: #5d7fb3; }
.fact-dot.today { background: #3d6b58; }
.fact b { font-size: 24px; line-height: 1.25; font-weight: 650; color: var(--ink); font-variant-numeric: tabular-nums; }
.fact small { font-size: 11px; color: var(--muted); line-height: 1.5; }
.planned-note, .task-note { margin: -4px 0 0; font-size: 11px; line-height: 1.7; color: var(--muted); }
.focus-columns { display: grid; grid-template-columns: 1.15fr 1fr; gap: 24px; border-top: 1px solid var(--line); padding-top: 18px; }
.focus-panel { display: flex; flex-direction: column; gap: 10px; min-width: 0; }
.block-head { display: flex; justify-content: space-between; gap: 10px; align-items: baseline; flex-wrap: wrap; }
.block-head h3 { margin: 0; font-size: 14px; }
.small { font-size: 11px; line-height: 1.55; }
.week-chart { display: grid; grid-template-columns: repeat(7, minmax(0, 1fr)); gap: 6px; align-items: end; height: 140px; }
.day-col { display: flex; flex-direction: column; align-items: center; gap: 4px; height: 100%; }
.day-value { font-size: 10px; color: #4b5a70; white-space: nowrap; font-variant-numeric: tabular-nums; }
.day-track { flex: 1; width: 100%; max-width: 26px; background: transparent; border-radius: 0; border-bottom: 1px solid var(--line); box-sizing: border-box; display: flex; align-items: flex-end; overflow: hidden; }
.day-fill { display: block; width: 100%; background: #8ba6d1; border-radius: 4px 4px 0 0; }
.day-week { font-size: 10px; color: #5b6b83; }
.day-date { font-size: 10px; color: var(--muted); font-variant-numeric: tabular-nums; }
.focus-cat-list { display: flex; flex-direction: column; gap: 12px; }
.focus-cat-row { display: grid; grid-template-columns: 8px minmax(70px, 1fr) auto; gap: 8px 10px; align-items: center; font-size: 12px; }
.focus-cat-dot { width: 8px; height: 8px; border-radius: 50%; }
.focus-cat-name { color: var(--ink); overflow: hidden; text-overflow: ellipsis; white-space: nowrap; }
.focus-cat-count { color: #4b5a70; white-space: nowrap; font-variant-numeric: tabular-nums; }
.focus-cat-bar { grid-column: 1 / -1; height: 6px; border-radius: 999px; background: #eef1f7; overflow: hidden; }
.focus-cat-bar i { display: block; height: 100%; background: #8ba6d1; border-radius: 999px; }
.c-blue { background: #5d7fb3; } .c-pink { background: #c27f95; } .c-purple { background: #9581c4; } .c-green { background: #6aa18a; }
.focus-sessions { display: flex; flex-direction: column; gap: 10px; border-top: 1px solid var(--line); padding-top: 18px; }
.session-list { display: flex; flex-direction: column; }
.focus-session-row { display: flex; justify-content: space-between; gap: 10px 18px; align-items: baseline; padding: 12px 0; border-bottom: 1px solid #edf0f6; flex-wrap: wrap; }
.focus-session-row:last-child { border-bottom: 0; }
.session-title { display: flex; align-items: center; gap: 8px; min-width: 0; flex-wrap: wrap; }
.session-title b { font-size: 14px; line-height: 1.5; overflow-wrap: anywhere; }
.status-pill { display: inline-flex; align-items: center; font-size: 11px; color: #5b6b83; background: #eef1f7; border-radius: 999px; padding: 2px 8px; white-space: nowrap; }
.session-numbers { display: flex; align-items: baseline; gap: 4px 14px; flex-wrap: wrap; font-size: 12px; color: var(--muted); text-align: right; }
.session-primary { color: #3f5680; font-variant-numeric: tabular-nums; }
.session-total { font-variant-numeric: tabular-nums; }
.session-time { font-variant-numeric: tabular-nums; }
@media (max-width: 760px) {
  .focus-stat-head { display: block; }
  .focus-stat-head > div:first-child { width: 100%; }
  .focus-stat-head > .week-nav { margin-top: 12px; }
  .focus-stat-page { padding-top: 18px; }
  .focus-facts { grid-template-columns: 1fr; }
  .focus-columns { grid-template-columns: 1fr; gap: 20px; }
  .week-nav { width: 100%; justify-content: space-between; }
  .week-arrow { min-width: 44px; }
  .week-chart { height: 132px; gap: 3px; }
  .day-track { max-width: 22px; }
  .session-numbers { text-align: left; }
}

.day-value, .day-week, .day-date { font-size: 12px; }
.focus-scope summary { min-height: 44px; display: flex; align-items: center; cursor: pointer; }
.focus-scope p { margin: 0; }
</style>
