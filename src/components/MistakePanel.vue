<script setup lang="ts">
import { nextTick, onMounted, ref } from 'vue'
import { useMaterials } from '../composables/useMaterials'
import type { MistakeVM } from '../composables/useMaterials'
import { statusClass, statusLabel } from '../logic/status'
import NodePractice from './NodePractice.vue'
import PdfPagePreview from './PdfPagePreview.vue'
import { openStudy } from '../logic/pointRoute'

const { state, listMistakes, generateQuestion, loadState, answerQuestion } = useMaterials()
const mistakes = ref<MistakeVM[]>([])
const resolved = ref<MistakeVM[]>([])
const loading = ref(false)
const generating = ref(false)
const error = ref('')
const active = ref<MistakeVM | null>(null)
const redo = ref<MistakeVM | null>(null)
const redoSelected = ref<number | null>(null)
const redoResult = ref<any>(null)
const redoLoading = ref(false)

function openPoint(m: MistakeVM, tab: 'practice' | 'source' = 'practice') {
  openStudy({
    materialId: m.material_id,
    nodeId: m.node_id,
    pageNo: m.page_no,
    tab,
    source: 'mistake',
  })
}

function uuid(): string {
  try {
    return crypto.randomUUID()
  } catch {
    return 'redo-' + Date.now() + '-' + Math.random().toString(16).slice(2)
  }
}

async function load() {
  loading.value = true
  error.value = ''
  try {
    const data = await listMistakes()
    mistakes.value = data.mistakes || []
    resolved.value = data.resolved || []
  } catch (e: any) {
    error.value = e?.message || '读取错题失败'
  } finally {
    loading.value = false
  }
}

function optionLetter(i: number) {
  return String.fromCharCode(65 + i)
}

function formatTime(value?: string | null) {
  if (!value) return ''
  return value.slice(0, 19).replace('T', ' ')
}

