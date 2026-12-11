<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref } from 'vue'
import NodePractice from './NodePractice.vue'
import MaterialAssistant from './MaterialAssistant.vue'
import PdfPagePreview from './PdfPagePreview.vue'
import NotesPanel from './NotesPanel.vue'
import { useLearning } from '../composables/useLearning'
import { apiFetch, openMap, readMapState, readPointLink, ensureSession, type StudyTab } from '../logic/pointRoute'
import { useAccount } from '../composables/useAccount'
import { statusClass, statusLabel } from '../logic/status'

interface PointState {
  material: { id: string; filename: string; page_count: number; is_owner?: boolean; course_id?: string | null }
  nodes: any[]
  pages: { page_no: number; text: string }[]
  share?: any
}

const { status } = useAccount()
const { startStudySession, createNote } = useLearning()
const sourceFavorite = ref('')
let sessionStarted = false
const tab = ref<StudyTab>(readPointLink().tab || 'practice')
const link = ref(readPointLink())
const state = ref<PointState | null>(null)
const node = ref<any | null>(null)
const loading = ref(false)
const error = ref('')
let seq = 0

const pageText = computed(() => {
  if (!state.value || !node.value) return ''
  const p = state.value.pages.find((x) => x.page_no === node.value?.page_no)
  return p?.text || ''
})

const backLink = computed(() => ({
  examId: link.value.examId,
  courseId: link.value.courseId || state.value?.material.course_id || undefined,
  materialId: link.value.materialId,
  nodeId: link.value.nodeId,
  source: link.value.source,
}))

async function load() {
  const mine = ++seq
  link.value = readPointLink()
  tab.value = link.value.tab || 'practice'
  error.value = ''
  loading.value = true
  state.value = null
  node.value = null
  const mid = link.value.materialId
  const nid = link.value.nodeId
  if (!mid || !nid) {
    error.value = '这个链接缺少 materialId 或 nodeId，无法定位知识点。请返回知识地图重新选择。'
    loading.value = false
    return
  }
  try {
    await ensureSession()
    const r = await apiFetch(`/api/materials/${mid}/state`)
    if (!r.ok) {
      if (r.status === 404) throw new Error('这份材料不存在或你没有访问权限。')
      let detail = r.status === 409 ? '共享范围尚未确认，暂时不能读取该材料。' : '加载知识点失败。'
      try {
        const j = await r.json()
        if (j?.detail && /[\u4e00-\u9fa5]/.test(String(j.detail))) detail = j.detail
      } catch {
        /* ignore */
      }
      throw new Error(detail)
    }
    const data = (await r.json()) as PointState
    if (mine !== seq) return
    const found = data.nodes.find((n) => n.id === nid)
    if (!found) {
      throw new Error('这个知识点可能已被删除或不再属于当前材料，请返回地图重新选择。')
    }
    state.value = data
    node.value = found
    if (link.value.pageNo && !found.page_no) found.page_no = link.value.pageNo
    if (!sessionStarted) {
      sessionStarted = true
      void startStudySession()
    }
  } catch (e: any) {
    if (mine !== seq) return
    error.value = e?.message || '加载知识点失败'
  } finally {
    if (mine === seq) loading.value = false
  }
}

function goBack() {
  const scope = status.value.username || 'guest'
  const saved = readMapState(scope)
  const graph = saved?.graph
  openMap({
    ...backLink.value,
    view: saved?.view,
    graphScale: graph?.scale,
    graphPanX: graph?.panX,
    graphPanY: graph?.panY,
  })
}

function goPrev() {
  if (window.history.length > 1) window.history.back()
  else goBack()
}

