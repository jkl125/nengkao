<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import KnowledgeGraph from './KnowledgeGraph.vue'
import { useCourses } from '../composables/useCourses'
import { useMaterials } from '../composables/useMaterials'
import { useWorkspace } from '../composables/useWorkspace'
import { useAccount } from '../composables/useAccount'
import { apiFetch, buildMapHash, openStudy, readMapState, readPointLink, saveMapState, type MapView } from '../logic/pointRoute'
import { statusClass, statusLabel } from '../logic/status'

interface AnyNode {
  id: string
  title: string
  status: string
  page_no: number
  material_id?: string
  material_filename?: string
  course_id?: string
  course_name?: string
  legacy_point_id?: string | null
  evidence_quote?: string
  ability_goal?: string
  in_scope?: boolean
  last_practiced_at?: string | null
}

const { courses, examCourses, selectedExam, selectedExamId, selectedCourseId, setExam, loadAll } = useCourses()
const { materials } = useMaterials()
const { navigate, workspace } = useWorkspace()
const { status } = useAccount()
const mapScope = computed(() => status.value.username || 'guest')

const source = ref<'exam' | 'course' | 'mine'>('exam')
const myMaterialId = ref('')
const viewMode = ref<MapView>(window.innerWidth < 760 ? 'tree' : 'graph')
const showFilters = ref(false)
const search = ref('')
const statusFilter = ref('all')
const materialKey = ref('')
const selectedId = ref<string | null>(null)
const activeMaterialId = ref('')
const nodes = ref<any[]>([])
const edges = ref<any[]>([])
const loading = ref(false)
const ready = ref(false)
const error = ref('')
const sourceName = ref('')
const graphRef = ref<InstanceType<typeof KnowledgeGraph> | null>(null)
const savedGraph = ref<any>(null)
let seq = 0
let initialized = false

const STATUS_GROUPS: Record<string, string[]> = {
  all: [],
  needs: ['needs_improvement', 'needs_hint', 'incorrect'],
  unverified: ['unverified'],
  untested: ['untested'],
  mastering: ['mastering'],
  proficient: ['proficient', 'mastered'],
}

async function api<T>(path: string): Promise<T> {
  const r = await apiFetch(path)
  if (!r.ok) {
    let detail = '加载失败'
    try {
      const j = await r.json()
      if (j?.detail) detail = j.detail
    } catch {
      /* ignore */
    }
    throw new Error(detail)
  }
  return r.json()
}

function courseList(): string[] {
  if (source.value === 'course' && selectedCourseId.value) return [selectedCourseId.value]
  const list = (selectedExam.value?.courses || examCourses.value || courses.value || []).map((c: any) => c.id)
  return list
}

async function load() {
  const mine = ++seq
  ready.value = false
  error.value = ''
  loading.value = true
  try {
    let nextNodes: AnyNode[] = []
    let nextEdges: any[] = []
    let name = ''
    if (source.value === 'mine') {
      if (!myMaterialId.value) {
        nodes.value = []
        edges.value = []
        sourceName.value = '尚未选择本人材料'
        return
      }
      const st = await api<any>(`/api/materials/${myMaterialId.value}/state`)
      nextNodes = st.nodes || []
      nextEdges = st.edges || []
      name = st.material?.filename || '本人材料'
    } else if (source.value === 'exam' && selectedExamId.value) {
      const data = await api<any>(`/api/exams/${selectedExamId.value}/map`)
      nextNodes = data.nodes || []
      nextEdges = data.edges || []
      name = data.exam?.name || '当前考试'
    } else {
      const ids = courseList()
      if (!ids.length) {
        nodes.value = []
        edges.value = []
        sourceName.value = '当前考试没有关联课程'
        return
      }
      const data = await Promise.all(
        ids.map((id) => api<any>(`/api/courses/${id}${selectedExamId.value ? `?exam_id=${encodeURIComponent(selectedExamId.value)}` : ''}`))
      )
      const seenNode = new Set<string>()
      const seenEdge = new Set<string>()
      const names: string[] = []
      for (const d of data) {
        if (d?.course?.name) names.push(d.course.name)
        for (const n of d.nodes || []) {
          if (seenNode.has(n.id)) continue
          seenNode.add(n.id)
          nextNodes.push({
            ...n,
            course_id: d.course?.id,
            course_name: d.course?.name,
          })
        }
        for (const e of d.edges || []) {
          if (seenEdge.has(e.id)) continue
          seenEdge.add(e.id)
          nextEdges.push(e)
        }
      }
      name = names.length > 1 ? `${names.length} 门课程` : names[0] || '当前考试'
    }
    if (mine !== seq) return
    nodes.value = nextNodes
    edges.value = nextEdges
    sourceName.value = name
    await nextTick()
    if (savedGraph.value) {
      graphRef.value?.restoreView(savedGraph.value)

    }
  } catch (e: any) {
    if (mine !== seq) return
    nodes.value = []
    edges.value = []
    error.value = e?.message || '知识地图加载失败'
  } finally {
    if (mine === seq) {
      loading.value = false
      ready.value = true
    }
  }
}

