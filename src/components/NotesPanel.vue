<script setup lang="ts">
import { onMounted, ref } from 'vue'
import { useLearning, type NoteVM } from '../composables/useLearning'

const props = defineProps<{
  materialId: string
  nodeId: string
  pageNo: number
  nodeTitle: string
  quote?: string
  evidenceQuote?: string
}>()
const { contextNotes, createNote, updateNote, deleteNote } = useLearning()
const list = ref<NoteVM[]>([])
const body = ref('')
const editingId = ref('')
const error = ref('')
const busy = ref(false)
const savedTip = ref('')
const loadError = ref('')

async function reload() {
  loadError.value = ''
  try {
    list.value = await contextNotes(props.materialId, props.nodeId)
  } catch (e: any) {
    loadError.value = e?.message || '读取笔记失败，请重试'
  }
}
onMounted(() => { void reload() })

async function save() {
  if (!body.value.trim()) {
    error.value = '先写一点内容再保存'
    return
  }
  busy.value = true
  error.value = ''
  savedTip.value = ''
  try {
    if (editingId.value) {
      await updateNote(editingId.value, { body: body.value })
      savedTip.value = '笔记已更新'
    } else {
      await createNote({
        materialId: props.materialId,
        nodeId: props.nodeId,
        pageNo: props.pageNo,
        quote: props.evidenceQuote || props.quote || '',
        body: body.value,
        kind: 'note',
        refType: 'node'
      })
      savedTip.value = '已保存到我的笔记'
    }
    body.value = ''
    editingId.value = ''
    await reload()
  } catch (e: any) {
    error.value = e?.message || '保存失败'
  } finally {
    busy.value = false
  }
}

async function favorite() {
  busy.value = true
  error.value = ''
  try {
    await createNote({
      materialId: props.materialId,
      nodeId: props.nodeId,
      pageNo: props.pageNo,
      quote: props.evidenceQuote || props.quote || '',
      body: '',
      kind: 'favorite',
      refType: props.evidenceQuote ? 'quote' : 'node'
    })
    savedTip.value = '已收藏这个知识点'
    await reload()
  } catch (e: any) {
    error.value = e?.message || '收藏失败'
  } finally {
    busy.value = false
  }
}

function edit(n: NoteVM) {
  editingId.value = n.id
  body.value = n.body
}
async function remove(n: NoteVM) {
  error.value = ''
  try {
    await deleteNote(n.id)
    await reload()
  } catch (e: any) {
    error.value = e?.message || '删除笔记失败'
  }
}
</script>

<template>
  <div class="notes-panel">
    <div class="notes-head">
      <div>
        <h2>我的笔记与收藏</h2>
        <p class="muted">仅自己可见，默认不进入公共课程；保留本知识点的材料、页码与出处。</p>
      </div>
      <button class="chip-btn" :disabled="busy" @click="favorite">收藏本知识点</button>
    </div>
    <p v-if="loadError" class="notes-error" role="alert">
      {{ loadError }}
      <button class="text-action" @click="reload">重试</button>
    </p>
    <p v-if="error" class="notes-error" role="alert">{{ error }}</p>
    <p v-if="savedTip" class="notes-ok">{{ savedTip }}</p>
    <div class="notes-form">
      <div class="notes-context muted">
        {{ nodeTitle }} · 第 {{ pageNo }} 页
        <span v-if="quote"> · 出处：“{{ quote.slice(0, 40) }}{{ quote.length > 40 ? '…' : '' }}”</span>
      </div>
      <textarea v-model="body" rows="3" placeholder="写下你的理解、易错点或想记住的一句话"></textarea>
      <div class="notes-actions">
        <button class="primary-btn" :disabled="busy" @click="save">{{ editingId ? '保存修改' : '保存笔记' }}</button>
        <button v-if="editingId" class="chip-btn ghost" @click="editingId='';body=''">取消编辑</button>
      </div>
    </div>
    <div v-if="list.length" class="notes-list">
      <article v-for="n in list" :key="n.id" class="note-row">
        <div class="note-meta">
          <span class="note-kind" :class="n.kind">{{ n.kind === 'favorite' ? '收藏' : '笔记' }}</span>
          <span class="muted">第 {{ n.page_no }} 页 · {{ n.updated_at?.slice(0, 16).replace('T', ' ') || '' }}</span>
        </div>
        <p v-if="n.source_available === false" class="note-source-warn">{{ n.source_warning }}</p>
        <p v-if="n.body" class="note-body">{{ n.body }}</p>
        <p v-if="n.quote && n.source_available !== false" class="note-quote">“{{ n.quote }}”</p>
        <div class="note-actions">
          <button v-if="n.kind === 'note' && n.source_available !== false" class="text-action" @click="edit(n)">编辑</button>
          <button class="text-action danger" @click="remove(n)">删除</button>
        </div>
      </article>
    </div>
    <p v-else class="muted">还没有针对这个知识点的笔记或收藏。</p>
  </div>
</template>

<style scoped>
.notes-panel { display: flex; flex-direction: column; gap: 12px; }
.notes-head { display: flex; justify-content: space-between; gap: 10px; flex-wrap: wrap; align-items: flex-start; }
.notes-head h2 { margin: 0 0 4px; font-size: 18px; }
.notes-head p { margin: 0; font-size: 12px; }
.notes-form { border: 1px solid var(--line); border-radius: 12px; padding: 12px; background: #fff; display: flex; flex-direction: column; gap: 8px; }
.notes-context { font-size: 12px; }
.notes-form textarea { width: 100%; border: 1px solid var(--line); border-radius: 9px; padding: 10px; font: inherit; font-size: 13px; resize: vertical; }
.notes-actions { display: flex; gap: 8px; }
.notes-error { color: #b42318; background: #fdecee; border-radius: 8px; padding: 8px 10px; font-size: 12px; margin: 0; }
.notes-ok { color: #1f7a4d; background: #eaf7ef; border-radius: 8px; padding: 8px 10px; font-size: 12px; margin: 0; }
.notes-list { display: flex; flex-direction: column; gap: 8px; }
.note-row { border: 1px solid var(--line); border-radius: 10px; padding: 10px 12px; background: #fbfcff; }
.note-meta { display: flex; gap: 8px; align-items: center; font-size: 11px; }
.note-kind { border-radius: 999px; padding: 1px 8px; background: var(--brand-soft); color: var(--brand); font-weight: 700; }
.note-kind.favorite { background: #fdf1dc; color: #9a6200; }
.note-body { margin: 6px 0 4px; font-size: 13px; line-height: 1.7; white-space: pre-wrap; }
.note-source-warn { color: #9a6200; background: #fdf1dc; border-radius: 6px; padding: 5px 8px; font-size: 12px; margin: 4px 0; }
.note-quote { margin: 0; color: #48537a; font-size: 12px; border-left: 3px solid #dbe3f6; padding-left: 8px; }
.note-actions { display: flex; gap: 10px; margin-top: 6px; }
.text-action.danger { color: #b42318; }
@media (max-width: 720px) { .notes-form textarea { min-height: 88px; } }
</style>