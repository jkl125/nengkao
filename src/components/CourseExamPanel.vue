<script setup lang="ts">
import { computed, nextTick, onMounted, ref } from 'vue'
import { useCourses } from '../composables/useCourses'
import { statusClass, statusLabel } from '../logic/status'
import NodePractice from './NodePractice.vue'
import MaterialAssistant from './MaterialAssistant.vue'
import PdfPagePreview from './PdfPagePreview.vue'
import KnowledgeGraph from './KnowledgeGraph.vue'
import { openStudy, saveMapState } from '../logic/pointRoute'

const {
  exams,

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
  setExam,
  selectCourse,
  applyExam,
  createExam,
  updateExam
} = useCourses()

const courseSection = ref('map')
const examDate = ref('')
const dailyMinutes = ref(30)
const showCreate = ref(false)
const showEdit = ref(false)
const editName = ref('')
const editScope = ref('')
const newName = ref('')
const newDate = ref('')
const newMinutes = ref(30)
const newScope = ref('')
const newCourseIds = ref<string[]>([])
const selectedSharedNodeId = ref<string | null>(null)
const coursePageOpen = ref(false)

const practiceNode = computed(() => {
  if (!selectedSharedNodeId.value || !detail.value) return null
  return detail.value.nodes.find((n: any) => n.id === selectedSharedNodeId.value) || null
})


function shareLabel(s: string) {
  if (s === 'confirmed') return '已确认共享'
  if (s === 'submitted') return '待确认'
  return '个人'
}

function syncExamFields() {
  const s = selectedExam.value?.settings
  examDate.value = s?.exam_date || ''
  dailyMinutes.value = s?.daily_minutes || 30
  editName.value = selectedExam.value?.name || ''
  editScope.value = (selectedExam.value?.scope_titles || []).join('、')
}

onMounted(async () => {
  await loadAll()
  syncExamFields()
})

async function onExamChange() {
  await setExam(selectedExamId.value)
  syncExamFields()
  selectedSharedNodeId.value = null
  window.dispatchEvent(new CustomEvent('nengkao:context-changed', {
    detail: { examId: selectedExamId.value, courseId: selectedCourseId.value }
  }))
}

async function saveExam() {
  if (!selectedExamId.value) return
  try {
    await applyExam(selectedExamId.value, examDate.value, dailyMinutes.value)
    await loadAll()
    syncExamFields()
  } catch {
    /* error is exposed by the composable */
  }
}

function toggleCreate() {
  showCreate.value = !showCreate.value
  if (showCreate.value) {
    newCourseIds.value = examCourses.value.map((c) => c.id)
    if (!newCourseIds.value.length) newCourseIds.value = courses.value.map((c) => c.id)
    newMinutes.value = dailyMinutes.value || 30
    newDate.value = examDate.value || ''
  }
}

async function submitCreate() {
  if (!newName.value.trim() || !newCourseIds.value.length) return
  try {
    await createExam({
      name: newName.value.trim(),
      exam_date: newDate.value,
      daily_minutes: newMinutes.value,
      course_ids: newCourseIds.value,
      scope_titles: newScope.value.split(/[,，、]/).map((s) => s.trim()).filter(Boolean),
      description: '用户创建的演示考试'
    })
    showCreate.value = false
    newName.value = ''
    newScope.value = ''
    await loadAll()
    syncExamFields()
    selectedSharedNodeId.value = null
  } catch {
    /* error is exposed by the composable */
  }
}

function toggleEdit() {
  showEdit.value = !showEdit.value
  if (showEdit.value) {
    showEdit.value = true
    editName.value = selectedExam.value?.name || ''
    editScope.value = (selectedExam.value?.scope_titles || []).join('、')
  }
}

async function submitEdit() {
  if (!selectedExamId.value || !editName.value.trim()) return
  try {
    await updateExam(selectedExamId.value, {
      name: editName.value.trim(),
      exam_date: examDate.value || null,
      daily_minutes: dailyMinutes.value,
      scope_titles: editScope.value.split(/[,，、]/).map((s) => s.trim()).filter(Boolean)
    })
    showEdit.value = false
    await loadAll()
    syncExamFields()
  } catch {
    /* error is exposed by the composable */
  }
}

async function openCourse(id: string) {
  selectedSharedNodeId.value = null
  coursePageOpen.value = false
  await selectCourse(id)
  window.dispatchEvent(new CustomEvent('nengkao:context-changed', { detail: { courseId: id } }))
}

