<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { statusClass, statusLabel } from '../logic/status'
import { relationNeighborhood } from '../logic/mapRelations'

interface GraphNode {
  id: string; title: string; status: string; page_no: number; evidence_quote: string
  material_filename?: string; material_id?: string; submitter_label?: string
  legacy_point_id?: string | null; in_scope?: boolean; statusRule?: string | null
}
interface GraphEdge { id: string; from_node_id: string; to_node_id: string; confirmed?: boolean; suggested?: boolean }
interface GraphView { scale?: number; panX?: number; panY?: number; material?: string; inScope?: boolean; focusId?: string; suggestions?: boolean }
const props = withDefaults(defineProps<{
  nodes: GraphNode[]; edges: GraphEdge[]; selectedId?: string | null
  pages?: {page_no: number; text: string}[]; materialName?: string; emptyText?: string
  initialScale?: number; initialPanX?: number; initialPanY?: number; initialMaterial?: string
  initialInScope?: boolean; autoFit?: boolean
}>(), { selectedId: null, pages: () => [], materialName: '', emptyText: '暂无考点。', initialMaterial: '', initialInScope: false, autoFit: true })
const emit = defineEmits<{
  (e: 'select', node: GraphNode): void; (e: 'practice', node: GraphNode): void
  (e: 'showPage', node: GraphNode): void; (e: 'assistant', node: GraphNode): void
  (e: 'view', state: ReturnType<typeof snapshotView>): void
}>()
const selectedMaterial = ref(props.initialMaterial || '')
const focusId = ref(props.selectedId || '')
const onlyInScope = ref(Boolean(props.initialInScope))
const showSuggestions = ref(true)
const allExpanded = ref(false)
const sourceOf = (n: GraphNode) => n.material_filename || props.materialName || '当前材料'
const materialKey = (n: GraphNode) => n.material_id || sourceOf(n)
const eligible = computed(() => props.nodes.filter(n => !onlyInScope.value || n.in_scope !== false))
const groups = computed(() => {
  const map = new Map<string, {key: string; name: string; nodes: GraphNode[]}>()
  for (const n of eligible.value) {
    const key = materialKey(n)
    if (!map.has(key)) map.set(key, { key, name: sourceOf(n), nodes: [] })
    map.get(key)!.nodes.push(n)
  }
  return [...map.values()].map(g => ({...g, nodes: [...g.nodes].sort((a,b) => a.page_no-b.page_no || a.title.localeCompare(b.title) || a.id.localeCompare(b.id))}))
})
const group = computed(() => groups.value.find(g => g.key === selectedMaterial.value) || (groups.value.length === 1 ? groups.value[0] : null))
const selected = computed(() => group.value?.nodes.find(n => n.id === focusId.value) || group.value?.nodes[0] || null)
const relations = computed(() => relationNeighborhood(eligible.value, props.edges, selected.value?.id || '', showSuggestions.value))
const suggestionCount = computed(() => props.edges.filter(e => !e.confirmed && (e.from_node_id === selected.value?.id || e.to_node_id === selected.value?.id)).length)
const pageText = computed(() => props.pages.find(p => p.page_no === selected.value?.page_no)?.text || '')
function chooseMaterial(key: string) { selectedMaterial.value = key; focusId.value = ''; allExpanded.value = false }
function pick(n: {id: string}) {
  const point = eligible.value.find(p => p.id === n.id)
  if (!point) return
  selectedMaterial.value = materialKey(point); focusId.value = point.id; emit('select', point)
}
function overview() { selectedMaterial.value = ''; focusId.value = ''; allExpanded.value = false }
function snapshotView() { return { scale: 1, panX: 0, panY: 0, material: selectedMaterial.value, inScope: onlyInScope.value, focusId: selected.value?.id || '', suggestions: showSuggestions.value } }
function restoreView(state: GraphView | null) {
  if (!state) return
  if (typeof state.material === 'string') selectedMaterial.value = state.material
  if (typeof state.inScope === 'boolean') onlyInScope.value = state.inScope
  if (typeof state.focusId === 'string') focusId.value = state.focusId
  if (typeof state.suggestions === 'boolean') showSuggestions.value = state.suggestions
  // Old pixel pan/scale is intentionally ignored: this layout reflows at readable text size.
}
watch(() => props.selectedId, id => {
  const n = props.nodes.find(n => n.id === id)
  if (n) { focusId.value = n.id; selectedMaterial.value = materialKey(n) }
}, { immediate: true })
watch(() => props.initialMaterial, v => { selectedMaterial.value = v || '' })
watch(() => groups.value.map(g => g.key).join('|'), () => {
  if (selectedMaterial.value && !groups.value.some(g => g.key === selectedMaterial.value)) overview()
})
watch([selectedMaterial, focusId, onlyInScope, showSuggestions], () => emit('view', snapshotView()))
defineExpose({ snapshotView, restoreView })
</script>

