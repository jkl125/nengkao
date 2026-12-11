<script setup lang="ts">
import { computed, nextTick, onMounted, onBeforeUnmount, ref, watch } from 'vue'
import { useMaterials } from '../composables/useMaterials'
import { useCourses } from '../composables/useCourses'
import type { MapEdgeVM, MapNodeVM, PlanTaskVM } from '../composables/useMaterials'
import { statusClass, statusLabel } from '../logic/status'
import NodePractice from './NodePractice.vue'
import MaterialAssistant from './MaterialAssistant.vue'
import PdfPagePreview from './PdfPagePreview.vue'
import KnowledgeGraph from './KnowledgeGraph.vue'
import AppIcon from './AppIcon.vue'
import { openStudy, saveMapState } from '../logic/pointRoute'

const props = withDefaults(defineProps<{ workspace?: 'materials' | 'practice' }>(), {workspace:'materials'})
const section = ref(props.workspace==='practice'?'practice':'map')
const studyMode=ref('question')
const evidenceOpen=ref(false)
function assistantMode(e:Event){const d=(e as CustomEvent).detail;if(d?.materialId===state.value?.material.id){studyMode.value='assistant'}}
onMounted(()=>window.addEventListener('nengkao:assistant-mode',assistantMode))
onBeforeUnmount(()=>window.removeEventListener('nengkao:assistant-mode',assistantMode))
const showUpload = ref(false)
watch(() => props.workspace, (v) => { section.value = v === 'practice' ? 'practice' : 'map'; if(v==='practice'&&!selectedNodeId.value)selectedNodeId.value=state.value?.nodes[0]?.id||null })
function focusNode(event: Event) { const id=(event as CustomEvent).detail?.nodeId; if(id)selectedNodeId.value=id;section.value='practice' }
onMounted(()=>window.addEventListener('nengkao:focus-node',focusNode))
onBeforeUnmount(()=>window.removeEventListener('nengkao:focus-node',focusNode))
const { state, materials, loading, error, config, upload, activate, confirmEdge, deleteEdge, shareMaterial, loadState, setMaterialExam } = useMaterials()

const selectedNodeId = ref<string | null>(null)
const openPage = ref<number | null>(null)
const fileName = ref('')
const extractMode = ref<'auto' | 'maas' | 'sample'>('maas')
const pageStart = ref<number | null>(null)
const pageEnd = ref<number | null>(null)
const fileInput = ref<HTMLInputElement | null>(null)
const shareCourseId = ref('')
const enrollBusy = ref(false)
const materialQuery = ref('')
const materialScope = ref<'all' | 'personal' | 'shared' | 'exam'>('all')
const materialCourse = ref('')
const showCatalog = ref(props.workspace === 'materials')
const { selectedExam } = useCourses()
const courseNames = computed(() => {
  const names: string[] = []
  for (const m of materials.value as any[]) {
    if (m.course_name && !names.includes(m.course_name)) names.push(m.course_name)
  }
  return names
})
const filteredMaterials = computed(() => {
  const q = materialQuery.value.trim().toLowerCase()
  const examId = selectedExam.value?.id || ''
  return (materials.value as any[]).filter((m: any) => {
    if (materialScope.value === 'personal' && m.share_status === 'confirmed') return false
    if (materialScope.value === 'shared' && m.share_status !== 'confirmed') return false
    if (materialScope.value === 'exam' && !(examId && (m.exam_ids || []).includes(examId))) return false
    if (materialCourse.value && m.course_name !== materialCourse.value) return false
    return !q || String(m.filename || '').toLowerCase().includes(q)
  })
})
function resetMaterialFilters() {
  materialQuery.value = ''
  materialScope.value = 'all'
  materialCourse.value = ''
}

const currentExamId = computed(() => {
  const ex = (state.value as any)?.exam
  return ex?.exam?.id || ex?.id || ''
})
const currentExamName = computed(() => {
  const ex = (state.value as any)?.exam
  return ex?.exam?.name || ex?.name || ''
})
const examEnrolled = computed(() => {
  const eid = currentExamId.value
  return !!eid && (state.value?.material.exam_enrolled_ids || []).includes(eid)
})

async function toggleEnroll() {
  if (!state.value || !currentExamId.value) return
  enrollBusy.value = true
  try {
    await setMaterialExam(state.value.material.id, currentExamId.value, !examEnrolled.value)
    error.value = ''
  } catch (e: any) {
    error.value = e?.message || '纳入/移出考试失败'
  } finally {
    enrollBusy.value = false
  }
}

const selectedNode = computed<MapNodeVM | null>(
  () => state.value?.nodes.find((n) => n.id === selectedNodeId.value) || null
)
const pageText = computed(() => {
  if (openPage.value == null || !state.value) return null
  const p = state.value.pages.find((x) => x.page_no === openPage.value)
  return p ? p.text : null
})