async function selectNode(n: any) {
  courseSection.value='study'
  selectedSharedNodeId.value = n.id
  coursePageOpen.value = false
  await nextTick()
  document.getElementById('course-practice')?.scrollIntoView({ behavior: 'smooth', block: 'center' })
}

function openFromMap(n: any, tab: 'practice' | 'source' | 'assistant') {
  if (!n?.material_id) return
  saveMapState({
    source: 'course',
    examId: selectedExamId.value || undefined,
    courseId: detail.value?.course.id,
    view: 'graph',
    search: '',
    status: 'all',
    materialKey: '',
    selectedId: n.id,
  })
  openStudy({
    examId: selectedExamId.value || undefined,
    courseId: detail.value?.course.id,
    materialId: n.material_id,
    nodeId: n.id,
    pageNo: n.page_no,
    tab,
    source: 'course',
  })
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

function scrollToId(id: string) {
  if (id === 'mistakes') { window.location.hash = '/practice'; return }
  courseSection.value = id === 'course-plan' ? 'plan' : 'map'
  void nextTick(() => document.getElementById(id)?.scrollIntoView({ behavior: 'smooth', block: 'start' }))
}

async function startTask(t: any) {
  if (!t?.available || t?.action !== 'practice' || !t.nodeId) return
  courseSection.value='map'
  const node = detail.value?.nodes.find((n: any) => n.id === t.nodeId)
  if (node) await selectNode(node)
}

async function onAnswered() {
  if (selectedCourseId.value) await loadCourse(selectedCourseId.value)
}

function retry() {
  loadAll().then(syncExamFields)
}
</script>

<template>
  <section class="card course-workspace">
    <nav class="workspace-tabs"><button :class="{active:courseSection==='map'}" @click="courseSection='map'">共享课程</button><button :class="{active:courseSection==='study'}" :disabled="!detail?.nodes.length" @click="courseSection='study';selectedSharedNodeId=selectedSharedNodeId||detail?.nodes[0]?.id||null">开始学习</button><button :class="{active:courseSection==='plan'}" @click="courseSection='plan'">统一计划</button><button :class="{active:courseSection==='settings'}" @click="courseSection='settings'">考试设置</button></nav>

    <div v-show="courseSection==='settings'">    <div class="exam-toolbar">
      <label class="exam-field">当前考试<select aria-label="当前考试" v-model="selectedExamId" class="mode-select" @change="onExamChange">
        <option value="">选择考试</option>
        <option v-for="e in exams" :key="e.id" :value="e.id">{{ e.name }}{{ e.is_current ? '（当前）' : '' }}</option>
      </select></label>
      <label class="exam-field">考试日期<input aria-label="考试日期" v-model="examDate" type="date" class="date-input" /></label>
      <label class="exam-field">每日可用（分钟）<input aria-label="每日可用（分钟）" v-model.number="dailyMinutes" type="number" min="5" max="180" class="minute-input" /></label>
      <button class="primary-btn" :disabled="!selectedExamId || loading" @click="saveExam">使用此考试</button>
      <button v-if="selectedExam?.editable" class="chip-btn ghost" @click="toggleEdit">{{ showEdit ? '收起编辑' : '编辑我的考试' }}</button>
      <button class="chip-btn ghost" @click="toggleCreate">{{ showCreate ? '收起新建' : '新建考试' }}</button>
    </div>
</div>    <div v-if="selectedExam && courseSection!=='settings'" class="muted exam-hint">
      <span class="exam-kind" :class="selectedExam.is_public ? 'public' : 'personal'">
        {{ selectedExam.is_public ? '公共考试（只读）' : '我的考试（可编辑）' }}
      </span>
      <div class="exam-context-copy"><b>{{ selectedExam.name }}</b><span>关联课程：{{ selectedExam.courses.map((c) => c.name).join('、') || '暂无' }}</span>
      <span>考试范围：{{ selectedExam.scope_titles.length ? selectedExam.scope_titles.join('、') : '全部课程节点' }}</span></div>
    </div>
    <div v-if="!selectedExam && exams.length" class="muted exam-hint">选择已有考试，或新建考试并填写日期/每日时间。</div>

    <details v-if="selectedExam && courseSection==='settings'" class="exam-dashboard-wrap"><summary>查看当前考试概况</summary><div class="exam-dashboard">
      <div class="dash-item">
        <span>当前考试</span>
        <b>{{ selectedExam.name }}</b>
      </div>
      <div class="dash-item">
        <span>关联课程</span>
        <b>{{ selectedExam.courses.map((c) => c.name).join('、') || '暂无' }}</b>
      </div>
      <div class="dash-item">
        <span>考试范围</span>
        <b>{{ selectedExam.scope_titles.length ? selectedExam.scope_titles.join('、') : '全部课程节点' }}</b>
      </div>
      <div class="dash-item">
        <span>日期 / 每日时间</span>
        <b>{{ examDate || '未设置' }} · {{ dailyMinutes }} 分钟</b>
      </div>
      <div class="dash-item">
        <span>今日计划（考试统一预算）</span>
        <b v-if="examPlan">今日 {{ examPlan.fitted_count ?? examPlan.fitted.length }} 项 · 范围内 {{ examPlan.scope_task_count ?? (examPlan.fitted.length + examPlan.deferred.length + (examPlan.review_scheduled?.length || 0)) }} 项 · 顺延 {{ examPlan.deferred_count ?? examPlan.deferred.length }} 项 · {{ examPlan.total }}/{{ examPlan.budget }} 分钟</b>
        <b v-else>{{ detail ? `${detail.plan.fitted.length} 项 · ${detail.plan.total}/${detail.plan.budget} 分钟` : '加载中…' }}</b>
      </div>
      <div class="dash-actions">
        <button class="chip-btn mini" @click="scrollToId('course-plan')">今日计划</button>
        <button class="chip-btn ghost mini" @click="scrollToId('course-map')">知识地图</button>
        <button class="chip-btn ghost mini" @click="scrollToId('mistakes')">练习与错题</button>
      </div>
    </div></details>

    <div v-if="showEdit && selectedExam?.editable" class="create-exam">
      <div class="create-grid">
        <label>考试名称<input v-model="editName" /></label>
        <label>考试日期<input v-model="examDate" type="date" /></label>
        <label>每日可用<input v-model.number="dailyMinutes" type="number" min="5" max="180" /> 分钟</label>
      </div>
      <div class="scope-row">
        <span>考试范围（可选）：</span>
        <input v-model="editScope" class="scope-input" placeholder="用逗号分隔考点名称；留空=全部课程节点" />
      </div>
      <div class="scope-row muted">改名、日期、每日时间与范围立即保存；公共考试不可编辑。</div>
      <button class="primary-btn" :disabled="loading || !editName.trim()" @click="submitEdit">保存考试信息</button>
    </div>

    <div v-if="showCreate && courseSection==='settings'" class="create-exam">
      <div class="create-grid">
        <label>考试名称<input v-model="newName" placeholder="如：考研数学冲刺" /></label>
        <label>考试日期<input v-model="newDate" type="date" /></label>
        <label>每日可用<input v-model.number="newMinutes" type="number" min="5" max="180" /> 分钟</label>
      </div>
      <div class="scope-row">
        <span>关联课程：</span>
        <label v-for="c in courses" :key="c.id" class="check-label">
          <input v-model="newCourseIds" type="checkbox" :value="c.id" /> {{ c.name }}
        </label>
      </div>
      <div class="scope-row">
        <span>考试范围（可选）：</span>
        <input v-model="newScope" class="scope-input" placeholder="用逗号分隔考点名称；留空=全部课程节点" />
      </div>
      <button class="primary-btn" :disabled="loading || !newName.trim() || !newCourseIds.length" @click="submitCreate">
        创建并使用
      </button>
    </div>

    <div v-if="error" class="feedback err">
      {{ error }}
      <button class="link-btn" @click="retry">重试</button>
    </div>

    <div v-if="examCourses.length && courseSection!=='settings'" class="course-tabs">
      <button
        v-for="c in examCourses"
        :key="c.id"
        class="course-tab"
        :class="{ active: selectedCourseId === c.id }"
        @click="openCourse(c.id)"
      >
        {{ c.name }}
      </button>
      <button class="chip-btn ghost mini" @click="retry">刷新共享内容</button>
    </div>

    <template v-if="detail && courseSection!=='settings'">
      <div class="course-head">
        <div>
          <b>{{ detail.course.name }}</b>
          <span class="muted"> · 已确认共享 {{ detail.materials.length }} 份材料 / {{ detail.nodes.length }} 个考点</span>
        </div>
        <span class="muted">我的每日可用：{{ detail.plan.budget }} 分钟 · 距考试 {{ detail.days }} 天</span>
      </div>
      <details v-if="detail.plan_note" class="course-plan-note"><summary>查看计划依据与范围说明</summary><p>{{ detail.plan_note }}</p></details>

<div v-show="courseSection==='map'">      <div id="course-map">
        <KnowledgeGraph
          :nodes="detail.nodes"
          :edges="detail.edges"
          :selected-id="selectedSharedNodeId"
          empty-text="当前课程暂无共享考点。"
          @select="onMapSelect"
          @practice="onMapPractice"
          @show-page="onMapShowPage"
          @assistant="onMapAssistant"
        />
      </div>

      <details class="secondary-details"><summary>资料来源与考点列表（{{detail.nodes.length}}）</summary><div v-if="detail.materials.length" class="shared-materials">
        <div class="mini-head">共享资料（仅已确认）</div>
        <div v-for="m in detail.materials" :key="m.id" class="shared-material-row">
          <span class="shared-file">{{ m.filename }}</span>
          <span class="muted">提交者：{{ m.submitter_label }} · {{ m.page_count }} 页</span>
          <span class="share-badge confirmed">{{ shareLabel(m.share_status) }}</span>
        </div>
      </div>
      <div v-else class="sample-note">
        该课程暂无已确认共享资料。个人材料默认不公开；在材料面板提交共享并点击“确认共享”后，这里才会出现。
      </div>

      <template v-if="detail.nodes.length">
        <div class="node-grid">
          <button
            v-for="n in detail.nodes"
            :key="n.id"
            class="knode"
            :class="{ active: selectedSharedNodeId === n.id, 'out-scope': !n.in_scope }"
            @click="selectNode(n)"
          >
            <span class="knode-title">{{ n.title }}</span>
            <span class="knode-meta">
              <span class="page-badge">第 {{ n.page_no }} 页</span>
              <span class="status-badge" :class="statusClass(n.status)">{{ statusLabel(n.status) }}</span>
              <span v-if="!n.in_scope" class="scope-badge">范围外</span>
            </span>
            <span class="muted shared-node-meta">{{ n.material_filename }} · {{ n.submitter_label }}</span>
          </button>
        </div>

      </template></details></div><div v-show="courseSection==='study'">
        <div v-if="practiceNode" id="course-detail" class="node-detail">
          <h4>{{ practiceNode.title }}</h4>
          <div class="kv"><b>能力目标：</b>{{ practiceNode.ability_goal }}</div>
          <div class="kv">
            <b>出处：</b>第 {{ practiceNode.page_no }} 页 · {{ practiceNode.material_filename }} · 提交者 {{ practiceNode.submitter_label }}
            <span v-if="practiceNode.evidence_verified" class="verified">✓ 引文已核对</span>
            <PdfPagePreview :material-id="practiceNode.material_id" :page-no="practiceNode.page_no" />
          </div>
          <blockquote class="quote">“{{ practiceNode.evidence_quote }}”</blockquote>
          <button class="link-btn" @click="coursePageOpen = !coursePageOpen">
            {{ coursePageOpen ? '收起原文' : '查看该页原文' }}
          </button>
          <div v-if="coursePageOpen" class="page-text">
            <div class="page-text-head">材料第 {{ practiceNode.page_no }} 页原文</div>
            <pre v-if="practiceNode.page_text">{{ practiceNode.page_text }}</pre>
            <pre v-else>{{ practiceNode.evidence_quote }}</pre>
          </div>
          <span class="status-badge" :class="statusClass(practiceNode.status)">{{ statusLabel(practiceNode.status) }}</span>
          <div v-if="practiceNode.statusRule" class="kv muted">状态规则：{{ practiceNode.statusRule }}</div>
          <div v-if="practiceNode.independent_questions !== undefined" class="kv muted">
            依据：最近练习 {{ practiceNode.last_practiced_at || '暂无' }}；独立作答
            {{ practiceNode.independent_questions }} 道不同题目、独立答对 {{ practiceNode.independent_correct || 0 }} 道；
            <span v-if="practiceNode.hint_attempts">提示辅助 {{ practiceNode.hint_attempts }} 次（答对 {{ practiceNode.hint_correct || 0 }} 次，不计入独立）；</span>
            <span v-if="practiceNode.redo_attempts">原题重做 {{ practiceNode.redo_attempts }} 次（答对 {{ practiceNode.redo_correct || 0 }} 次，不计入独立）；</span>
            <span v-if="practiceNode.legacy_attempts">历史记录未区分 {{ practiceNode.legacy_attempts }} 条（不计入独立）；</span>
            最近一次{{ practiceNode.last_outcome === 'correct' ? '答对' : practiceNode.last_outcome === 'wrong' ? '答错' : '暂无' }}。
          </div>
          <div id="course-practice">
            <NodePractice
              :material-id="practiceNode.material_id"
              :node-id="practiceNode.id"
              :node-title="practiceNode.title"
              :page-no="practiceNode.page_no"
              :evidence-quote="practiceNode.evidence_quote"
              :node-status="practiceNode.status"
              :legacy="Boolean(practiceNode.legacy_point_id)"
              with-hint
              @answered="onAnswered"
            />
          </div>
          <div id="course-assistant">
            <MaterialAssistant
              v-if="!practiceNode.legacy_point_id"
              :material-id="practiceNode.material_id"
              :node-id="practiceNode.id"
              :node-title="practiceNode.title"
              :page-no="practiceNode.page_no"
            />
          </div>
        </div>
      <div v-if="!practiceNode" class="muted">从课程地图或列表选择一个考点。</div>

      </div><div v-show="courseSection==='map'"><details class="secondary-details"><summary>共享先修关系（{{detail.edges.length}}）</summary><h4 class="mini-head">共享先修关系</h4>
      <div v-if="detail.edges.length === 0" class="muted">暂无已共享关系。</div>
      <div v-for="e in detail.edges" :key="e.id" class="edge-row">
        <span class="edge-text">{{ e.fromTitle }} → {{ e.toTitle }}</span>
        <span class="edge-tag" :class="e.confirmed ? 'ok' : 'suggested'">{{ e.confirmed ? '已确认' : '建议关系' }}</span>
      </div>

</details></div><div v-show="courseSection==='plan'">      <h4 id="course-plan" class="mini-head">考试统一复习计划（每日 {{ examPlan?.budget || detail.plan.budget }} 分钟）</h4>
      <div v-if="examPlan?.note" class="sample-note">{{ examPlan.note }}</div>
      <div v-if="examPlan?.groups?.length" class="plan-groups">
        <div class="plan-groups-head">按课程分组（合计不得超过考试每日预算）</div>
        <div
          v-for="g in examPlan.groups"
          :key="g.course_id"
          class="plan-group-row"
          :class="{ active: g.course_id === detail.course.id }"
        >
          <span class="plan-group-name">{{ g.course_name }}</span>
          <span class="muted">
            {{ g.total }} 分钟 · 今日 {{ g.fitted_count ?? g.fitted.length }} 项 / 范围内
            {{ g.scope_task_count ?? (g.fitted.length + g.deferred.length + (g.review_scheduled?.length || 0)) }} 项 / 顺延
            {{ g.deferred_count ?? g.deferred.length }} 项
          </span>
        </div>
        <div class="plan-total">
          <span>考试统一计划合计</span>
          <span>{{ examPlan.total }} / {{ examPlan.budget }} 分钟</span>
        </div>
      </div>
      <div class="mini-head">当前课程任务：{{ detail.course.name }}</div>
      <div v-if="detail.plan.note" class="sample-note">{{ detail.plan.note }}</div>
      <div v-if="detail.plan.capacityNote" class="sample-note">{{ detail.plan.capacityNote }}</div>
      <div v-if="detail.plan.statusRule" class="muted plan-rule">计划规则：{{ detail.plan.statusRule }}</div>
      <div class="plan-counts muted">
        当前课程：今日安排 {{ detail.plan.fitted_count ?? detail.plan.fitted.length }} 项 ·
        范围内 {{ detail.plan.scope_task_count ?? (detail.plan.fitted.length + detail.plan.deferred.length + (detail.plan.review_scheduled?.length || 0)) }} 项 ·
        顺延 {{ detail.plan.deferred_count ?? detail.plan.deferred.length }} 项 ·
        任务时长为预计值（非实际学习耗时）
      </div>
      <div v-if="detail.plan.fitted.length === 0" class="muted">今天暂未排入本课程任务，可查看下面的顺延与复习安排。</div>
      <div
        v-for="t in detail.plan.fitted"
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
      <div class="plan-total">
        <span>{{ detail.plan.scope === 'exam_course' ? '本课程已排 / 考试统一计划' : '计划总时长' }}</span>
        <span v-if="detail.plan.scope === 'exam_course'">
          {{ detail.plan.total }} 分钟 / {{ detail.plan.exam_total }}/{{ detail.plan.exam_budget }} 分钟
        </span>
        <span v-else>{{ detail.plan.total }} / {{ detail.plan.budget }} 分钟</span>
      </div>
      <template v-if="detail.plan.deferred.length">
        <div class="mini-head">被顺延（{{ detail.plan.deferred.length }}）</div>
        <div v-for="d in detail.plan.deferred" :key="d.key" class="defer-item">
          <div class="defer-title">↷ {{ d.title }}（{{ d.pointName }}）</div>
          <div class="defer-reason">{{ d.reason }}</div>
        </div>
      </template>
      <template v-if="detail.plan.review_scheduled?.length">
        <div class="mini-head">未到期间隔复习（不占用今日预算）</div>
        <div v-for="r in detail.plan.review_scheduled" :key="r.key" class="defer-item">
          <div class="defer-title">⏳ {{ r.pointName }}</div>
          <div class="defer-reason">
            上次练习：{{ r.lastPracticedAt || '暂无' }} · 建议复习：{{ r.nextReviewAt || '—' }} · {{ r.reason }}
          </div>
        </div>
      </template>
      <template v-if="detail.plan.exempted.length">
        <div class="mini-head">已掌握示例（不涉及新材料题）</div>
        <div v-for="e in detail.plan.exempted" :key="e.pointName" class="defer-item">
          <div class="defer-title">✓ {{ e.pointName }}</div>
          <div class="defer-reason">{{ e.reason }}</div>
        </div>
      </template>
</div>    </template>
    <div v-else-if="!loading && courseSection!=='settings'" class="muted" style="padding: 8px 0">
      选择考试和课程后，这里显示共享知识点、关系和资料。多人共享课程内容，但答题、掌握状态与计划各自独立。
    </div>
  </section>
</template>

<style scoped>
.exam-toolbar { display: flex; align-items: center; gap: 10px; flex-wrap: wrap; margin-top: 10px; }
.date-input, .minute-input, .create-grid input, .scope-input { padding: 6px 8px; border: 1px solid var(--line); border-radius: 9px; font-size: 12px; background: #fff; }
.minute-input { width: 64px; }
.exam-hint { margin-top: 8px; font-size: 12px; }
.exam-dashboard { margin-top: 10px; border: 1px solid #c9d6ff; border-radius: 12px; padding: 10px 12px; background: #f9fbff; display: grid; grid-template-columns: repeat(5, minmax(0, 1fr)); gap: 8px; align-items: stretch; }
.dash-item { font-size: 11px; color: var(--muted); display: flex; flex-direction: column; gap: 2px; min-width: 0; }
.dash-item b { color: var(--ink); font-size: 12px; font-weight: 700; overflow-wrap: anywhere; }
.dash-actions { grid-column: 1 / -1; display: flex; gap: 8px; flex-wrap: wrap; }
.link-btn { color: var(--brand); font-size: 12px; margin-left: 8px; text-decoration: underline; }
.page-text { margin-top: 8px; border: 1px dashed #c3cdf0; border-radius: 8px; padding: 8px 10px; background: #fff; }
.page-text-head { font-size: 12px; font-weight: 700; color: var(--muted); margin-bottom: 4px; }
.page-text pre { white-space: pre-wrap; font-family: inherit; font-size: 12px; color: #48537a; margin: 0; max-height: 160px; overflow: auto; }
.create-exam { margin-top: 12px; border: 1px dashed #c3cdf0; border-radius: 10px; padding: 10px; background: #f9fbff; }
.create-grid { display: grid; grid-template-columns: 1.2fr 1fr 0.9fr; gap: 10px; }
.create-grid label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: #555f78; }
.scope-row { display: flex; gap: 8px; align-items: center; flex-wrap: wrap; margin-top: 8px; font-size: 12px; }
.check-label { margin-right: 8px; }
.scope-input { flex: 1; min-width: 180px; }
.course-tabs { display: flex; gap: 8px; flex-wrap: wrap; margin-top: 12px; align-items: center; }
.course-tab { padding: 6px 10px; border-radius: 9px; background: #eef1f8; color: #555f78; font-size: 12px; font-weight: 600; }
.course-tab.active { background: var(--brand-soft); color: var(--brand); outline: 1px solid var(--brand); }
.course-head { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; margin-top: 12px; font-size: 13px; }
.shared-materials { margin-top: 10px; }
.shared-material-row { display: flex; gap: 10px; align-items: center; flex-wrap: wrap; padding: 6px 0; border-bottom: 1px dashed var(--line); font-size: 12px; }
.shared-file { font-weight: 700; }
.share-badge { font-size: 11px; font-weight: 700; padding: 1px 8px; border-radius: 999px; }
.share-badge.confirmed { color: var(--mastered); background: var(--mastered-soft); }
.node-grid { display: grid; grid-template-columns: 1fr 1fr; gap: 8px; margin-top: 12px; }
.knode { text-align: left; border: 2px solid var(--line); border-radius: 12px; padding: 10px; background: #fff; display: flex; flex-direction: column; gap: 6px; }
.knode.active { border-color: var(--brand); background: var(--brand-soft); }
.knode.out-scope { opacity: 0.72; }
.knode-title { font-weight: 700; font-size: 13px; }
.knode-meta { display: flex; gap: 6px; align-items: center; flex-wrap: wrap; }
.shared-node-meta { font-size: 11px; }
.scope-badge { font-size: 10px; color: #9a6200; background: #fdf1dc; border-radius: 6px; padding: 1px 6px; }
.node-detail { margin-top: 14px; border: 1px solid var(--line); border-radius: 12px; padding: 12px 14px; background: #f9fbff; }
.node-detail h4 { margin: 0 0 8px; }
.kv { font-size: 13px; margin: 6px 0; }
.verified { color: var(--mastered); font-size: 12px; margin-left: 6px; }
.quote { border-left: 3px solid var(--brand); background: #fff; margin: 8px 0; padding: 8px 12px; color: #464f66; font-size: 13px; border-radius: 0 8px 8px 0; }
.edge-row { display: flex; align-items: center; gap: 8px; padding: 8px 0; border-bottom: 1px dashed var(--line); font-size: 13px; flex-wrap: wrap; }
.edge-text { flex: 1; min-width: 160px; }
.edge-tag { font-size: 11px; font-weight: 700; padding: 1px 8px; border-radius: 999px; }
.edge-tag.ok { color: var(--mastered); background: var(--mastered-soft); }
.edge-tag.suggested { color: var(--hint); background: var(--hint-soft); }
.task-clickable { cursor: pointer; }
.task-unavailable { font-size: 11px; color: #9a6200; background: #fdf1dc; border-radius: 8px; padding: 3px 8px; }
.task-note { font-size: 11px; color: #9a6200; margin-top: 4px; }
.task-review { font-size: 11px; color: #2c3f8f; margin-top: 4px; }
.plan-rule { font-size: 11px; margin-top: 4px; }
.plan-groups { margin-top: 8px; border: 1px solid #c9d6ff; border-radius: 10px; padding: 8px 10px; background: #fff; }
.plan-groups-head { font-size: 11px; font-weight: 700; color: var(--muted); margin-bottom: 6px; }
.plan-counts { font-size: 12px; margin: 6px 0 2px; }
.plan-group-row { display: flex; justify-content: space-between; gap: 10px; padding: 4px 6px; border-radius: 8px; font-size: 12px; }
.plan-group-row.active { background: var(--brand-soft); color: var(--brand); font-weight: 700; }
.plan-group-name { font-weight: 700; }
@media (max-width: 720px) {
  .exam-dashboard { grid-template-columns: repeat(2, minmax(0, 1fr)); }
}

/* Course workspace: readable context, labelled settings and quiet secondary actions. */
.course-workspace.card{padding:0;background:transparent;border:0}
.course-workspace .workspace-tabs{margin:0 0 24px}
.course-workspace .workspace-tabs button{font-size:15px;min-height:48px;padding:10px 16px}
.course-workspace .exam-hint{display:flex;align-items:flex-start;gap:16px;padding:20px 0;margin:0 0 16px;border-bottom:1px solid var(--line);font-size:14px;line-height:1.7}
.exam-context-copy{display:flex;flex-direction:column;gap:4px;min-width:0;overflow-wrap:anywhere}
.exam-context-copy b{color:var(--ink);font-size:18px;font-weight:650;margin-bottom:4px}
.course-workspace .exam-kind{flex:none;margin-top:4px;border-radius:4px;padding:2px 8px;font-size:12px}
.course-workspace .exam-toolbar{display:flex;gap:16px;align-items:end;flex-wrap:wrap;padding:0 0 24px}
.exam-field{display:flex;flex-direction:column;gap:8px;font-size:14px;color:var(--muted)}
.course-workspace .exam-field input,.course-workspace .exam-field select{width:100%;min-width:0;min-height:46px;margin:0;font-size:15px}
.exam-field:first-child{flex:1;min-width:200px}.exam-field .minute-input{max-width:170px}
.course-workspace .course-tabs{gap:8px;margin:0 0 20px;align-items:center}
.course-workspace .course-tab{min-height:44px;padding:8px 12px;background:transparent;border:0;border-bottom:2px solid transparent;border-radius:0;font-size:15px;color:var(--muted);font-weight:500}
.course-workspace .course-tab.active{outline:0;color:var(--brand);border-bottom-color:var(--brand);font-weight:650;background:transparent}
.course-workspace .course-head{font-size:14px;line-height:1.7;gap:12px;margin-top:0}
.course-workspace .course-head b{font-size:16px;color:var(--ink)}
.course-workspace .course-head>div>.muted{display:block;margin-top:4px}
.course-plan-note{font-size:14px;color:var(--muted);margin:12px 0 24px;max-width:75ch}
.course-plan-note summary{min-height:44px;display:flex;align-items:center;cursor:pointer;color:var(--brand);list-style:revert}
.course-plan-note p{margin:0;padding:16px;background:#edf1f9;border-radius:10px;line-height:1.8}
.course-workspace .mini-head{font-size:17px;color:var(--ink);margin:28px 0 16px}
.course-workspace .exam-dashboard{background:transparent;border:0;padding:0;gap:20px;margin:8px 0 28px}
.course-workspace .dash-item{gap:6px;font-size:13px}.course-workspace .dash-item b{font-size:15px;font-weight:550;line-height:1.7}
.course-workspace .create-exam{padding:24px;background:white;border:1px solid var(--line);border-radius:12px;margin:16px 0 28px}
.course-workspace .create-grid{gap:20px}.course-workspace .create-grid label{font-size:14px;gap:8px}
.course-workspace .scope-row{font-size:14px;gap:12px;margin:20px 0;line-height:1.8}
.course-workspace .shared-material-row{font-size:14px;padding:14px 0;line-height:1.8}
.course-workspace .plan-groups{padding:0;border:0;border-radius:0;background:transparent;margin-bottom:28px}
.course-workspace .plan-groups-head{font-size:14px;font-weight:500;margin-bottom:12px}
.course-workspace .plan-group-row{font-size:14px;padding:16px 12px;border-bottom:1px solid var(--line);gap:20px;border-radius:0}
.course-workspace .plan-group-row.active{background:transparent;color:var(--ink);font-weight:500}
.course-workspace .plan-total{display:flex;justify-content:space-between;gap:20px;padding:16px 12px;font-weight:650;font-size:15px}
.course-workspace .plan-counts,.course-workspace .plan-rule{font-size:14px;line-height:1.8;margin:12px 0 20px}
.course-workspace .link-btn{min-height:44px;min-width:44px;padding:8px;border-radius:8px;background:transparent;font-size:14px;line-height:1.6}
@media(max-width:760px){
 .course-workspace .workspace-tabs{flex-wrap:nowrap;overflow-x:auto;gap:0;max-width:100%}
 .course-workspace .workspace-tabs button{white-space:nowrap;padding:10px 12px;font-size:14px}
 .course-workspace .exam-hint{flex-direction:column;gap:10px;padding-top:4px}
 .course-workspace .exam-toolbar{display:grid;grid-template-columns:minmax(0,1fr) minmax(0,1fr);gap:16px 12px}
 .exam-field:first-child{grid-column:1/-1;min-width:0}.exam-field .minute-input{max-width:none}
 .course-workspace .exam-toolbar>.primary-btn{grid-column:1/-1;width:100%}
 .course-workspace .create-grid{grid-template-columns:1fr;gap:16px}
 .course-workspace .create-exam{padding:20px 16px}
 .course-workspace .course-tabs{gap:4px}
 .course-workspace .course-head>div>.muted{display:block}
 .course-workspace .plan-group-row{flex-direction:column;gap:6px;padding:16px 0}
 .course-workspace .plan-total{padding:16px 0;align-items:start}
}
.product-shell .workspace-main[data-workspace] .course-workspace .exam-hint{margin:0 0 16px;padding:12px 0 20px;font-size:14px}
.product-shell .workspace-main[data-workspace] .course-workspace .exam-dashboard{background:transparent;border:0;padding:0;gap:20px}
.product-shell .workspace-main[data-workspace] .course-workspace .dash-item b{font-size:15px}
.product-shell .workspace-main[data-workspace] .course-workspace .plan-groups{border:0;background:transparent;padding:0}
.product-shell .workspace-main[data-workspace] .course-workspace .course-plan-note{margin:8px 0 16px}
@media(max-width:760px){.product-shell .workspace-main[data-workspace] .course-workspace .exam-hint{padding-top:4px}}
.exam-dashboard-wrap{margin:0 0 24px;color:var(--muted);font-size:14px}
.exam-dashboard-wrap>summary{min-height:44px;display:flex;align-items:center;cursor:pointer;color:var(--brand)}
.exam-dashboard-wrap[open]>summary{margin-bottom:16px}
</style>