const materialOptions = computed(() => {
  const map = new Map<string, { key: string; label: string; count: number }>()
  for (const n of nodes.value) {
    const key = n.material_id || n.material_filename || '当前材料'
    const label = n.material_filename || key
    const cur = map.get(key)
    if (cur) cur.count += 1
    else map.set(key, { key, label, count: 1 })
  }
  return Array.from(map.values()).sort((a, b) => a.label.localeCompare(b.label))
})

const filtered = computed(() => {
  const q = search.value.trim().toLowerCase()
  const allowed = STATUS_GROUPS[statusFilter.value] || []
  return nodes.value.filter((n) => {
    if (q && !n.title.toLowerCase().includes(q)) return false
    if (allowed.length && !allowed.includes(n.status)) return false
    if (materialKey.value && (n.material_id || n.material_filename) !== materialKey.value) return false
    return true
  })
})

const filteredEdges = computed(() => {
  const ids = new Set(filtered.value.map((n) => n.id))
  return edges.value.filter((e) => ids.has(e.from_node_id) && ids.has(e.to_node_id))
})

const hasEdges = computed(() => filteredEdges.value.length > 0)

const treeGroups = computed(() => {
  const groups = new Map<string, { label: string; pages: Map<number, AnyNode[]> }>()
  for (const n of filtered.value) {
    const materialKey = n.material_id || n.material_filename || 'current'
    const key = [n.course_name || '', materialKey].join('::')
    if (!groups.has(key)) {
      const label = [
        n.course_name,
        `${n.material_filename || n.material_id || '当前材料'}${n.material_id ? ' · ' + String(n.material_id).slice(0, 4) : ''}`,
      ].filter(Boolean).join(' · ')
      groups.set(key, { label, pages: new Map() })
    }
    const g = groups.get(key)!
    const page = Number(n.page_no) || 0
    if (!g.pages.has(page)) g.pages.set(page, [])
    g.pages.get(page)!.push(n)
  }
  return Array.from(groups.values()).map((g) => ({
    label: g.label,
    pages: Array.from(g.pages.entries())
      .sort((a, b) => a[0] - b[0])
      .map(([page, items]) => ({ page, items: [...items].sort((a, b) => a.title.localeCompare(b.title)) })),
  }))
})

function currentSnapshot() {
  return {
    examId: selectedExamId.value || undefined,
    courseId: selectedCourseId.value || undefined,
    materialId: source.value === 'mine' ? myMaterialId.value || undefined : undefined,
    source: source.value,
    view: viewMode.value,
    search: search.value,
    status: statusFilter.value,
    materialKey: materialKey.value,
    selectedId: selectedId.value,
    graph: graphRef.value?.snapshotView(),
  }
}

function persist() {
  saveMapState(currentSnapshot(), mapScope.value)
}

function openNode(n: AnyNode, tab: 'practice' | 'source' | 'assistant') {
  selectedId.value = n.id
  activeMaterialId.value = n.material_id || ''
  savedGraph.value = graphRef.value?.snapshotView() || savedGraph.value
  persist()
  openStudy({
    examId: selectedExamId.value || undefined,
    courseId: n.course_id || selectedCourseId.value || undefined,
    materialId: n.material_id,
    nodeId: n.id,
    pageNo: n.page_no,
    tab,
    source: 'map',
  })
}

function selectNode(n: AnyNode) {
  selectedId.value = n.id
  activeMaterialId.value = n.material_id || ''
  savedGraph.value = graphRef.value?.snapshotView() || savedGraph.value
  persist()
}

