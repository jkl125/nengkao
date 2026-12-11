<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { useMaterials } from '../composables/useMaterials'
import type { AssistantMessageVM } from '../composables/useMaterials'
import PdfPagePreview from './PdfPagePreview.vue'
import { useLearning } from '../composables/useLearning'

const props = defineProps<{
  materialId: string
  nodeId: string
  nodeTitle: string
  pageNo: number
  questionId?: string | null
}>()

const { listAssistant, askAssistant } = useMaterials()
const messages = ref<AssistantMessageVM[]>([])
const mode = ref<'ask' | 'hint' | 'explain'>('ask')
const question = ref('')
const explanation = ref('')
const hintLevel = ref(1)
const loading = ref(false)
const loadingHistory = ref(false)
const error = ref('')
const lastAsked = ref('')
const listEl = ref<HTMLElement | null>(null)
const rootEl = ref<HTMLElement | null>(null)
const targetQuestionId = ref<string | null>(null)
const { createNote } = useLearning()
const favoriteTip = ref('')

const modeLabel = computed(() => {
  if (mode.value === 'hint') return '学习提示（非正式解析）'
  if (mode.value === 'explain') return '学习建议（不计入掌握度）'
  return '自由提问'
})

async function load() {
  loadingHistory.value = true
  error.value = ''
  try {
    messages.value = await listAssistant(props.materialId, props.nodeId)
  } catch (e: any) {
    error.value = e?.message || '读取历史失败'
  } finally {
    loadingHistory.value = false
  }
}

async function favoriteMessage(m: any) {
  favoriteTip.value = ''
  const citations = m.citations || m.detail?.citations || []
  const citation = citations.length ? citations[0] : null
  try {
    await createNote({
      materialId: props.materialId,
      nodeId: props.nodeId,
      pageNo: citation?.page_no || props.pageNo,
      quote: citation?.quote || '',
      body: m.content || '',
      kind: 'favorite',
      refType: 'assistant'
    })
    favoriteTip.value = citation ? '已收藏这条回答（含对应引用页）' : '已收藏这条回答（无引用页）'
  } catch (e: any) {
    favoriteTip.value = e?.message || '收藏回答失败'
  }
}

function setMode(next: 'ask' | 'hint' | 'explain') {
  mode.value = next
  error.value = ''
}

function scrollToBottom() {
  void nextTick(() => {
    listEl.value?.scrollTo({ top: listEl.value.scrollHeight, behavior: 'smooth' })
  })
}

async function ask() {
  const q = (lastAsked.value || question.value).trim()
  if (!q || loading.value) return
  lastAsked.value = q
  loading.value = true
  error.value = ''
  try {
    const data = await askAssistant(props.materialId, props.nodeId, q, 'ask')
    messages.value = data.messages
    question.value = ''
    lastAsked.value = ''
    scrollToBottom()
  } catch (e: any) {
    error.value = e?.message || '回答失败，可重试。'
  } finally {
    loading.value = false
  }
}

async function requestHint(level = hintLevel.value) {
  if (loading.value) return
  hintLevel.value = Math.max(1, Math.min(3, level))
  loading.value = true
  error.value = ''
  try {
    const data = await askAssistant(
      props.materialId,
      props.nodeId,
      '',
      'hint',
      hintLevel.value,
      targetQuestionId.value || props.questionId || null
    )
    messages.value = data.messages
    scrollToBottom()
  } catch (e: any) {
    error.value = e?.message || '提示生成失败，可重试。'
  } finally {
    loading.value = false
  }
}

function moreHint() {
  if (hintLevel.value >= 3) return
  void requestHint(hintLevel.value + 1)
}

async function submitExplain() {
  const text = explanation.value.trim()
  if (!text || loading.value) return
  loading.value = true
  error.value = ''
  try {
    const data = await askAssistant(props.materialId, props.nodeId, text, 'explain')
    messages.value = data.messages
    explanation.value = ''
    scrollToBottom()
  } catch (e: any) {
    error.value = e?.message || '反馈生成失败，可重试。'
  } finally {
    loading.value = false
  }
}