function updateTabUrl(next: StudyTab) {
  const raw = window.location.hash.replace(/^#\/?/, '')
  const [path, query = ''] = raw.split('?')
  const params = new URLSearchParams(query)
  params.set('tab', next)
  window.history.replaceState(null, '', `#/${path}?${params.toString()}`)
}

function switchTab(next: StudyTab) {
  tab.value = next
  updateTabUrl(next)
}

async function refreshPoint() {
  const mid = link.value.materialId
  const nid = link.value.nodeId
  if (!mid || !nid) return
  const my = ++seq
  try {
    const r = await apiFetch(`/api/materials/${mid}/state`)
    if (my !== seq) return
    if (link.value.materialId !== mid || link.value.nodeId !== nid) return
    if (!r.ok) return
    const data = (await r.json()) as PointState
    const found = data.nodes.find((n) => n.id === nid)
    if (found) {
      state.value = data
      node.value = found
    }
  } catch {
    /* 保留当前页面，下次刷新再取 */
  }
}

function onAnswered() {
  void refreshPoint()
}

async function favoriteQuote() {
  if (!link.value.materialId || !link.value.nodeId || !node.value) return
  sourceFavorite.value = ''
  try {
    await createNote({
      materialId: link.value.materialId,
      nodeId: link.value.nodeId,
      pageNo: node.value.page_no,
      quote: node.value.evidence_quote || '',
      body: '',
      kind: 'favorite',
      refType: 'quote'
    })
    sourceFavorite.value = '已收藏这段原文引用'
  } catch (e: any) {
    sourceFavorite.value = e?.message || '收藏原文失败'
  }
}

function onAssistantMode(event: Event) {
  const detail = (event as CustomEvent).detail || {}
  if (detail.materialId && detail.materialId !== link.value.materialId) return
  if (detail.nodeId && detail.nodeId !== link.value.nodeId) return
  tab.value = 'assistant'
  updateTabUrl('assistant')
}

function onHashChange() {
  if (window.location.hash.startsWith('#/study')) void load()
}

onMounted(() => {
  void load()
  window.addEventListener('hashchange', onHashChange)
  window.addEventListener('nengkao:assistant-mode', onAssistantMode)
})
onBeforeUnmount(() => {
  window.removeEventListener('hashchange', onHashChange)
  window.removeEventListener('nengkao:assistant-mode', onAssistantMode)
})
</script>

<template>
  <section class="study-page">
    <header class="study-head">
      <button class="study-back" @click="goBack">← 返回知识地图</button>
      <div v-if="node" class="study-title">
        <div class="study-breadcrumb">
          {{ state?.material.filename }} · 第 {{ node.page_no }} 页
          <span v-if="!state?.material.is_owner" class="study-share">共享材料</span>
        </div>
        <h1>{{ node.title }}</h1>
        <div class="study-meta">
          <span class="status-badge" :class="statusClass(node.status)">{{ statusLabel(node.status) }}</span>
          <span class="muted">最近练习：{{ node.last_practiced_at || '暂无' }}</span>
          <span v-if="node.independent_correct != null" class="muted">独立答对 {{ node.independent_correct }} 道不同题目</span>
        </div>
        <p v-if="node.evidence" class="study-evidence">依据：{{ node.evidence }}</p>
      </div>
    </header>

    <p v-if="loading" class="study-note">正在加载知识点…</p>

    <div v-else-if="error" class="study-error" role="alert">
      <h2>无法打开这个知识点</h2>
      <p>{{ error }}</p>
      <div class="study-error-actions">
        <button class="primary-btn" @click="goBack">返回知识地图</button>
        <button class="chip-btn ghost" @click="goPrev">返回上一页</button>
      </div>
    </div>

    <template v-else-if="node && state">
      <nav class="study-tabs" aria-label="知识点学习方式">
        <button :class="{ active: tab === 'practice' }" @click="switchTab('practice')">练习</button>
        <button :class="{ active: tab === 'source' }" @click="switchTab('source')">原文</button>
        <button :class="{ active: tab === 'assistant' }" @click="switchTab('assistant')">学习助手</button>
        <button :class="{ active: tab === 'notes' }" @click="switchTab('notes')">笔记</button>
      </nav>

      <div v-show="tab === 'practice'" class="study-panel">
        <NodePractice
          :material-id="state.material.id"
          :node-id="node.id"
          :node-title="node.title"
          :page-no="node.page_no"
          :evidence-quote="node.evidence_quote || ''"
          :node-status="node.status"
          :legacy="Boolean(node.legacy_point_id)"
          with-hint
          @answered="onAnswered"
        />
      </div>

      <div v-show="tab === 'source'" class="study-panel">
        <div class="study-source-head">
          <div>
            <h2>原文 · 第 {{ node.page_no }} 页</h2>
            <p class="muted">来自 {{ state.material.filename }}，共 {{ state.material.page_count }} 页。页码按原 PDF 物理页码。</p>
          </div>
          <PdfPagePreview :material-id="state.material.id" :page-no="node.page_no" />
        </div>
        <div v-if="node.evidence_quote" class="source-quote-row">
          <blockquote class="quote">“{{ node.evidence_quote }}”</blockquote>
          <button class="chip-btn mini" @click="favoriteQuote">收藏这段原文</button>
        </div>
        <p v-if="sourceFavorite" class="study-note">{{ sourceFavorite }}</p>
        <details v-if="pageText" class="study-page-text" open>
          <summary>本页文字</summary>
          <pre>{{ pageText }}</pre>
        </details>
        <p v-else class="muted">这一页没有可用文字，可打开原页图片查看。</p>
      </div>

      <div v-show="tab === 'assistant'" class="study-panel">
        <p class="study-note">助手只根据这份材料回答，不直接改变掌握度；模拟考试进行中，该考点的提问、提示与讲解会按后端规则关闭。</p>
        <MaterialAssistant
          :material-id="state.material.id"
          :node-id="node.id"
          :node-title="node.title"
          :page-no="node.page_no"
        />
      </div>

      <div v-show="tab === 'notes'" class="study-panel">
        <NotesPanel
          :material-id="state.material.id"
          :node-id="node.id"
          :page-no="node.page_no"
          :node-title="node.title"
          :evidence-quote="node.evidence_quote || ''"
        />
      </div>
    </template>
  </section>
</template>

<style scoped>
.study-page { display: flex; flex-direction: column; gap: 14px; max-width: 1040px; }
.study-head { display: flex; flex-direction: column; gap: 10px; }
.study-back { align-self: flex-start; border: 1px solid var(--line); background: #fff; color: var(--brand); border-radius: 9px; padding: 8px 12px; font-size: 13px; cursor: pointer; min-height: 40px; }
.study-title h1 { margin: 6px 0 4px; font-size: 26px; line-height: 1.3; }
.study-breadcrumb { font-size: 12px; color: var(--muted); }
.study-share { margin-left: 6px; color: #9a6200; background: #fdf1dc; border-radius: 6px; padding: 1px 6px; }
.study-meta { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; font-size: 12px; }
.study-evidence { margin: 6px 0 0; color: #48537a; font-size: 14px; line-height: 1.7; }
.study-tabs { display: flex; gap: 4px; background: #eef1f8; border-radius: 12px; padding: 4px; width: fit-content; }
.study-tabs button { border: 0; background: transparent; padding: 9px 18px; border-radius: 9px; font-size: 14px; color: #555f78; cursor: pointer; min-height: 40px; }
.study-tabs button.active { background: #fff; color: var(--brand); font-weight: 700; box-shadow: 0 2px 6px rgba(31, 41, 82, 0.08); }
.study-panel { border: 1px solid var(--line); border-radius: 14px; padding: 14px 16px; background: #fbfcff; }
.study-source-head { display: flex; justify-content: space-between; gap: 12px; flex-wrap: wrap; align-items: flex-start; }
.study-source-head h2 { margin: 0 0 4px; font-size: 17px; }
.source-quote-row { display: flex; gap: 10px; align-items: flex-start; flex-wrap: wrap; }
.study-page-text { margin-top: 12px; }
.study-page-text summary { cursor: pointer; font-size: 12px; color: var(--muted); }
.study-page-text pre { white-space: pre-wrap; font-family: inherit; font-size: 13px; line-height: 1.75; color: #3d4863; max-height: 380px; overflow: auto; background: #fff; border-radius: 9px; padding: 12px; margin: 8px 0 0; }
.study-note { font-size: 12px; color: #555f78; background: #f9fbff; border-radius: 9px; padding: 9px 12px; margin: 0; }
.study-error { border: 1px solid #f2b6bc; background: #fff7f7; border-radius: 12px; padding: 16px; }
.study-error h2 { margin: 0 0 6px; font-size: 18px; }
.study-error p { margin: 0 0 12px; color: #8a2b2b; font-size: 13px; }
.study-error-actions { display: flex; gap: 8px; flex-wrap: wrap; }
@media (max-width: 720px) {
  .study-title h1 { font-size: 21px; }
  .study-tabs { width: 100%; }
  .study-tabs button { flex: 1; min-height: 44px; }
  .study-panel { padding: 12px; }
}
</style>