function onView(state: any) {
  if (!graphRef.value) return
  persist()
  // Hash navigation is synchronous; the reactive workspace follows hashchange later.
  // A pending graph watcher must not replace the new study route during that gap.
  const hashWorkspace = window.location.hash.replace(/^#\/?/, '').split('?')[0]
  if (workspace.value !== 'map' || hashWorkspace !== 'map') return
  const snap = graphRef.value.snapshotView()
  window.history.replaceState(
    null,
    '',
    buildMapHash({
      examId: selectedExamId.value || undefined,
      courseId: selectedCourseId.value || undefined,
      materialId: source.value === 'mine' ? myMaterialId.value || undefined : undefined,
      view: viewMode.value,
      graphScale: snap?.scale,
      graphPanX: snap?.panX,
      graphPanY: snap?.panY,
    })
  )
  void state
}

function switchView(view: MapView) {
  viewMode.value = view
  persist()
  window.history.replaceState(
    null,
    '',
    buildMapHash({
      examId: selectedExamId.value || undefined,
      courseId: selectedCourseId.value || undefined,
materialId: source.value === 'mine' ? myMaterialId.value || undefined : activeMaterialId.value || undefined,
      view,
    })
  )
}

function backToCourses() {
  navigate('courses')
}

let lastScope = status.value.username || 'guest'

function onAuthChanged() {
  const nextScope = mapScope.value
  if (nextScope === lastScope) return
  lastScope = nextScope
  selectedId.value = null
  search.value = ''
  statusFilter.value = 'all'
  materialKey.value = ''
  savedGraph.value = null
  void load()
}

async function applyMapUrl() {
  const link = readPointLink()
  if (link.examId && link.examId !== selectedExamId.value) await setExam(link.examId)
  if (link.courseId) selectedCourseId.value = link.courseId
  if (link.view) viewMode.value = link.view
  const own = !!link.materialId && materials.value.some((m: any) => m.id === link.materialId)
  const origin = link.source
  if (origin === 'material' || origin === 'mine' || (!origin && own)) {
    source.value = 'mine'
    if (link.materialId) myMaterialId.value = link.materialId
  } else if (origin === 'course') {
    source.value = 'course'
  } else if (link.examId) {
    source.value = 'exam'
  } else if (link.courseId) {
    source.value = 'course'
  }
  if (link.materialId) activeMaterialId.value = link.materialId
  if (link.nodeId) selectedId.value = link.nodeId
  await load()
}

function onMapHashChange() {
  if (window.location.hash.startsWith('#/map')) void applyMapUrl()
}

onMounted(async () => {
  await loadAll()
  initialized = true
  const link = readPointLink()
  const saved = readMapState(mapScope.value)
  const conflict = saved ? (
    (link.examId && saved.examId !== link.examId) ||
    (link.courseId && saved.courseId !== link.courseId) ||
    (link.source && saved.source && link.source !== saved.source && (link.source === 'mine' || saved.source === 'mine'))
  ) : false
  if (saved && !conflict) {
    source.value = (saved.source as any) || 'exam'
    viewMode.value = saved.view || viewMode.value
    search.value = saved.search || ''
    statusFilter.value = saved.status || 'all'
    materialKey.value = saved.materialKey || ''
    selectedId.value = saved.selectedId || null
    myMaterialId.value = saved.materialId || ''
    activeMaterialId.value = saved.materialId || ''
    savedGraph.value = saved.graph || null
  } else if (saved) {
    selectedId.value = null
    search.value = ''
    statusFilter.value = 'all'
    materialKey.value = ''
    myMaterialId.value = ''
    source.value = 'exam'
    activeMaterialId.value = ''
    savedGraph.value = null
  }
  if (link.graphScale != null) {
    savedGraph.value = {
      scale: link.graphScale,
      panX: link.graphPanX ?? 12,
      panY: link.graphPanY ?? 10,
      material: '',
      inScope: false,
    }
  }
  await applyMapUrl()
  window.addEventListener('nengkao:auth-changed', onAuthChanged)
  window.addEventListener('hashchange', onMapHashChange)
})

onBeforeUnmount(() => {
  window.removeEventListener('nengkao:auth-changed', onAuthChanged)
  window.removeEventListener('hashchange', onMapHashChange)
})

watch([selectedExamId, selectedCourseId, source, myMaterialId], () => {
  if (!initialized) return
  void load()
})

watch(viewMode, () => persist())
</script>

<template>
  <div class="explorer">
    <header class="explorer-head">
      <div>
        <h1>知识地图</h1>
        <p>{{ selectedExam?.name || '全部课程' }} · {{ sourceName || '加载中' }} · {{ filtered.length }} 个知识点</p>
      </div>
      <div class="explorer-view" role="group" aria-label="地图视图">
        <button :class="{ active: viewMode === 'graph' }" @click="switchView('graph')">关系图</button>
        <button :class="{ active: viewMode === 'tree' }" @click="switchView('tree')">目录树</button>
      </div>
    </header>

    <button class="explorer-filter-toggle" :aria-expanded="showFilters" aria-controls="map-filters" @click="showFilters = !showFilters">{{ showFilters ? '收起筛选' : '筛选' }}{{ [Boolean(search), statusFilter !== 'all', Boolean(materialKey), source !== 'exam'].filter(Boolean).length ? ' · 已启用 ' + [Boolean(search), statusFilter !== 'all', Boolean(materialKey), source !== 'exam'].filter(Boolean).length + ' 项' : '' }}</button>
    <div id="map-filters" class="explorer-controls" :class="{ expanded: showFilters }">
      <label class="explorer-field">
        <span>来源</span>
        <select v-model="source">
          <option value="exam">当前考试全部课程</option>
          <option value="course">当前课程</option>
          <option value="mine">我的材料</option>
        </select>
      </label>
      <label v-if="source === 'mine'" class="explorer-field">
        <span>本人材料</span>
        <select v-model="myMaterialId">
          <option value="">选择材料</option>
          <option v-for="m in materials" :key="m.id" :value="m.id">{{ m.filename }}</option>
        </select>
      </label>
      <label class="explorer-field grow">
        <span>搜索知识点</span>
        <input v-model="search" type="search" placeholder="输入名称，例如：斜率、气孔" />
      </label>
      <label class="explorer-field">
        <span>状态</span>
        <select v-model="statusFilter">
          <option value="all">全部状态</option>
          <option value="needs">待加强</option>
          <option value="unverified">待独立验证</option>
          <option value="untested">未测</option>
          <option value="mastering">正在掌握</option>
          <option value="proficient">较熟练 / 已掌握</option>
        </select>
      </label>
      <label class="explorer-field">
        <span>材料</span>
        <select v-model="materialKey">
          <option value="">全部材料</option>
          <option v-for="m in materialOptions" :key="m.key" :value="m.key">{{ m.label }}（{{ m.count }}）</option>
        </select>
      </label>
    </div>

    <p v-if="error" role="alert" class="explorer-alert">{{ error }}</p>
    <div v-if="!loading && !nodes.length" class="explorer-empty">
      <h3>这个范围还没有知识点</h3>
      <p>先把材料纳入当前考试，或选择一门有关联资料的课程。</p>
      <button class="chip-btn" @click="backToCourses">返回课程与考试</button>
    </div>

    <template v-else>
      <div v-if="viewMode === 'graph'" class="explorer-graph">
        <p v-if="!hasEdges && filtered.length" class="explorer-note">关系尚未建立：仍可点击知识点进入学习页，关系确认后会显示已确认与 AI 建议的先修连线。</p>
        <KnowledgeGraph
          v-if="ready"
          ref="graphRef"
          :nodes="filtered"
          :edges="filteredEdges"
          :selected-id="selectedId"
          :initial-material="materialKey"
          :initial-scale="savedGraph?.scale"
          :initial-pan-x="savedGraph?.panX"
          :initial-pan-y="savedGraph?.panY"
          :initial-in-scope="savedGraph?.inScope"
          :auto-fit="savedGraph == null"
          empty-text="没有匹配的考点，请调整搜索或状态筛选。"
          @select="(n: any) => selectNode(n)"
          @practice="(n: any) => openNode(n, 'practice')"
          @show-page="(n: any) => openNode(n, 'source')"
          @assistant="(n: any) => openNode(n, 'assistant')"
          @view="onView"
        />
      </div>

      <div v-else class="explorer-tree" aria-label="知识点目录">
        <p v-if="!hasEdges && filtered.length" class="explorer-note">关系尚未建立，目录仍按材料与页码组织；进入知识点后可练习、看原文或问助手。</p>
        <section v-for="group in treeGroups" :key="group.label" class="tree-group">
          <h2>{{ group.label }}</h2>
          <div v-for="page in group.pages" :key="page.page" class="tree-page">
            <h3>第 {{ page.page }} 页</h3>
            <button
              v-for="n in page.items"
              :key="n.id"
              class="tree-node"
              :class="{ selected: selectedId === n.id }"
              @click="selectNode(n); openNode(n, 'practice')"
            >
              <span class="tree-title">{{ n.title }}</span>
              <span class="status-badge" :class="statusClass(n.status)">{{ statusLabel(n.status) }}</span>
              <span class="tree-meta">{{ n.material_filename || '当前材料' }} · 第 {{ n.page_no }} 页</span>
              <span class="tree-go">学习</span>
            </button>
          </div>
        </section>
        <div v-if="!filtered.length" class="explorer-empty">
          <h3>没有匹配的知识点</h3>
          <p>试试清空搜索或把状态改成“全部状态”。</p>
        </div>
      </div>
    </template>

    <footer class="explorer-foot">
      <span class="muted">已确认关系与 AI 建议关系会分别显示；AI 建议不会自动确认。</span>
      <button class="text-action" @click="backToCourses">返回课程与考试</button>
    </footer>
  </div>
</template>

<style scoped>
.explorer { display: flex; flex-direction: column; gap: 14px; }
.explorer-head { display: flex; justify-content: space-between; gap: 12px; align-items: flex-end; flex-wrap: wrap; }
.explorer-head h1 { margin: 0; font-size: 24px; letter-spacing: 0.02em; }
.explorer-head p { margin: 4px 0 0; color: var(--muted); font-size: 13px; }
.explorer-view { display: flex; background: #eef1f8; border-radius: 10px; padding: 3px; gap: 2px; }
.explorer-view button { border: 0; background: transparent; padding: 7px 12px; border-radius: 8px; font-size: 13px; color: #555f78; cursor: pointer; min-height: 36px; }
.explorer-view button.active { background: #fff; color: var(--brand); font-weight: 700; box-shadow: 0 2px 6px rgba(31, 41, 82, 0.08); }
.explorer-controls { display: flex; gap: 10px; align-items: flex-end; flex-wrap: wrap; padding: 10px 12px; background: #f9fbff; border: 1px solid #dbe3f6; border-radius: 12px; }
.explorer-field { display: flex; flex-direction: column; gap: 4px; font-size: 11px; color: var(--muted); min-width: 140px; }
.explorer-field.grow { flex: 1; min-width: 200px; }
.explorer-field input, .explorer-field select { border: 1px solid var(--line); border-radius: 9px; padding: 8px 10px; font-size: 13px; background: #fff; min-height: 40px; color: var(--ink); }
.explorer-alert { color: #b42318; background: #fdecee; border-radius: 9px; padding: 9px 12px; font-size: 13px; margin: 0; }
.explorer-empty { padding: 22px; text-align: center; border: 1px dashed #c9d6ff; border-radius: 12px; background: #f9fbff; }
.explorer-empty h3 { margin: 0 0 6px; }
.explorer-empty p { margin: 0 0 12px; color: var(--muted); font-size: 13px; }
.explorer-note { margin: 0 0 8px; color: #9a6200; background: #fdf1dc; border-radius: 9px; padding: 8px 12px; font-size: 12px; }
.explorer-graph { border: 1px solid var(--line); border-radius: 14px; overflow: hidden; background: #fff; }
.explorer-tree { display: flex; flex-direction: column; gap: 14px; }
.tree-group { border: 1px solid var(--line); border-radius: 12px; padding: 12px 14px; background: #fff; }
.tree-group h2 { margin: 0 0 6px; font-size: 15px; }
.tree-page h3 { margin: 12px 0 6px; font-size: 12px; color: var(--muted); font-weight: 700; }
.tree-node { display: grid; grid-template-columns: 1fr auto; grid-template-areas: 'title badge' 'meta go'; gap: 4px 10px; width: 100%; text-align: left; border: 1px solid var(--line); border-radius: 10px; padding: 10px 12px; background: #fbfcff; margin-bottom: 6px; min-height: 56px; cursor: pointer; }
.tree-node.selected { border-color: var(--brand); background: var(--brand-soft); }
.tree-title { grid-area: title; font-weight: 700; font-size: 14px; }
.tree-node .status-badge { grid-area: badge; align-self: center; }
.tree-meta { grid-area: meta; color: var(--muted); font-size: 11px; }
.tree-go { grid-area: go; color: var(--brand); font-size: 12px; font-weight: 700; align-self: end; }
.explorer-foot { display: flex; justify-content: space-between; gap: 10px; align-items: center; flex-wrap: wrap; font-size: 12px; }
@media (max-width: 720px) {
  .explorer-head h1 { font-size: 21px; }
  .explorer-controls { flex-direction: column; align-items: stretch; }
  .explorer-field { min-width: 0; }
  .explorer-view button { min-height: 44px; padding: 10px 14px; }
  .tree-node { min-height: 64px; }
}
.explorer-filter-toggle{display:none}.explorer-controls input,.explorer-controls select{min-height:44px}
@media(max-width:759px){.explorer-filter-toggle{display:block;min-height:44px;align-self:flex-start;padding:10px 16px;border-radius:9px;background:#EDF2FC;color:#365FC1;font-size:14px}.explorer-controls:not(.expanded){display:none}}
</style>