function shareStatusLabel(s?: string) {
  if (s === 'confirmed') return '已确认共享'
  if (s === 'submitted') return '已提交，待确认'
  return '个人材料（未共享）'
}

function shareBadgeClass(s?: string) {
  if (s === 'confirmed') return 'confirmed'
  if (s === 'submitted') return 'submitted'
  return 'personal'
}

watch(
  () => state.value?.share,
  (s) => {
    if (!s) return
    if (!shareCourseId.value || !s.courses.some((c) => c.id === shareCourseId.value)) {
      shareCourseId.value = s.course_id || s.courses[0]?.id || ''
    }
  },
  { immediate: true }
)

watch(
  () => state.value?.material.id,
  () => {
    selectedNodeId.value = props.workspace === 'practice' ? state.value?.nodes[0]?.id || null : null
    openPage.value = null
  }
)

async function onFile(e: Event) {
  const input = e.target as HTMLInputElement
  const f = input.files?.[0]
  if (!f) return
  fileName.value = f.name
  const res = await upload(f, extractMode.value, pageStart.value, pageEnd.value)
  if (!res) {
    // error.value 已带「未提取到文字」等提示
  } else {
    selectedNodeId.value = res.nodes[0]?.id ?? null
    showCatalog.value = false
  }
  input.value = ''
}

function onRetry() {
  error.value = ''
  fileInput.value?.click()
}

function selectNode(n: MapNodeVM) {
  section.value = 'practice'
  studyMode.value='question'
  selectedNodeId.value = n.id
  openPage.value = null
}

function openFromMap(n: any, tab: 'practice' | 'source' | 'assistant') {
  const mid = n.material_id || state.value?.material.id
  if (!mid) return
  saveMapState({
    source: 'mine',
    materialId: mid,
    view: 'graph',
    search: '',
    status: 'all',
    materialKey: '',
    selectedId: n.id,
  })
  openStudy({ materialId: mid, nodeId: n.id, pageNo: n.page_no, tab, source: 'material' })
}

async function onMapSelect(n: any) {
  openFromMap(n, 'practice')
}

async function onMapPractice(n: any) {
  openFromMap(n, 'practice')
}

async function onMapShowPage(n: any) {
  openFromMap(n, 'source')
}

async function onMapAssistant(n: any) {
  openFromMap(n, 'assistant')
}

async function onActivate(id: string) {
  await activate(id)
  selectedNodeId.value = props.workspace==='practice'?state.value?.nodes[0]?.id||null:null
  openPage.value = null
  showCatalog.value = false
}

function backToCatalog() {
  showCatalog.value = true
}

async function onShare(action: string) {
  if (!state.value) return
  if (action === 'submit' && !shareCourseId.value) {
    error.value = '请选择要共享到的课程。'
    return
  }
  try {
    await shareMaterial(state.value.material.id, shareCourseId.value || null, action)
    error.value = ''
  } catch (e: any) {
    error.value = e?.message || '共享操作失败'
  }
}

async function onNodeAnswered() {
  if (state.value) await loadState(state.value.material.id)
}

async function onSourceUpdated() {
  if (state.value) await loadState(state.value.material.id)
}