async function startRedo(m: MistakeVM) {
  redo.value = m
  redoSelected.value = null
  redoResult.value = null
  error.value = ''
  await nextTick()
  document.getElementById('mistake-redo')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

function closeRedo() {
  redo.value = null
  redoSelected.value = null
  redoResult.value = null
}

async function submitRedo() {
  if (!redo.value || redoSelected.value == null || redoLoading.value || redoResult.value) return
  redoLoading.value = true
  error.value = ''
  try {
    const data = await answerQuestion(redo.value.question_id, redoSelected.value, uuid(), {
      isRedo: true,
      explanationSeen: true
    })
    redoResult.value = data
    if (state.value?.material.id === redo.value.material_id) {
      await loadState(redo.value.material_id)
    }
    await load()
  } catch (e: any) {
    error.value = e?.message || '原题重做失败，可重试。'
  } finally {
    redoLoading.value = false
  }
}

async function similar(m: MistakeVM) {
  generating.value = true
  error.value = ''
  try {
    await generateQuestion(m.material_id, m.node_id)
    active.value = m
    await nextTick()
    document.getElementById('mistake-practice')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
  } catch (e: any) {
    error.value = e?.message || '生成相似题失败，可重试。'
  } finally {
    generating.value = false
  }
}

async function onAnswered() {
  if (active.value && state.value?.material.id === active.value.material_id) {
    await loadState(active.value.material_id)
  }
  await load()
}

onMounted(load)
</script>

<template>
  <section id="mistakes" class="card">
    <h2 class="card-title">个人错题回顾 <span class="tag">仅本人可见</span></h2>
    <div class="mistake-head">
      <span class="muted">“原题重做”重新作答原错题并据此解决；“相似题练习”会生成新题。两类都更新考点状态与计划，但看过解析后的原题重做不计入“独立答对”证据。</span>
      <button class="chip-btn ghost mini" @click="load">刷新</button>
    </div>
    <div v-if="error" class="feedback err">
      {{ error }}
      <button class="link-btn" @click="load">重试</button>
    </div>
    <div v-if="loading" class="muted">正在加载错题…</div>
    <div v-else-if="!mistakes.length && !resolved.length" class="muted" style="padding: 8px 0">
      暂无错题记录。答错题目后，这里会按考试/课程、考点与材料出处汇总，可原题重做或生成相似题。
    </div>
    <template v-else>
      <div v-if="!mistakes.length" class="muted" style="padding: 8px 0">当前没有未解决错题。</div>
      <div v-else class="mistake-list">
        <div v-for="m in mistakes" :key="m.question_id" class="mistake-item">
          <div class="mistake-top">
            <span v-if="m.course_name" class="course-pill">{{ m.course_name }}</span>
            <span class="mistake-node">考点：{{ m.node_title }}</span>
            <span class="status-badge" :class="statusClass(m.node_status)">{{ statusLabel(m.node_status) }}</span>
            <span class="muted">已作答 {{ m.attempt_count }} 次</span>
          </div>
          <div class="mistake-source">
            材料：{{ m.material_filename }} · 第 {{ m.page_no }} 页
            <PdfPagePreview :material-id="m.material_id" :page-no="m.page_no" />
          </div>
          <div class="mistake-stem">{{ m.stem }}</div>
          <div class="mistake-answer">
            <div class="answer-line wrong">你的答案：{{ optionLetter(m.selected_index) }}. {{ m.options[m.selected_index] }}</div>
            <div class="answer-line right">正确答案：{{ optionLetter(m.correct_index) }}. {{ m.options[m.correct_index] }}</div>
            <div class="mistake-explain"><b>解析：</b>{{ m.explanation }}</div>
          </div>
          <blockquote class="quote">“{{ m.evidence_quote }}”</blockquote>
          <div class="mistake-actions">
            <button class="chip-btn mini" @click="startRedo(m)">原题重做</button>
            <button class="chip-btn ghost mini" @click="openPoint(m, 'practice')">打开知识点</button>
            <button class="chip-btn ghost mini" :disabled="generating" @click="similar(m)">
              {{ generating && active?.question_id === m.question_id ? '生成中…' : '相似题练习' }}
            </button>
          </div>
        </div>
      </div>

      <template v-if="resolved.length">
        <div class="mini-head">已解决（{{ resolved.length }}）</div>
        <div v-for="m in resolved" :key="m.question_id" class="resolved-item">
          <div class="mistake-top">
            <span class="resolved-pill">已解决</span>
            <span v-if="m.course_name" class="course-pill">{{ m.course_name }}</span>
            <span class="mistake-node">考点：{{ m.node_title }}</span>
            <span class="muted">{{ formatTime(m.resolved_at) }}</span>
          </div>
          <div class="mistake-source">材料：{{ m.material_filename }} · 第 {{ m.page_no }} 页</div>
          <div class="resolved-stem">{{ m.stem }}</div>
          <div class="resolved-meta">
            原错答：{{ optionLetter(m.selected_index) }}.
            {{ m.options[m.selected_index] }} → 重做答对：
            {{ m.resolved_selected_index != null ? optionLetter(m.resolved_selected_index) : '—' }}.
            {{ m.resolved_selected_index != null ? m.options[m.resolved_selected_index] : '' }}
          </div>
        </div>
      </template>
    </template>

    <div v-if="redo" id="mistake-redo" class="mistake-redo">
      <div class="mistake-redo-head">
        <div class="mini-head">原题重做：{{ redo.node_title }}</div>
        <button class="link-btn" @click="closeRedo">关闭</button>
      </div>
      <div class="mistake-stem">{{ redo.stem }}</div>
      <div class="option-list">
        <button
          v-for="(opt, i) in redo.options"
          :key="i"
          class="option"
          :class="{
            selected: redoSelected === i,
            correct: redoResult && i === redoResult.correct_index,
            wrong: redoResult && redoSelected === i && i !== redoResult.correct_index
          }"
          :disabled="Boolean(redoResult)"
          @click="redoSelected = i"
        >
          <span class="opt-mark">{{ optionLetter(i) }}</span>
          <span style="flex: 1">{{ opt }}</span>
        </button>
      </div>
      <div class="practice-actions">
        <button class="primary-btn" :disabled="redoSelected == null || Boolean(redoResult) || redoLoading" @click="submitRedo">
          {{ redoLoading ? '提交中…' : '提交原题答案' }}
        </button>
      </div>
      <div v-if="redoResult" class="feedback" :class="redoResult.correct ? 'ok' : 'err'">
        <div v-if="redoResult.correct">✓ 原题已答对，错题已解决；本次为看过解析后的原题重做，不计入独立掌握证据。</div>
        <div v-else>✗ 原题仍未答对，错题保留。</div>
        <div class="practice-explain"><b>解析：</b>{{ redoResult.explanation }}</div>
        <div class="practice-evidence"><b>出处：</b>第 {{ redoResult.page_no }} 页
          <PdfPagePreview :material-id="redo.material_id" :page-no="redoResult.page_no" />
        </div>
        <blockquote class="quote">“{{ redoResult.evidence_quote }}”</blockquote>
      </div>
    </div>

    <div v-if="active" id="mistake-practice" class="mistake-practice">
      <div class="mini-head">相似题练习生成新题：{{ active.node_title }}</div>
      <NodePractice
        :material-id="active.material_id"
        :node-id="active.node_id"
        :node-title="active.node_title"
        :page-no="active.page_no"
        :evidence-quote="active.evidence_quote"
        :node-status="active.node_status"
        @answered="onAnswered"
      />
    </div>
  </section>
</template>

<style scoped>
.mistake-head { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; align-items: center; margin: 6px 0; font-size: 12px; }
.mistake-list { display: flex; flex-direction: column; gap: 10px; margin-top: 8px; }
.mistake-item { border: 1px solid var(--line); border-radius: 12px; padding: 10px 12px; background: #f9fbff; }
.mistake-top { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12px; }
.course-pill { font-size: 11px; font-weight: 700; color: var(--brand); background: var(--brand-soft); border-radius: 999px; padding: 1px 8px; }
.mistake-node { font-weight: 700; }
.mistake-source { font-size: 11px; color: var(--muted); margin-top: 4px; }
.mistake-stem { font-size: 13px; font-weight: 600; margin: 8px 0; line-height: 1.6; }
.mistake-answer { display: flex; flex-direction: column; gap: 4px; font-size: 12px; }
.answer-line.wrong { color: var(--danger); }
.answer-line.right { color: #0f7a55; }
.mistake-explain { margin-top: 4px; line-height: 1.6; }
.mistake-actions { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 8px; }
.mistake-practice { margin-top: 14px; }
.mistake-redo { margin-top: 14px; border: 1px solid #c9d6ff; border-radius: 12px; padding: 12px 14px; background: #fff; }
.mistake-redo-head { display: flex; justify-content: space-between; align-items: center; gap: 10px; }
.resolved-item { border: 1px dashed var(--line); border-radius: 12px; padding: 10px 12px; background: #f5fbf8; margin-top: 8px; }
.resolved-pill { font-size: 11px; font-weight: 700; color: #0f7a55; background: var(--mastered-soft); border-radius: 999px; padding: 1px 8px; }
.resolved-stem { font-size: 12px; font-weight: 600; margin: 6px 0; line-height: 1.5; }
.resolved-meta { font-size: 12px; color: #48537a; }
</style>