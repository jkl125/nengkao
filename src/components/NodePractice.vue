<script setup lang="ts">
import { onMounted, ref, watch } from 'vue'
import { useMaterials } from '../composables/useMaterials'
import type { QuestionVM } from '../composables/useMaterials'
import { statusClass, statusLabel } from '../logic/status'
import PdfPagePreview from './PdfPagePreview.vue'
import { useLearning } from '../composables/useLearning'

const props = defineProps<{
  materialId: string
  nodeId: string
  nodeTitle: string
  pageNo: number
  evidenceQuote: string
  nodeStatus?: string
  legacy?: boolean
  withHint?: boolean
}>()
const emit = defineEmits<{ (e: 'answered', payload: any): void }>()

const { generateQuestion, listQuestions, answerQuestion } = useMaterials()
const active = ref<QuestionVM | null>(null)
const selected = ref<number | null>(null)
const result = ref<any>(null)
const loading = ref(false)
const generating = ref(false)
const localError = ref('')
const showPage = ref(false)
const hintUsed = ref(false)
const { createNote } = useLearning()
const favoriteTip = ref('')

function uuid(): string {
  try {
    return crypto.randomUUID()
  } catch {
    return 'ans-' + Date.now() + '-' + Math.random().toString(16).slice(2)
  }
}

function applyAnswered(q: QuestionVM) {
  active.value = q
  if (q.answered) {
    selected.value = q.selected_index ?? null
    result.value = {
      correct: q.correct,
      correct_index: q.correct_index,
      selected_index: q.selected_index,
      explanation: q.explanation,
      page_no: q.page_no,
      evidence_quote: q.evidence_quote,
      page_text: q.page_text
    }
  }
}

async function load() {
  if (props.legacy) return
  loading.value = true
  localError.value = ''
  hintUsed.value = false
  active.value = null
  result.value = null
  selected.value = null
  try {
    const questions = await listQuestions(props.materialId, props.nodeId)
    if (questions.length) {
      const unanswered = questions.find((q) => !q.answered)
      applyAnswered(unanswered || questions[0])
    } else {
      active.value = null
      result.value = null
      selected.value = null
    }
  } catch (e: any) {
    localError.value = e?.message || '读取已保存题目失败'
  } finally {
    loading.value = false
  }
}

async function generate() {
  window.dispatchEvent(new CustomEvent('nengkao:learning-event',{detail:{type:'generating'}}))
  generating.value = true
  localError.value = ''
  result.value = null
  selected.value = null
  showPage.value = false
  hintUsed.value = false
  try {
    const data = await generateQuestion(props.materialId, props.nodeId)
    active.value = data.question
  } catch (e: any) {
    localError.value = e?.message || 'AI 出题失败，可重试。'
  } finally {
    generating.value = false
  }
}

async function submit() {
  if (!active.value || selected.value == null || result.value) return
  loading.value = true
  localError.value = ''
  try {
    const data = await answerQuestion(
      active.value.id,
      selected.value,
      uuid(),
      hintUsed.value ? { hintUsed: true } : undefined
    )
    window.dispatchEvent(new CustomEvent('nengkao:learning-event',{detail:{type:'answered',correct:data.correct}}))
    result.value = data
    active.value = { ...active.value, answered: true, selected_index: selected.value, correct: data.correct }
    emit('answered', data)
  } catch (e: any) {
    localError.value = e?.message || '作答失败，可重试。'
  } finally {
    loading.value = false
  }
}

async function favoriteExplanation() {
  if (!result.value) return
  favoriteTip.value = ''
  const correctLetter = String.fromCharCode(65 + result.value.correct_index)
  const correctOption = active.value?.options?.[result.value.correct_index] || ''
  const snapshot = [
    active.value?.stem ? `题干：${active.value.stem}` : '',
    active.value?.options?.length ? `选项：${active.value.options.map((o, i) => `${String.fromCharCode(65 + i)}. ${o}`).join('；')}` : '',
    `正确答案：${correctLetter}${correctOption ? '. ' + correctOption : ''}`,
    `解析：${result.value.explanation || ''}`
  ].filter(Boolean).join(String.fromCharCode(10))
  try {
    await createNote({
      materialId: props.materialId,
      nodeId: props.nodeId,
      pageNo: result.value.page_no,
      quote: result.value.evidence_quote || '',
      body: snapshot,
      kind: 'favorite',
      refType: 'explanation'
    })
    favoriteTip.value = '已收藏本题解析'
  } catch (e: any) {
    favoriteTip.value = e?.message || '收藏解析失败'
  }
}

function optionClass(i: number) {
  if (!result.value) return { selected: selected.value === i }
  return {
    correct: i === result.value.correct_index,
    wrong: selected.value === i && i !== result.value.correct_index
  }
}


onMounted(load)
watch(() => [props.materialId, props.nodeId], load)