function onAssistantMode(event: Event) {
  const info = (event as CustomEvent).detail || {}
  if (info.materialId && info.materialId !== props.materialId) return
  if (info.nodeId && info.nodeId !== props.nodeId) return
  if (info.questionId) targetQuestionId.value = info.questionId
  setMode(info.mode === 'explain' ? 'explain' : info.mode === 'ask' ? 'ask' : 'hint')
  rootEl.value?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

onMounted(() => {
  load()
  window.addEventListener('nengkao:assistant-mode', onAssistantMode)
})
onBeforeUnmount(() => window.removeEventListener('nengkao:assistant-mode', onAssistantMode))
watch(() => [props.materialId, props.nodeId], () => {
  targetQuestionId.value = null
  load()
})
</script>

<template>
  <div ref="rootEl" class="assistant-box">
    <div class="assistant-head">
      <b>材料学习助手</b>
      <span class="muted">仅依据《材料》第 {{ pageNo }} 页及全文</span>
      <PdfPagePreview :material-id="materialId" :page-no="pageNo" />
    </div>

    <div class="assistant-tabs">
      <button class="chip-btn mini" :class="{ active: mode === 'ask' }" @click="setMode('ask')">自由提问</button>
      <button class="chip-btn mini" :class="{ active: mode === 'hint' }" @click="setMode('hint')">学习提示</button>
      <button class="chip-btn mini" :class="{ active: mode === 'explain' }" @click="setMode('explain')">我来讲一遍</button>
      <span class="assistant-mode-tag">{{ modeLabel }}</span>
    </div>

    <div v-if="mode === 'hint'" class="assistant-panel hint-panel">
      <div class="assistant-panel-note">
        学习提示只针对当前题目提供思考方向和原文依据，不是正式答题解析，不显示正确选项或完整答案。
      </div>
      <div v-if="targetQuestionId" class="assistant-panel-note">
        当前提示已关联你正在作答的这道题；使用提示后答对不会计入“独立答对”。
      </div>
      <div class="assistant-panel-actions">
        <button class="primary-btn" :disabled="loading" @click="requestHint(1)">
          {{ loading ? '生成中…' : hintLevel === 1 ? '给我一点提示' : `重新从第 1 级提示` }}
        </button>
        <button class="chip-btn" :disabled="loading || hintLevel >= 3" @click="moreHint">
          {{ hintLevel >= 3 ? '已是最具体提示' : '更具体一点' }}
        </button>
      </div>
    </div>

    <div v-else-if="mode === 'explain'" class="assistant-panel explain-panel">
      <div class="assistant-panel-note">
        用自己的话讲解当前考点，AI 对照材料指出讲对、遗漏和需纠正之处；反馈是学习建议，不计入掌握度，也不自动解决错题。
      </div>
      <textarea
        v-model="explanation"
        class="assistant-input"
        rows="3"
        maxlength="1000"
        placeholder="例如：我认为一次函数 y=kx+b 中，k 表示斜率，b 是截距……"
      />
      <button class="primary-btn assistant-send" :disabled="loading || !explanation.trim()" @click="submitExplain">
        {{ loading ? '对照材料反馈中…' : '提交我的讲解' }}
      </button>
    </div>

    <p v-if="favoriteTip" class="muted">{{ favoriteTip }}</p>
    <div v-if="loadingHistory" class="muted">正在读取历史…</div>
    <div v-else-if="messages.length" ref="listEl" class="assistant-history">
      <div
        v-for="m in messages"
        :key="m.id"
        class="assistant-msg"
        :class="[m.role === 'user' ? 'from-user' : 'from-ai', m.mode ? 'mode-' + m.mode : '']"
      >
        <div class="assistant-role">
          {{ m.role === 'user' ? '我' : '助手' }}
          <span v-if="m.role === 'assistant' && m.mode === 'hint'" class="assistant-badge hint">学习提示 · 第 {{ m.detail?.level || m.detail?.hint_level || 1 }} 级（非解析）</span>
          <span v-else-if="m.role === 'assistant' && m.mode === 'explain'" class="assistant-badge explain">学习建议（不计入掌握度）</span>
        </div>
        <div class="assistant-text">{{ m.content }}</div>
        <button v-if="m.role === 'assistant' && m.mode !== 'hint'" class="chip-btn mini" @click="favoriteMessage(m)">收藏这条回答</button>

        <template v-if="m.role === 'assistant' && m.mode === 'explain' && m.detail">
          <div v-if="m.detail.correct_points?.length" class="assistant-points ok">
            <b>讲对的地方：</b>
            <div v-for="(p, i) in m.detail.correct_points" :key="'c' + i">· {{ p }}</div>
          </div>
          <div v-if="m.detail.missing_points?.length" class="assistant-points missing">
            <b>遗漏的地方：</b>
            <div v-for="(p, i) in m.detail.missing_points" :key="'m' + i">· {{ p }}</div>
          </div>
          <div v-if="m.detail.correction_points?.length" class="assistant-points fix">
            <b>需要纠正：</b>
            <div v-for="(p, i) in m.detail.correction_points" :key="'f' + i">· {{ p }}</div>
          </div>
          <div v-if="m.detail.out_of_scope?.length" class="assistant-points scope">
            <b>无法根据材料判断：</b>
            <div v-for="(p, i) in m.detail.out_of_scope" :key="'s' + i">· {{ p }}</div>
          </div>
        </template>

        <div v-if="m.role === 'assistant' && m.supported === false" class="assistant-warn">
          材料依据不足，以上内容不视为确定结论；可换用更贴近材料的表述或补充材料后重试。
        </div>
        <div v-else-if="m.role === 'assistant' && m.citations?.length" class="assistant-cites">
          <div class="assistant-cites-head">原文依据：</div>
          <div v-for="(c, i) in m.citations" :key="i" class="assistant-cite">
            第 {{ c.page_no }} 页：“{{ c.quote }}”
            <PdfPagePreview :material-id="materialId" :page-no="c.page_no" />
          </div>
        </div>
      </div>
    </div>
    <div v-else class="muted assistant-empty">
      {{ mode === 'hint' ? '点“给我一点提示”获取启发性提示。' : mode === 'explain' ? '写下你的理解，提交后对照材料反馈。' : '可以问与「' + nodeTitle + '」有关的材料内容。' }}
    </div>

    <div v-if="error" class="feedback err">
      {{ error }}
      <button v-if="mode === 'ask'" class="link-btn" @click="ask">重试</button>
      <button v-else-if="mode === 'hint'" class="link-btn" @click="requestHint()">重试</button>
      <button v-else class="link-btn" @click="submitExplain">重试</button>
    </div>

    <div v-if="mode === 'ask'" class="assistant-input-row">
      <textarea
        v-model="question"
        class="assistant-input"
        rows="2"
        maxlength="500"
        placeholder="例如：这个考点的关键结论是什么？请给出材料原文依据。"
        @keydown.enter.exact.prevent="ask"
      />
      <button class="primary-btn assistant-send" :disabled="loading || !question.trim()" @click="ask">
        {{ loading ? '回答中…' : '提问' }}
      </button>
    </div>
  </div>
</template>

<style scoped>
.assistant-box { margin-top: 14px; border: 1px solid #c9d6ff; border-radius: 12px; padding: 12px 14px; background: #fff; }
.assistant-head { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-bottom: 8px; }
.assistant-tabs { display: flex; gap: 8px; flex-wrap: wrap; align-items: center; margin-bottom: 10px; }
.assistant-tabs .active { color: #fff; background: var(--brand); }
.assistant-mode-tag { font-size: 11px; color: var(--brand); background: var(--brand-soft); border-radius: 999px; padding: 2px 9px; }
.assistant-panel { border: 1px dashed #c3cdf0; border-radius: 10px; padding: 10px; background: #f9fbff; display: flex; flex-direction: column; gap: 8px; margin-bottom: 10px; }
.assistant-panel.hint-panel { background: #fdf8ee; border-color: #f0d7a8; }
.assistant-panel.explain-panel { background: #f5f9ff; border-color: #bcd3ff; }
.assistant-panel-note { font-size: 12px; color: #555f78; line-height: 1.6; }
.assistant-panel-actions { display: flex; gap: 8px; flex-wrap: wrap; }
.assistant-history { max-height: 320px; overflow-y: auto; display: flex; flex-direction: column; gap: 8px; padding-right: 4px; }
.assistant-msg { border-radius: 10px; padding: 8px 10px; font-size: 12px; line-height: 1.6; }
.assistant-msg.from-user { background: var(--brand-soft); align-self: flex-end; max-width: 92%; }
.assistant-msg.from-ai { background: #f5f7fc; }
.assistant-msg.mode-hint { background: #fdf8ee; }
.assistant-msg.mode-explain { background: #f5f9ff; }
.assistant-role { font-size: 11px; font-weight: 700; color: var(--muted); margin-bottom: 2px; display: flex; gap: 6px; flex-wrap: wrap; align-items: center; }
.assistant-badge { font-size: 10px; font-weight: 700; padding: 1px 7px; border-radius: 999px; }
.assistant-badge.hint { color: #9a6200; background: #f6e2b8; }
.assistant-badge.explain { color: #2c3f8f; background: #dfe9ff; }
.assistant-text { white-space: pre-wrap; }
.assistant-points { margin-top: 6px; padding: 6px 8px; border-radius: 8px; background: #fff; }
.assistant-points b { display: block; margin-bottom: 2px; }
.assistant-points.ok b { color: #1f7a4d; }
.assistant-points.missing b { color: #9a6200; }
.assistant-points.fix b { color: #c0392b; }
.assistant-points.scope b { color: #555f78; }
.assistant-warn { margin-top: 6px; color: #9a6200; background: #fdf1dc; border-radius: 8px; padding: 5px 8px; }
.assistant-cites { margin-top: 6px; border-left: 3px solid var(--brand); padding-left: 8px; }
.assistant-cites-head { font-weight: 700; color: #2c3f8f; }
.assistant-cite { color: #48537a; margin-top: 2px; }
.assistant-empty { margin: 6px 0 10px; }
.assistant-input-row { display: flex; gap: 8px; align-items: flex-end; margin-top: 10px; }
.assistant-input { flex: 1; resize: vertical; min-height: 44px; border: 1px solid var(--line); border-radius: 10px; padding: 8px 10px; font-size: 12px; font-family: inherit; }
.assistant-send { width: auto; padding: 9px 16px; }
@media (max-width: 720px) {
  .assistant-history { max-height: 260px; }
  .assistant-input-row { flex-direction: column; align-items: stretch; }
}
</style>