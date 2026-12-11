<script setup lang="ts">
import { computed, ref } from 'vue'

const props = defineProps<{
  materialId: string
  pageNo: number
  canReupload?: boolean
}>()
const emit = defineEmits<{ (e: 'updated'): void }>()

const open = ref(false)
const failed = ref(false)
const uploading = ref(false)
const message = ref('')
const version = ref(0)

const imageUrl = computed(
  () => `/api/materials/${props.materialId}/pages/${props.pageNo}/preview.png?v=${version.value}`
)
const sourceUrl = computed(() => `/api/materials/${props.materialId}/source#page=${props.pageNo}`)

function show() {
  open.value = true
  failed.value = false
  message.value = ''
  version.value += 1
}
function close() {
  open.value = false
}
function onImgError() {
  failed.value = true
}
async function onFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  uploading.value = true
  message.value = ''
  try {
    const fd = new FormData()
    fd.append('file', file)
    const res = await fetch(`/api/materials/${props.materialId}/source`, {
      method: 'POST',
      credentials: 'include',
      body: fd
    })
    if (!res.ok) {
      let detail = '重新上传原件失败'
      try {
        const j = await res.json()
        if (j && j.detail) detail = j.detail
      } catch {
        /* ignore */
      }
      message.value = detail
      return
    }
    failed.value = false
    version.value += 1
    emit('updated')
  } catch {
    message.value = '重新上传失败，请重试。'
  } finally {
    uploading.value = false
    input.value = ''
  }
}
</script>

<template>
  <span class="pdf-preview">
    <button class="link-btn pdf-open" @click="show">查看 PDF 第 {{ pageNo }} 页</button>
    <div v-if="open" class="pdf-mask" @click.self="close">
      <div class="pdf-modal">
        <div class="pdf-modal-head">
          <b>PDF 第 {{ pageNo }} 页</b>
          <button class="link-btn" @click="close">关闭</button>
        </div>
        <div class="pdf-modal-body">
          <img v-if="!failed" :key="version" :src="imageUrl" class="pdf-img" alt="PDF 原页预览" @error="onImgError" />
          <div v-else class="pdf-fallback">
            <div class="pdf-warn">原件不可用或无权查看。</div>
            <div v-if="canReupload" class="pdf-reupload">
              <div>可重新上传与该材料相同的原始 PDF（按文件摘要与页数核对关联，避免误绑）。</div>
              <input type="file" accept="application/pdf,.pdf" :disabled="uploading" @change="onFile" />
              <span v-if="uploading" class="muted">正在上传并核对…</span>
            </div>
            <div v-else class="muted">该材料未保存原始 PDF，或你无权访问该文件。</div>
          </div>
          <div v-if="message" class="feedback err">{{ message }}</div>
        </div>
        <div class="pdf-modal-foot">
          <a class="link-btn" :href="sourceUrl" target="_blank" rel="noopener">打开原始 PDF</a>
          <span class="muted">页码为原 PDF 物理页码，非书内印刷页码</span>
        </div>
      </div>
    </div>
  </span>
</template>

<style scoped>
.pdf-preview { display: inline; }
.pdf-mask {
  position: fixed;
  inset: 0;
  background: rgba(20, 28, 48, 0.55);
  z-index: 1000;
  display: flex;
  align-items: center;
  justify-content: center;
  padding: 12px;
}
.pdf-modal {
  width: min(920px, 96vw);
  max-height: 92vh;
  background: #fff;
  border-radius: 14px;
  display: flex;
  flex-direction: column;
  overflow: hidden;
  box-shadow: 0 20px 60px rgba(10, 20, 40, 0.35);
}
.pdf-modal-head {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  padding: 10px 14px;
  border-bottom: 1px solid var(--line);
  font-size: 13px;
}
.pdf-modal-body {
  padding: 10px;
  overflow: auto;
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-items: center;
  background: #f7f9ff;
}
.pdf-img {
  max-width: 100%;
  height: auto;
  background: #fff;
  border: 1px solid var(--line);
  border-radius: 6px;
}
.pdf-fallback {
  width: 100%;
  padding: 18px 12px;
  text-align: center;
  font-size: 13px;
  color: #48537a;
  display: flex;
  flex-direction: column;
  gap: 8px;
  align-items: center;
}
.pdf-warn { color: #9a6200; font-weight: 700; }
.pdf-reupload { display: flex; flex-direction: column; gap: 6px; align-items: center; font-size: 12px; }
.pdf-modal-foot {
  display: flex;
  justify-content: space-between;
  align-items: center;
  gap: 10px;
  flex-wrap: wrap;
  padding: 8px 14px;
  border-top: 1px solid var(--line);
  font-size: 12px;
}
@media (max-width: 720px) {
  .pdf-modal { width: 98vw; max-height: 94vh; }
  .pdf-modal-body { padding: 6px; }
}
</style>