<template>
  <section class="kg" aria-label="知识关系图">
    <header class="kg-head">
      <div><h2>{{ group ? '考点关系' : '按材料浏览关系' }}</h2><p>{{ group ? '先看当前考点，再沿关系探索。选中后可进入学习。' : '选择一份材料展开，避免把不同资料的关系挤在一起。' }}</p></div>
      <label v-if="nodes.some(n => n.in_scope === false)" class="kg-check"><input v-model="onlyInScope" type="checkbox" />只看考试范围</label>
    </header>
    <div v-if="!eligible.length" class="kg-empty">{{ nodes.length ? '没有匹配的考点，请调整搜索或状态筛选。' : emptyText }}</div>
    <div v-else-if="!group" class="kg-materials">
      <button v-for="g in groups" :key="g.key" class="kg-material" @click="chooseMaterial(g.key)">
        <span class="kg-document" aria-hidden="true"><svg viewBox="0 0 24 24"><path d="M6 3h8l4 4v14H6zM14 3v5h4M9 12h6M9 16h6" /></svg></span>
        <span class="kg-material-text"><b>{{ g.name }}</b><span>{{ g.nodes.length }} 个考点 · {{ [...new Set(g.nodes.map(n => n.page_no))].length }} 个已导入页</span></span>
        <span class="kg-enter">查看关系</span>
      </button>
    </div>
    <template v-else-if="selected">
      <div class="kg-context"><button v-if="groups.length > 1" class="kg-back" @click="overview">返回材料总览</button><strong>{{ group.name }}</strong><span>{{ group.nodes.length }} 个考点</span></div>
      <div class="kg-controls">
        <label class="kg-point-select"><span>当前考点</span><select :value="selected.id" @change="pick({id: ($event.target as HTMLSelectElement).value})"><option v-for="n in group.nodes" :key="n.id" :value="n.id">{{ n.title }}</option></select></label>
        <label class="kg-check"><input v-model="showSuggestions" type="checkbox" />显示 AI 建议</label>
      </div>
      <p class="kg-key"><span class="kg-line"></span>已确认<span class="kg-line suggested"></span>AI 建议（未确认）<span>箭头表示先修方向</span></p>
      <div class="kg-flow" aria-label="当前考点的直接关系">
        <section class="kg-band"><h3>先修知识 <span>{{ relations.before.length }}</span></h3>
          <div v-if="relations.before.length" class="kg-links"><button v-for="n in relations.before" :key="n.id" :data-node-id="n.id" class="kg-node" :class="{suggested: !n.confirmed}" @click="pick(n)"><span class="kg-link-kind">{{ n.confirmed ? '已确认' : 'AI 建议' }}</span><b>{{ n.title }}</b><span>{{ statusLabel(n.status) }} · 第 {{ n.page_no }} 页</span><small v-if="n.material_id !== selected.material_id">{{ n.material_filename }}</small></button></div>
          <p v-else class="kg-none">{{ !showSuggestions && suggestionCount ? '暂无已确认的先修关系，可开启 AI 建议查看。' : '当前没有可显示的先修关系。' }}</p>
        </section>
        <svg v-if="relations.before.length" class="kg-direction" viewBox="0 0 24 32" aria-hidden="true"><path d="M12 2v25M6 21l6 6 6-6" /></svg>
        <div :data-node-id="selected.id" class="kg-current kg-node selected" :class="statusClass(selected.status)"><span class="kg-current-caption">当前考点</span><h3>{{ selected.title }}</h3><p><span class="status-badge" :class="statusClass(selected.status)">{{ statusLabel(selected.status) }}</span><span>PDF 第 {{ selected.page_no }} 页</span></p><button class="kg-primary" :disabled="Boolean(selected.legacy_point_id)" @click="emit('practice', selected)">进入学习</button></div>
        <svg v-if="relations.after.length" class="kg-direction" viewBox="0 0 24 32" aria-hidden="true"><path d="M12 2v25M6 21l6 6 6-6" /></svg>
        <section class="kg-band"><h3>后续知识 <span>{{ relations.after.length }}</span></h3>
          <div v-if="relations.after.length" class="kg-links"><button v-for="n in relations.after" :key="n.id" :data-node-id="n.id" class="kg-node" :class="{suggested: !n.confirmed}" @click="pick(n)"><span class="kg-link-kind">{{ n.confirmed ? '已确认' : 'AI 建议' }}</span><b>{{ n.title }}</b><span>{{ statusLabel(n.status) }} · 第 {{ n.page_no }} 页</span><small v-if="n.material_id !== selected.material_id">{{ n.material_filename }}</small></button></div>
          <p v-else class="kg-none">{{ !showSuggestions && suggestionCount ? '暂无已确认的后续关系，可开启 AI 建议查看。' : '当前没有可显示的后续关系。' }}</p>
        </section>
      </div>
      <div class="kg-detail"><details class="kg-source-detail"><summary>原文依据</summary><p class="kg-quote">{{ selected.evidence_quote || '该考点暂无原文引文。' }}</p></details><p v-if="selected.statusRule" class="kg-rule">{{ selected.statusRule }}</p><div class="kg-actions"><button @click="emit('showPage', selected)">查看原文</button><button :disabled="Boolean(selected.legacy_point_id)" @click="emit('assistant', selected)">学习助手</button></div><details v-if="pageText"><summary>查看该页文本</summary><pre>{{ pageText }}</pre></details></div>
      <details class="kg-all" :open="allExpanded" @toggle="allExpanded = ($event.target as HTMLDetailsElement).open"><summary>本材料全部知识点（{{ group.nodes.length }}）</summary><div class="kg-all-list"><button v-for="n in group.nodes" :key="n.id" :aria-current="n.id === selected.id ? 'true' : undefined" @click="pick(n)"><b>{{ n.title }}</b><span>{{ statusLabel(n.status) }} · 第 {{ n.page_no }} 页</span></button></div></details>
    </template>
  </section>