function openHint() {
  window.dispatchEvent(new CustomEvent('nengkao:learning-event',{detail:{type:'hint'}}))
  hintUsed.value = true
  window.dispatchEvent(new CustomEvent('nengkao:assistant-mode', {
    detail: {
      mode: 'hint',
      materialId: props.materialId,
      nodeId: props.nodeId,
      questionId: active.value?.id || null
    }
  }))
  const target = document.getElementById('node-assistant') || document.getElementById('course-assistant')
  target?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}
</script>

<template>
  <div v-if="legacy" class="practice-box">
    <div class="sample-note">一次函数固定示例保留在未导入材料时的诊断地图；该考点暂无新材料 AI 题目。</div>
  </div>
  <div v-else class="practice-box">
    <div class="practice-head">
      <b>AI 专项练习</b>
      <button v-if="withHint" class="link-btn hint-link" @click="openHint">学习提示（不显示答案）</button>
      <span class="practice-status" :class="statusClass(nodeStatus)">{{ statusLabel(nodeStatus) }}</span>
    </div>
    <div v-if="loading && !active" class="muted">正在读取已保存题目…</div>
    <div v-if="localError" class="feedback err">
      {{ localError }}
      <button class="link-btn" @click="active ? submit() : generate()">重试</button>
    </div>
    <div v-if="!active && !loading" class="muted practice-empty">
      基于「{{ nodeTitle }}」的材料原文生成一道四选一题。
    </div>
    <button v-if="!active && !loading" class="primary-btn" :disabled="generating" @click="generate">
      {{ generating ? 'AI 出题中…' : 'AI 出题' }}
    </button>

    <template v-if="active">
      <div class="practice-stem">{{ active.stem }}</div>
      <div class="option-list">
        <button
          v-for="(opt, i) in active.options"
          :key="i"
          class="option"
          :class="optionClass(i)"
          :disabled="Boolean(result)"
          @click="selected = i"
        >
          <span class="opt-mark">{{ String.fromCharCode(65 + i) }}</span>
          <span style="flex: 1">{{ opt }}</span>
        </button>
      </div>
      <div class="practice-actions">
        <button class="primary-btn" :disabled="selected == null || Boolean(result) || loading" @click="submit">
          {{ loading ? '提交中…' : '提交答案' }}
        </button>
        <button class="chip-btn ghost" :disabled="generating" @click="generate">
          {{ generating ? '生成中…' : '换一题' }}
        </button>
      </div>

      <div v-if="result" class="feedback" :class="result.correct ? 'ok' : 'err'">
        <div>{{ result.correct ? '✓ 回答正确' : '✗ 回答错误' }}：正确答案是 {{ String.fromCharCode(65 + result.correct_index) }}</div>
        <div class="practice-explain"><b>解析：</b>{{ result.explanation }}
          <button class="chip-btn mini" @click="favoriteExplanation">收藏本题解析</button>
          <span v-if="favoriteTip" class="muted"> {{ favoriteTip }}</span>
        </div>
        <div class="practice-evidence">
          <b>出处：</b>第 {{ result.page_no }} 页
          <button class="link-btn" @click="showPage = !showPage">
            {{ showPage ? '收起原文' : '查看该页原文' }}
          </button>
          <PdfPagePreview :material-id="materialId" :page-no="result.page_no" />
        </div>
        <blockquote class="quote">“{{ result.evidence_quote }}”</blockquote>
        <div v-if="showPage && result.page_text" class="page-text">
          <div class="page-text-head">材料第 {{ result.page_no }} 页原文</div>
          <pre>{{ result.page_text }}</pre>
        </div>
      </div>
    </template>
  </div>
</template>

<style scoped>
.practice-box { margin-top: 14px; border: 1px solid #c9d6ff; border-radius: 12px; padding: 12px 14px; background: #fff; }
.practice-head { display: flex; align-items: center; justify-content: space-between; gap: 10px; margin-bottom: 8px; flex-wrap: wrap; }
.practice-status { font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px; background: #eef1f8; color: #555f78; }
.practice-status.status-mastered { background: var(--mastered-soft); color: var(--mastered); }
.practice-status.status-incorrect { background: #fdecee; color: var(--danger); }
.practice-status.status-needs_hint { background: var(--hint-soft); color: var(--hint); }
.practice-empty { margin: 8px 0 10px; }
.practice-stem { font-size: 14px; font-weight: 600; line-height: 1.6; margin: 8px 0; }
.practice-actions { display: flex; gap: 10px; flex-wrap: wrap; margin-top: 10px; }
.practice-explain { margin-top: 8px; line-height: 1.6; }
.practice-evidence { margin-top: 8px; }
.option:disabled { cursor: default; opacity: 1; }
.option.correct { border-color: var(--mastered); background: var(--mastered-soft); }
.option.wrong { border-color: var(--danger); background: #fdecee; }
.page-text pre { white-space: pre-wrap; font-family: inherit; font-size: 12px; color: #48537a; margin: 0; }
</style>