async function startTask(t: PlanTaskVM) {
  if (!t.available || t.action !== 'practice' || !t.nodeId) return
  section.value = 'practice'
  studyMode.value='question'
  selectedNodeId.value = t.nodeId
  openPage.value = null
  await nextTick()
  document.getElementById('node-practice')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

function edgeKey(e: MapEdgeVM) {
  return e.id
}
</script>

<template>
  <section class="card">
    <div class="material-workspace-heading"><h2 class="card-title">{{workspace==='practice'?'选择考点':'资料库'}}</h2><button v-if="workspace==='materials'" class="primary-btn" @click="showUpload=!showUpload">{{showUpload?'收起导入':'导入资料'}}</button></div>

    <div v-if="showUpload && workspace==='materials'" class="import-panel">
    <div class="upload-row">
      <label class="chip-btn upload-label">
        选择 PDF 文件
        <input ref="fileInput" type="file" accept="application/pdf,.pdf" class="file-input" @change="onFile" />
      </label>
      <input v-model.number="pageStart" type="number" min="1" class="page-input" placeholder="起始页" title="起始页（可选）" />
      <input v-model.number="pageEnd" type="number" min="1" class="page-input" placeholder="结束页" title="结束页（可选）" />
      <span class="muted upload-tip">整本教材请填页码范围；真实 AI 单次最多 20 页。</span>
      <span class="muted" v-if="loading">导入解析中…</span>
      <span class="muted" v-else-if="fileName">已选择：{{ fileName }}</span>
    </div>
    <div
      v-if="extractMode === 'maas' && config && !(config.maas.base_url && config.maas.api_key && config.maas.model)"
      class="sample-note"
    >
      智能解析暂时不可用。请稍后重试，或联系维护者检查模型服务。
    </div>
    </div>
    <div v-if="error" class="feedback err">
      {{ error }}
      <button class="link-btn" @click="onRetry">重试</button>
    </div>

    <div v-if="!state && !loading && !materials.length" class="sample-note">
      还没有资料。点击“导入资料”选择 PDF，先填写页码范围，再选择文件。
    </div>

    <div v-if="materials.length && showCatalog" class="material-catalog">
      <div class="catalog-toolbar">
        <input v-model="materialQuery" type="search" placeholder="搜索资料名称" aria-label="搜索资料名称" />
        <select v-model="materialScope" aria-label="筛选资料范围">
          <option value="all">全部资料</option>
          <option value="personal">个人</option>
          <option value="shared">已共享</option>
          <option value="exam" :disabled="!selectedExam">当前考试</option>
        </select>
        <select v-if="courseNames.length" v-model="materialCourse" aria-label="按课程筛选">
          <option value="">全部课程</option>
          <option v-for="name in courseNames" :key="name" :value="name">{{ name }}</option>
        </select>
      </div>
      <p class="catalog-count">{{ filteredMaterials.length }} 份资料<span v-if="materialScope!=='all' || materialCourse || materialQuery"> · 已筛选</span></p>
      <div class="catalog-grid">
        <button v-for="m in filteredMaterials" :key="m.id" class="catalog-card" :class="{ active: state?.material.id === m.id }" @click="onActivate(m.id)">
          <span class="material-cover" :class="m.share_status==='confirmed'?'cover-mint':'cover-lilac'" aria-hidden="true"><AppIcon name="materials" :size="28"/><span>PDF</span></span><span class="catalog-content"><span class="catalog-name">{{ m.filename.replace(/\.pdf$/i, '') }}</span>
          <span class="catalog-meta">{{ m.page_count }} 页 · {{ m.node_count }} 考点<span v-if="m.course_name"> · {{ m.course_name }}</span></span>
          <span class="catalog-tags">
            <span class="catalog-tag" :class="m.share_status === 'confirmed' ? 'shared' : 'personal'">{{ m.share_status === 'confirmed' ? '已共享' : '个人' }}</span>
            <span class="catalog-tag" :class="m.extraction_method === 'maas' ? 'real' : 'sample'">{{ m.extraction_method === 'maas' ? '真实 AI' : '样例联调' }}</span>
            <span v-if="selectedExam && (m.exam_ids || []).includes(selectedExam.id)" class="catalog-tag exam">已纳入当前考试</span>
          </span>
          </span><AppIcon class="catalog-chevron" name="chevron" :size="18"/><em v-if="state?.material.id === m.id">当前</em>
        </button>
      </div>
      <div v-if="!filteredMaterials.length" class="catalog-empty">
        <span class="muted">没有匹配的资料，换个关键词或筛选条件。</span>
        <button class="chip-btn mini" @click="resetMaterialFilters">重置筛选</button>
      </div>
    </div>

    <div v-if="!showCatalog && state" class="catalog-back">
      <button class="chip-btn" @click="backToCatalog">← 返回资料目录</button>
    </div>

    <template v-if="state && !showCatalog">
      <div v-if="workspace==='materials'" class="mat-meta">
        <span>当前材料：{{ state.material.filename }}</span>
        <span class="muted">{{ state.material.is_owner === false ? '共享课程材料' : '本人材料' }}</span>
        <span v-if="state.material.course_name" class="muted">· 课程：{{ state.material.course_name }}</span>
        <span class="mode-badge" :class="state.extraction_method === 'maas' ? 'real' : 'sample'">
          {{ state.extraction_method === 'maas' ? '真实 AI' : '样例联调' }}
          <template v-if="state.model">· {{ state.model }}</template>
        </span>
        <span class="muted">共 {{ state.material.page_count }} 页</span>
        <span v-if="state.material.page_start && state.material.page_end" class="muted">
          · 本次处理第 {{ state.material.page_start }}–{{ state.material.page_end }} 页
        </span>
      </div>
      <div v-if="workspace==='materials' && state.material.is_owner !== false && currentExamId" class="enroll-row">
        <span class="muted">当前考试：{{ currentExamName || currentExamId }}</span>
        <span class="enroll-badge" :class="examEnrolled ? 'on' : 'off'">
          {{ examEnrolled ? '已纳入当前考试' : '未纳入当前考试' }}
        </span>
        <button class="chip-btn mini" :disabled="enrollBusy" @click="toggleEnroll">
          {{ enrollBusy ? '处理中…' : examEnrolled ? '移出当前考试' : '纳入当前考试（无需共享）' }}
        </button>
      </div>
      <div v-else-if="workspace==='materials' && state.material.is_owner !== false && !currentExamId" class="sample-note">
        未选择考试：可先在“课程 · 考试 · 共享”选择或创建考试，再将本人材料纳入个人考试范围（无需公开共享）。
      </div>
      <details v-if="workspace==='materials' && (state.extraction_note || state.extraction_stats)" class="technical-details"><summary>提取记录与核验说明</summary>      <div v-if="state.extraction_note" class="sample-note">{{ state.extraction_note }}</div>
      <div v-if="state.reused" class="sample-note">已复用已保存的地图（相同材料未重复调用模型）。</div>
      <div v-if="state.extraction_stats" class="sample-note">
        模型返回 {{ state.extraction_stats.model_total }} 条候选，核验通过 {{ state.extraction_stats.verified }} 条，剔除
        {{ state.extraction_stats.dropped }} 条（页码不存在或引文不符）。
      </div>
</details>
      <div v-if="state.nodes.length === 0" class="sample-note">
        本次提取没有得到可用考点。可调整页码范围、重新上传或稍后重试；已提取的整页原文仍可查看。
      </div>

      <nav v-if="workspace==='materials'" class="workspace-tabs material-sections" aria-label="资料内容"><button v-for="tab in [{id:'map',name:'知识地图'},{id:'practice',name:'开始学习'},{id:'plan',name:'复习安排'},{id:'share',name:'共享设置'}]" :key="tab.id" :class="{active:section===tab.id}" @click="section=tab.id">{{tab.name}}</button></nav>
<div v-show="section==='map'">      <h4 class="mini-head">知识地图（真实考点与先修关系）</h4>
      <KnowledgeGraph
        :nodes="state.nodes"
        :edges="state.edges"
        :selected-id="selectedNodeId"
        :pages="state.pages"
        :material-name="state.material.filename"
        empty-text="当前材料暂无考点。"
        @select="onMapSelect"
        @practice="onMapPractice"
        @show-page="onMapShowPage"
        @assistant="onMapAssistant"
      />

      <details class="secondary-details"><summary>按列表选择考点（{{state.nodes.length}}）</summary><div class="node-grid">
        <button
          v-for="n in state.nodes"
          :key="n.id"
          class="knode"
          :class="{ active: selectedNodeId === n.id }"
          @click="selectNode(n)"
        >
          <span class="knode-title">{{ n.title }}</span>
          <span class="knode-meta">
            <span class="page-badge">第 {{ n.page_no }} 页</span>
            <span class="status-badge" :class="statusClass(n.status)">{{ statusLabel(n.status) }}</span>
            <span v-if="n.questions_count" class="qcount">{{ n.questions_count }} 题</span>
          </span>
          <span v-if="!n.evidence_verified" class="unverified">引文未核对</span>
        </button>
      </div>

      </details><details class="secondary-details"><summary>管理先修关系（{{state.edges.length}}）</summary>
      <!-- 先修关系（建议关系可确认/删除） -->
      <h4 class="mini-head">先修关系（模型推断的为“建议关系”，可确认或删除）</h4>
      <div v-if="state.edges.length === 0" class="muted">暂无关系。</div>
      <div v-for="e in state.edges" :key="edgeKey(e)" class="edge-row">
        <span class="edge-text">{{ e.fromTitle }} → {{ e.toTitle }}</span>
        <span class="edge-tag" :class="e.confirmed ? 'ok' : 'suggested'">{{ e.confirmed ? '已确认' : '建议关系' }}</span>
        <button v-if="!e.confirmed" class="chip-btn mini" @click="confirmEdge(e.id, true)">确认</button>
        <button v-else class="chip-btn ghost mini" @click="confirmEdge(e.id, false)">取消确认</button>
        <button class="chip-btn ghost mini danger" @click="deleteEdge(e.id)">删除</button>
      </div>

</details></div><div v-show="section==='practice'"><div class="study-picker"><label for="study-node">选择考点</label><select id="study-node" v-model="selectedNodeId"><option :value="null">请选择一个考点</option><option v-for="n in state.nodes" :key="n.id" :value="n.id">{{n.title}}</option></select></div>      <!-- 节点详情 -->
      <div v-if="selectedNode" id="node-detail" class="node-detail">
        <h4>{{ selectedNode.title }}</h4>
        <nav class="workspace-tabs"><button :class="{active:studyMode==='question'}" @click="studyMode='question'">做一道题</button><button :class="{active:studyMode==='assistant'}" @click="studyMode='assistant'">学习助手</button></nav>
        <details :open="evidenceOpen" class="secondary-details"><summary @click.prevent="evidenceOpen=!evidenceOpen">原文出处与学习依据 · 第 {{selectedNode.page_no}} 页 · {{statusLabel(selectedNode.status)}}</summary>
        <div class="kv"><b>能力目标：</b>{{ selectedNode.ability_goal }}</div>
        <div class="kv">
          <b>出处：</b>第 {{ selectedNode.page_no }} 页
          <span v-if="selectedNode.evidence_verified" class="verified">✓ 引文已在原文核对</span>
          <button class="link-btn" @click="openPage = selectedNode.page_no">
            {{ openPage === selectedNode.page_no ? '收起原文' : '查看该页原文' }}
          </button>
          <PdfPagePreview
            :material-id="state.material.id"
            :page-no="selectedNode.page_no"
            :can-reupload="Boolean(state.material.is_owner && !state.material.source_available)"
            @updated="onSourceUpdated"
          />
        </div>
        <blockquote class="quote">“{{ selectedNode.evidence_quote }}”</blockquote>
        <div v-if="openPage === selectedNode.page_no && pageText" class="page-text">
          <div class="page-text-head">材料第 {{ selectedNode.page_no }} 页原文</div>
          <pre>{{ pageText }}</pre>
        </div>

        <div class="kv"><b>当前状态：</b><span class="status-badge" :class="statusClass(selectedNode.status)">{{ statusLabel(selectedNode.status) }}</span></div>
        <div v-if="selectedNode.statusRule" class="kv muted">状态规则：{{ selectedNode.statusRule }}</div>
        <div v-if="selectedNode.independent_questions !== undefined" class="kv muted">
          依据：最近练习 {{ selectedNode.last_practiced_at || '暂无' }}；独立作答
          {{ selectedNode.independent_questions }} 道不同题目、独立答对 {{ selectedNode.independent_correct || 0 }} 道；
          <span v-if="selectedNode.hint_attempts">提示辅助 {{ selectedNode.hint_attempts }} 次（答对 {{ selectedNode.hint_correct || 0 }} 次，不计入独立）；</span>
          <span v-if="selectedNode.redo_attempts">原题重做 {{ selectedNode.redo_attempts }} 次（答对 {{ selectedNode.redo_correct || 0 }} 次，不计入独立）；</span>
          <span v-if="selectedNode.legacy_attempts">历史记录未区分 {{ selectedNode.legacy_attempts }} 条（不计入独立）；</span>
          最近一次{{ selectedNode.last_outcome === 'correct' ? '答对' : selectedNode.last_outcome === 'wrong' ? '答错' : '暂无' }}。
        </div>
        <div v-if="selectedNode.is_new"><span class="muted">新考点，默认未测（暂无历史作答）。</span></div>
        <div v-else>
          <b>历史作答：</b>
          <span v-if="selectedNode.history.length === 0" class="muted">暂无本人历史作答（未测）</span>
          <span v-else class="muted">本人共 {{ selectedNode.history.length }} 条相关作答（{{ selectedNode.evidence }}）</span>
        </div>

        </details><div v-show="studyMode==='question'" v-if="!selectedNode.legacy_point_id" id="node-practice">
          <NodePractice
            :material-id="state.material.id"
            :node-id="selectedNode.id"
            :node-title="selectedNode.title"
            :page-no="selectedNode.page_no"
            :evidence-quote="selectedNode.evidence_quote"
            :node-status="selectedNode.status"
            with-hint
            @answered="onNodeAnswered"
          />
        </div>
        <div v-if="selectedNode.legacy_point_id" class="sample-note">
          一次函数固定示例保留在未导入材料时的诊断地图；该材料考点暂无新材料 AI 题目，请使用下方示例或切换新材料。
        </div>

        <div v-show="studyMode==='assistant'" id="node-assistant">
          <MaterialAssistant
            :material-id="state.material.id"
            :node-id="selectedNode.id"
            :node-title="selectedNode.title"
            :page-no="selectedNode.page_no"
          />
        </div>
      </div>

</div><div v-show="section==='plan'">      <!-- 按当前考试范围的今日计划 -->
      <h4 class="mini-head">当前考试 · 统一复习计划（每日 {{ state.plan.exam_budget || state.plan.budget }} 分钟）</h4>
      <div v-if="state.plan.material_note" class="sample-note">{{ state.plan.material_note }}</div>
      <div v-if="state.plan.note" class="sample-note">{{ state.plan.note }}</div>
      <div v-if="state.plan.fitted.length === 0" class="muted">今天暂未排入本材料任务，可查看考试范围、预算和下面的复习安排。</div>
      <div
        v-for="t in state.plan.fitted"
        :key="t.key"
        class="task-item"
        :class="{ 'task-clickable': t.available }"
        @click="startTask(t)"
      >
        <div class="task-time">{{ t.minutes }}′</div>
<div class="task-body">
            <div class="task-name">
              {{ t.title }}
              <span v-if="t.review" class="review-pill">间隔复习</span>
            </div>
          <div class="task-meta">对应考点：{{ t.pointName }}</div>
          <div class="task-basis">推荐依据：{{ t.basis }}</div>
          <div v-if="t.review" class="task-review">
            上次练习：{{ t.lastPracticedAt || '暂无' }} · 建议复习：{{ t.nextReviewAt || '立即' }} · {{ t.reviewStatus }}
          </div>
          <div v-if="t.note" class="task-note">{{ t.note }}</div>
        </div>
        <button v-if="t.available" class="chip-btn mini" @click.stop="startTask(t)">开始练习</button>
        <span v-else class="task-unavailable">暂无材料题</span>
      </div>
      <div class="plan-counts muted">
        今日安排 {{ state.plan.fitted_count ?? state.plan.fitted.length }} 项 ·
        范围内 {{ state.plan.scope_task_count ?? (state.plan.fitted.length + state.plan.deferred.length + (state.plan.review_scheduled?.length || 0)) }} 项 ·
        顺延 {{ state.plan.deferred_count ?? state.plan.deferred.length }} 项 ·
        任务时长为预计值（非实际学习耗时）
      </div>
      <div class="plan-total">
        <span>{{ state.plan.scope === 'exam_material' ? '本材料已排 / 考试统一计划' : '计划总时长' }}</span>
        <span v-if="state.plan.scope === 'exam_material'">
          {{ state.plan.total }} 分钟 / {{ state.plan.exam_total }}/{{ state.plan.exam_budget }} 分钟
        </span>
        <span v-else>{{ state.plan.total }} / {{ state.plan.budget }} 分钟</span>
      </div>
      <template v-if="state.plan.deferred.length">
        <div class="mini-head">被顺延（{{ state.plan.deferred.length }}）</div>
        <div v-for="d in state.plan.deferred" :key="d.key" class="defer-item">
          <div class="defer-title">↷ {{ d.title }}（{{ d.pointName }}）</div>
          <div class="defer-reason">{{ d.reason }}</div>
        </div>
      </template>
      <template v-if="state.plan.review_scheduled?.length">
        <div class="mini-head">未到期间隔复习（不占用今日预算）</div>
        <div v-for="r in state.plan.review_scheduled" :key="r.key" class="defer-item">
          <div class="defer-title">⏳ {{ r.pointName }}</div>
          <div class="defer-reason">
            上次练习：{{ r.lastPracticedAt || '暂无' }} · 建议复习：{{ r.nextReviewAt || '—' }} · {{ r.reason }}
          </div>
        </div>
      </template>
      <template v-if="state.plan.exempted.length">
        <div class="mini-head">已掌握示例（不涉及新材料题）</div>
        <div v-for="e in state.plan.exempted" :key="e.pointName" class="defer-item">
          <div class="defer-title">✓ {{ e.pointName }}</div>
          <div class="defer-reason">{{ e.reason }}</div>
        </div>
      </template>
</div><div v-show="section==='share'">      <div v-if="state.share" class="share-box">
        <div class="share-head">
          <b>材料共享</b>
          <span class="share-badge" :class="shareBadgeClass(state.share.status)">{{ shareStatusLabel(state.share.status) }}</span>
        </div>
        <div class="muted">个人材料默认不公开；只有“确认共享”后才会进入课程公共空间。</div>
        <div v-if="state.share.page_count" class="share-scope">
          <div>原件总页数：{{ state.share.page_count }} 页</div>
          <div>已导入页码：{{ (state.share.imported_pages || []).join('、') || '—' }}</div>
          <div>
            对外共享页码：
            <b>{{ state.share.shared_pages ? state.share.shared_pages.join('、') : '未确认（其他用户暂不能读取原件）' }}</b>
          </div>
          <div v-if="state.share.status === 'submitted'" class="scope-warn">
            确认共享后，其他用户只能读取上面列出的共享页；未列出的页不提供预览或下载，所有者本人仍可访问完整原件。
          </div>
          <div v-if="state.share.status === 'confirmed' && !state.share.scope_known" class="scope-warn">
            旧共享记录缺少页码范围，其他用户访问原件会被拒绝；请撤回共享后重新提交，再确认页码范围。
          </div>
          <div v-if="state.share.source_note" class="muted">{{ state.share.source_note }}</div>
        </div>
        <div v-if="state.share.can_edit" class="share-actions">
          <select v-if="state.share.status === 'personal'" v-model="shareCourseId" class="mode-select">
            <option value="">选择课程</option>
            <option v-for="c in state.share.courses" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
          <button v-if="state.share.status === 'personal'" class="chip-btn mini" @click="onShare('submit')">提交共享</button>
          <button v-if="state.share.status === 'submitted'" class="chip-btn mini" @click="onShare('confirm')">确认共享（演示审核）</button>
          <button
            v-if="state.share.status === 'submitted' || state.share.status === 'confirmed'"
            class="chip-btn ghost mini danger"
            @click="onShare('retract')"
          >
            撤回共享
          </button>
        </div>
        <div v-else class="muted">共享状态由提交者管理。</div>
        <div v-if="state.share.course_name" class="muted">
          共享课程：{{ state.share.course_name }} · 提交者：{{ state.share.submitter_label }}
        </div>
      </div>

</div>
    </template>
    <div v-else-if="!loading && !showCatalog && !materials.length" class="muted" style="padding: 8px 0">
      还没有考试材料。点击「选择 PDF 文件」导入，系统会从材料中提取考点、页码与原文依据。
    </div>
  </section>
</template>

<style scoped>
.upload-row { display: flex; align-items: center; gap: 12px; flex-wrap: wrap; }
.upload-label { position: relative; overflow: hidden; cursor: pointer; }
.file-input { position: absolute; left: 0; top: 0; opacity: 0; width: 100%; height: 100%; cursor: pointer; }
.material-tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; }
.mat-tab { padding: 6px 10px; border-radius: 9px; background: #eef1f8; color: #555f78; font-size: 12px; font-weight: 600; }
.mat-tab.active { background: var(--brand-soft); color: var(--brand); outline: 1px solid var(--brand); }
.mat-meta { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin-top: 12px; font-size: 13px; }
.sample-note { margin-top: 8px; background: #fdf1dc; color: #9a6200; border-radius: 8px; padding: 8px 10px; font-size: 12px; }
.node-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 12px; }
.knode { text-align: left; border: 2px solid var(--line); border-radius: 12px; padding: 10px; background: #fff; display: flex; flex-direction: column; gap: 6px; }
.knode.active { border-color: var(--brand); background: var(--brand-soft); }
.knode-title { font-weight: 700; font-size: 13px; }
.knode-meta { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.page-badge { font-size: 11px; font-weight: 700; color: #2c3f8f; background: #e8eeff; border-radius: 6px; padding: 1px 7px; }
.unverified { font-size: 11px; color: var(--danger); }
.node-detail { margin-top: 14px; border: 1px solid var(--line); border-radius: 12px; padding: 12px 14px; background: #f9fbff; }
.node-detail h4 { margin: 0 0 8px; }
.kv { font-size: 13px; margin: 6px 0; }
.verified { color: var(--mastered); font-size: 12px; margin-left: 6px; }
.link-btn { color: var(--brand); font-size: 12px; margin-left: 8px; text-decoration: underline; }
.quote { border: 0; background: #edf1fa; margin: 8px 0; padding: 8px 12px; color: #464f66; font-size: 13px; border-radius: 8px; }
.page-text { margin-top: 8px; border: 1px dashed #c3cdf0; border-radius: 8px; padding: 8px 10px; background: #fff; }
.page-text-head { font-size: 12px; font-weight: 700; color: var(--muted); margin-bottom: 4px; }
.page-text pre { white-space: pre-wrap; font-family: inherit; font-size: 12px; color: #48537a; margin: 0; }
.edge-row { display: flex; align-items: center; gap: 8px; padding: 8px 0; border-bottom: 1px dashed var(--line); font-size: 13px; flex-wrap: wrap; }
.edge-text { flex: 1; min-width: 160px; }
.edge-tag { font-size: 11px; font-weight: 700; padding: 1px 8px; border-radius: 999px; }
.edge-tag.ok { color: var(--mastered); background: var(--mastered-soft); }
.edge-tag.suggested { color: var(--hint); background: var(--hint-soft); }
.chip-btn.mini { padding: 4px 10px; font-size: 12px; border-radius: 8px; }
.chip-btn.mini.danger { color: var(--danger); background: #fdecee; }
.mode-select { padding: 6px 8px; border-radius: 9px; border: 1px solid var(--line); background: #fff; font-size: 12px; color: #555f78; }
.page-input { width: 74px; padding: 6px 8px; border-radius: 9px; border: 1px solid var(--line); background: #fff; font-size: 12px; color: #555f78; }
.upload-tip { font-size: 11px; }
.mode-badge { font-size: 11px; font-weight: 700; padding: 2px 8px; border-radius: 999px; }
.mode-badge.real { color: #fff; background: var(--brand); }
.mode-badge.sample { color: #9a6200; background: #fdf1dc; }
.feedback.err { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.share-box { margin-top: 10px; border: 1px solid #c9d6ff; border-radius: 10px; padding: 10px 12px; background: #f9fbff; font-size: 12px; }
.share-head { display: flex; align-items: center; gap: 8px; margin-bottom: 4px; }
.share-badge { font-size: 11px; font-weight: 700; padding: 1px 8px; border-radius: 999px; background: #eef1f8; color: #555f78; }
.share-badge.confirmed { color: var(--mastered); background: var(--mastered-soft); }
.share-badge.submitted { color: #9a6200; background: #fdf1dc; }
.share-badge.personal { color: #555f78; background: #eef1f8; }
.share-actions { display: flex; align-items: center; gap: 8px; flex-wrap: wrap; margin-top: 8px; }
.share-scope { margin-top: 6px; display: flex; flex-direction: column; gap: 2px; }
.enroll-row { margin-top: 8px; display: flex; align-items: center; gap: 8px; flex-wrap: wrap; font-size: 12px; }
.enroll-badge { font-size: 11px; font-weight: 700; padding: 1px 8px; border-radius: 999px; }
.enroll-badge.on { color: var(--mastered); background: var(--mastered-soft); }
.enroll-badge.off { color: #9a6200; background: #fdf1dc; }
.plan-counts { font-size: 12px; margin: 6px 0 2px; }
.scope-warn { color: #9a6200; background: #fdf1dc; border-radius: 6px; padding: 4px 8px; margin-top: 2px; }
.task-clickable { cursor: pointer; }
.task-unavailable { font-size: 11px; color: #9a6200; background: #fdf1dc; border-radius: 8px; padding: 3px 8px; }
.task-note { font-size: 11px; color: #9a6200; margin-top: 4px; }
.task-review { font-size: 11px; color: #2c3f8f; margin-top: 4px; }
.plan-rule { font-size: 11px; margin-top: 4px; }
.qcount { font-size: 11px; color: var(--muted); background: #eef1f8; border-radius: 6px; padding: 1px 6px; }
.material-catalog { margin-top: 14px; display: flex; flex-direction: column; gap: 10px; }
.catalog-toolbar { display: flex; gap: 8px; flex-wrap: wrap; }
.catalog-toolbar input { flex: 1; min-width: 180px; border: 1px solid var(--line); border-radius: 10px; padding: 9px 11px; font: inherit; font-size: 13px; background: #fff; }
.catalog-toolbar select { border: 1px solid var(--line); border-radius: 10px; padding: 9px 11px; font: inherit; font-size: 13px; background: #fff; }
.catalog-grid { display: grid; grid-template-columns: repeat(auto-fill, minmax(220px, 1fr)); gap: 10px; }
.catalog-card { position: relative; display: flex; flex-direction: column; gap: 5px; text-align: left; border: 1px solid var(--line); border-radius: 13px; padding: 12px 13px; background: #fff; cursor: pointer; color: #2c3a5c; transition: border-color .15s ease, box-shadow .15s ease; }
.catalog-card:hover { border-color: #b8cbff; box-shadow: 0 4px 14px rgba(47, 107, 255, .08); }
.catalog-card.active { border-color: #2f6bff; background: #f6f9ff; box-shadow: 0 0 0 1px #2f6bff inset; }
.catalog-name { font-weight: 700; font-size: 13px; word-break: break-all; }
.catalog-meta { font-size: 11px; color: var(--muted); }
.catalog-tag { align-self: flex-start; font-size: 10px; font-weight: 700; border-radius: 999px; padding: 1px 8px; }
.catalog-tag.real { color: #1f7a4d; background: #e7f6ee; }
.catalog-tag.sample { color: #9a6200; background: #fdf1dc; }
.catalog-card em { position: absolute; top: 9px; right: 10px; font-style: normal; font-size: 10px; font-weight: 700; color: #2f6bff; }
.catalog-tags { display: flex; gap: 4px; flex-wrap: wrap; align-items: center; }
.catalog-tag.shared { color: #1f7a4d; background: #e7f6ee; }
.catalog-tag.personal { color: #5a6480; background: #eef1f8; }
.catalog-tag.exam { color: #2f6bff; background: #e8eeff; }
.catalog-empty { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; }
.catalog-back { margin: 12px 0 4px; }
.catalog-toolbar select { max-width: 220px; }
@media (max-width: 760px) { .catalog-grid { grid-template-columns: 1fr; } .catalog-toolbar input, .catalog-toolbar select { width: 100%; } }
</style>