</template>

<style scoped>
.kg{margin-top:12px;background:var(--surface,#fff);border:1px solid var(--line,#E2E6EE);border-radius:14px;color:#26344B;overflow:hidden}
.kg-head{padding:22px 24px 18px;display:flex;justify-content:space-between;gap:16px;align-items:start}.kg-head h2{font-size:18px;margin:0}.kg-head p{font-size:14px;line-height:1.6;color:#626F84;margin:6px 0 0;max-width:65ch}
.kg-materials{padding:0 24px 24px}.kg-material{display:flex;align-items:center;gap:16px;width:100%;min-height:88px;padding:16px 0;background:none;text-align:left;border-bottom:1px solid #E2E6EE;color:inherit;cursor:pointer}.kg-material:last-child{border-bottom:0}.kg-document{flex:0 0 42px;color:#365FC1}.kg-document svg{width:30px;height:36px;fill:none;stroke:currentColor;stroke-width:1.5}.kg-material-text{flex:1;min-width:0;display:grid;gap:7px}.kg-material-text b{font-size:16px;line-height:1.5;overflow-wrap:anywhere}.kg-material-text span,.kg-context span{font-size:13px;color:#626F84}.kg-enter{font-size:14px;color:#365FC1;flex-shrink:0}
.kg-context{display:flex;gap:12px;align-items:center;flex-wrap:wrap;margin:0 24px;padding:14px 0;border-top:1px solid #E2E6EE}.kg-context strong{font-size:14px;overflow-wrap:anywhere}.kg-back{color:#365FC1;background:#EDF2FC;min-height:44px;padding:8px 12px;border-radius:8px;cursor:pointer}
.kg-controls{padding:4px 24px 12px;display:flex;gap:20px;align-items:end;flex-wrap:wrap}.kg-point-select{display:grid;gap:6px;flex:1;min-width:180px;font-size:13px;color:#626F84}.kg-point-select select{min-height:46px;width:100%;background:white;border:1px solid #CBD2E0;border-radius:8px;padding:9px 12px;color:#26344B;font:inherit;font-size:15px}.kg-check{display:inline-flex;gap:8px;align-items:center;min-height:44px;cursor:pointer;font-size:14px;color:#4D5A70}.kg-check input{width:18px;height:18px;accent-color:#365FC1}
.kg-key{margin:0 24px 16px;display:flex;gap:8px;flex-wrap:wrap;align-items:center;font-size:12px;color:#626F84}.kg-key>span:last-child{margin-left:auto}.kg-line{width:20px;border-top:2px solid #8093B1}.kg-line.suggested{border-top-style:dashed;border-color:#A67A28;margin-left:10px}
.kg-flow{background:#F6F8FC;padding:24px;display:flex;flex-direction:column;align-items:center}.kg-band{width:100%}.kg-band h3{margin:0 0 12px;font-size:14px;font-weight:600;color:#4D5A70}.kg-band h3 span{font-size:12px;font-weight:400;margin-left:5px}.kg-links{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,230px),1fr));gap:12px}.kg-links .kg-node{background:#FFF;border:1px solid #A9B7CC;border-radius:10px;padding:14px 16px;text-align:left;min-height:100px;display:grid;gap:6px;color:#26344B;cursor:pointer}.kg-links .kg-node.suggested{border-style:dashed;border-color:#AD9362}.kg-link-kind{font-size:12px;color:#586882}.kg-node.suggested .kg-link-kind{color:#87621E}.kg-links b{font-size:15px;line-height:1.5;overflow-wrap:anywhere}.kg-links .kg-node>span:last-of-type,.kg-links small{font-size:12px;line-height:1.5;color:#626F84}.kg-direction{width:24px;height:32px;margin:12px 0;fill:none;stroke:#8093B1;stroke-width:1.5}.kg-current{color:#26344B;width:min(100%,520px);background:#EAF0FD;border-radius:12px;padding:20px;border:1px solid #8DA7E8}.kg-current-caption{color:#365FC1;font-size:13px;font-weight:600}.kg-current h3{color:#26344B;margin:8px 0 10px;font-size:20px;line-height:1.45;overflow-wrap:anywhere}.kg-current p{display:flex;gap:12px;align-items:center;flex-wrap:wrap;font-size:13px;color:#4D5A70}.kg-primary{background:#365FC1;color:white;min-height:46px;padding:10px 22px;border-radius:9px;font-size:15px;font-weight:600;cursor:pointer}.kg-none{color:#626F84;font-size:14px;margin:0;line-height:1.6}
.kg-detail{padding:22px 24px}.kg-detail h3{font-size:15px;margin:0 0 10px}.kg-quote{font-size:15px;line-height:1.75;margin:0;max-width:70ch;white-space:pre-wrap;overflow-wrap:anywhere}.kg-rule{font-size:13px;color:#626F84}.kg-actions{display:flex;gap:12px;flex-wrap:wrap;margin-top:16px}.kg-actions button{background:#EDF2FC;color:#365FC1;min-height:44px;padding:8px 16px;border-radius:8px;cursor:pointer}.kg-all{border-top:1px solid #E2E6EE;padding:0 24px 12px}.kg-all summary,.kg-detail summary{font-size:14px;cursor:pointer;min-height:48px;align-content:center;color:#365FC1}.kg-all-list{display:grid}.kg-all-list button{display:flex;gap:12px;align-items:center;justify-content:space-between;min-height:60px;text-align:left;background:white;border-bottom:1px solid #E2E6EE;padding:12px 0;cursor:pointer;color:#26344B}.kg-all-list b{font-size:14px;line-height:1.5}.kg-all-list span{font-size:12px;color:#626F84;flex-shrink:0}.kg-all-list [aria-current=true]{color:#365FC1}.kg-empty{padding:12px 24px 28px;color:#626F84;font-size:15px}.kg pre{white-space:pre-wrap;font:inherit;line-height:1.7;max-height:240px;overflow:auto}
.kg button:hover:not(:disabled){filter:brightness(.97)}.kg button:focus-visible,.kg select:focus-visible,.kg input:focus-visible,.kg summary:focus-visible{outline:3px solid #365FC1;outline-offset:3px}.kg button:disabled{opacity:.55;cursor:default}
@media(max-width:640px){.kg-head{padding:18px 16px 14px;flex-direction:column;gap:8px}.kg-materials{padding:0 16px 16px}.kg-material{gap:10px;align-items:start}.kg-document{flex-basis:30px}.kg-enter{align-self:center;font-size:13px}.kg-material-text b{font-size:15px}.kg-context{margin:0 16px}.kg-controls{padding:4px 16px 8px;gap:8px}.kg-point-select{flex-basis:100%}.kg-key{margin:0 16px 14px;gap:6px}.kg-key>span:last-child{flex-basis:100%;margin-left:0;margin-top:2px}.kg-flow{padding:18px 16px}.kg-links{grid-template-columns:1fr}.kg-current{padding:16px;box-sizing:border-box}.kg-current h3{font-size:19px}.kg-detail{padding:20px 16px}.kg-all{padding:0 16px 10px}.kg-all-list button{align-items:start;flex-direction:column;gap:5px}}
</style>
