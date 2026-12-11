<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import WhaleAvatar from './WhaleAvatar.vue'
import { acquireDragScrollGuard } from '../logic/dragScrollGuard'
import { useLearning } from '../composables/useLearning'
import {
  clampCompanionPoint,
  loadCompanionPosition,
  resolvePlacement,
  saveCompanionPosition,
  type CompanionPlacement
} from '../logic/companionPlacement'

const props = defineProps<{
  focused?: boolean
  edge?: 'left' | 'right'
  placement?: CompanionPlacement
  account?: string
}>()

const { companion, loadCompanion, saveCompanion, recordEvent } = useLearning()
const nickname = ref('小考')
const companionTone = ref('calm')
const motionPref = ref('standard')
const mood = ref('idle')
const open = ref(false)
const quiet = ref(false)
const hiddenPref = ref(false)
const bubble = ref('我是小考。点点我，或者带我一起学。')
const dragging = ref(false)
const released = ref(false)
const rolling = ref(false)
const position = ref<{ x: number; y: number } | null>(null)
const panelShift = ref(0)
const panelBelow = ref(false)
const actionError = ref('')
const companionReady = ref(false)
const dockEl = ref<HTMLElement>()
const panelEl = ref<HTMLElement>()

const scope = computed<CompanionPlacement>(() => props.placement || resolvePlacement(companion.value))
const visible = computed(
  () => companionReady.value && !props.focused && scope.value === 'global' && !hiddenPref.value
)
const showRestore = computed(
  () => companionReady.value && !props.focused && scope.value === 'global' && hiddenPref.value
)
const restLeft = ref(0)
let restTimer: ReturnType<typeof setInterval> | undefined
const restLabel = computed(() => `${Math.floor(restLeft.value / 60)}:${String(restLeft.value % 60).padStart(2, '0')}`)

let dragX = 0
let dragY = 0
let startX = 0
let startY = 0
let moved = false
let dragActive = false
let releaseScrollGuard: (() => void) | undefined
let feedbackTimer: ReturnType<typeof setTimeout> | undefined
let timer: ReturnType<typeof setTimeout> | undefined

const style = computed(() =>
  position.value
    ? { left: position.value.x + 'px', top: position.value.y + 'px', right: 'auto', bottom: 'auto', transform: 'none' }
    : {}
)

function releaseScroll() {
  releaseScrollGuard?.()
  releaseScrollGuard = undefined
}

function stopRest() {
  clearInterval(restTimer)
  restLeft.value = 0
  mood.value = 'idle'
  bubble.value = '休息结束啦。想继续就继续，也可以再歇一会。'
}

function speak(text: string, next = 'happy', openPanel = true) {
  if (props.focused || scope.value !== 'global') return
  bubble.value = text
  mood.value = next
  if (openPanel) {
    open.value = true
    void nextTick(clampPanel)
  }
  clearTimeout(timer)
  timer = setTimeout(() => {
    if (mood.value !== 'sleep') mood.value = 'idle'
  }, 2600)
}

function pet() {
  if (moved) {
    moved = false
    return
  }
  if (props.focused || scope.value !== 'global') return
  if (mood.value === 'sleep') {
    clearInterval(restTimer)
    restLeft.value = 0
    speak('醒啦。我们从哪里继续？')
    return
  }
  speak(['收到摸摸！这次换我陪着你。', '今天也见面了。想学就一起学，想歇就一起歇。', '我把小书带来了，随时等你。'][Math.floor(Math.random() * 3)])
}

function feed() {
  clearInterval(restTimer)
  restLeft.value = 0
  speak('咔嚓，饼干收到了！这块不用拿成绩来换。', 'fed')
}

function sleep() {
  void recordEvent('rest', 'ignored', { source: 'companion' }).catch(() => {})
  clearInterval(restTimer)
  restLeft.value = 180
  restTimer = setInterval(() => {
    restLeft.value--
    if (restLeft.value <= 0) stopRest()
  }, 1000)
  mood.value = 'sleep'
  bubble.value = '我先打个盹。你的记录还在，想继续时点我。'
  open.value = true
  void nextTick(clampPanel)
}

function dockSize() {
  const el = dockEl.value
  if (el && el.offsetWidth) return { width: el.offsetWidth, height: el.offsetHeight }
  return { width: window.innerWidth <= 760 ? 84 : 120, height: window.innerWidth <= 760 ? 76 : 110 }
}

function clampPoint(x: number, y: number) {
  const size = dockSize()
  return clampCompanionPoint(x, y, window.innerWidth, window.innerHeight, {
    width: size.width,
    height: size.height,
    top: 70,
    bottom: window.innerWidth <= 760 ? 84 : 12
  })
}

function resetPosition() {
  if (position.value) {
    const next = clampPoint(position.value.x, position.value.y)
    position.value = next
  }
  clampPanel()
}

function remember() {
  if (!position.value) return
  saveCompanionPosition(props.account || 'guest', {
    x: position.value.x / Math.max(1, window.innerWidth),
    y: position.value.y / Math.max(1, window.innerHeight)
  })
}

function restorePosition() {
  const saved = loadCompanionPosition(props.account || 'guest')
  if (!saved) {
    position.value = null
    return
  }
  position.value = {
    x: saved.x * window.innerWidth,
    y: saved.y * window.innerHeight
  }
  resetPosition()
}

function clampPanel() {
  panelShift.value = 0
  panelBelow.value = false
  void nextTick(() => {
    const panel = panelEl.value
    if (!panel) return
    const r = panel.getBoundingClientRect()
    panelShift.value =
      r.left < 12 ? 12 - r.left : r.right > window.innerWidth - 12 ? window.innerWidth - 12 - r.right : 0
    panelBelow.value = r.top < 70
  })
}

function down(e: PointerEvent) {
  if ((e.target as HTMLElement).closest('.companion-panel') || dragActive || !e.isPrimary || e.button !== 0) return
  if (props.focused || scope.value !== 'global' || hiddenPref.value) return
  releaseScroll()
  releaseScrollGuard = acquireDragScrollGuard(cancelDrag)
  ;(e.currentTarget as HTMLElement).focus({ preventScroll: true })
  const r = (dockEl.value || (e.currentTarget as HTMLElement)).getBoundingClientRect()
  if (!position.value) position.value = { x: r.left, y: r.top }
  dragActive = true
  dragging.value = true
  released.value = false
  dragX = e.clientX
  dragY = e.clientY
  moved = false
  startX = position.value.x
  startY = position.value.y
  ;(e.currentTarget as HTMLElement).setPointerCapture(e.pointerId)
}

function move(e: PointerEvent) {
  if (!dragActive) return
  const dx = e.clientX - dragX
  const dy = e.clientY - dragY
  if (Math.hypot(dx, dy) > 6) moved = true
  position.value = clampPoint(startX + dx, startY + dy)
}

function up() {
  if (!dragActive) return
  releaseScroll()
  dragActive = false
  dragging.value = false
  if (moved) {
    released.value = true
    remember()
    resetPosition()
    clearTimeout(feedbackTimer)
    feedbackTimer = setTimeout(() => (released.value = false), 1000)
  }
}

function cancelDrag() {
  releaseScroll()
  dragActive = false
  dragging.value = false
}

function keyMove(dx: number, dy: number) {
  if (props.focused || scope.value !== 'global' || hiddenPref.value) return
  if (!position.value && dockEl.value) {
    const r = dockEl.value.getBoundingClientRect()
    position.value = { x: r.left, y: r.top }
  }
  if (!position.value) return
  position.value = clampPoint(position.value.x + dx, position.value.y + dy)
  remember()
  clampPanel()
}

function roll() {
  if (props.focused || scope.value !== 'global') return
  rolling.value = true
  clearTimeout(feedbackTimer)
  feedbackTimer = setTimeout(() => (rolling.value = false), 1000)
  speak('看我翻个跟头！')
}

function openSea() {
  window.location.hash = '/companion'
  open.value = false
}

function event(e: Event) {
  if (quiet.value || mood.value === 'sleep' || props.focused || scope.value !== 'global') return
  const d = (e as CustomEvent).detail || {}
  if (d.type === 'answered' || d.type === 'hint') {
    void recordEvent('learning_event', 'ignored', { type: d.type, correct: d.correct }).catch(() => {})
  }
  if (d.type === 'generating') speak('我帮你守着这道题，准备好就一起看。', 'thinking', false)
  if (d.type === 'answered') {
    speak(
      d.correct ? '这一题结束啦！要不要回味一下刚才的方法？' : '先陪你把这一题看明白，不急着赶下一题。',
      d.correct ? 'happy' : 'idle',
      false
    )
  }
  if (d.type === 'hint') speak('递给你一盏小灯，我们从提示往下走。', 'thinking', false)
}

function onNote() {
  if (quiet.value || props.focused || scope.value !== 'global') return
  speak('这条笔记我帮你记住了。', 'happy', false)
  void recordEvent('first_note', 'first_note', { source: 'note' }).catch(() => {})
}

function openFromHome() {
  if (scope.value !== 'global' || props.focused) return
  if (hiddenPref.value) {
    void restoreCompanion()
    return
  }
  pet()
}

function toggleQuiet() {
  const next = !quiet.value
  quiet.value = next
  actionError.value = ''
  void saveCompanion({ quiet: next }).catch((e: Error) => {
    quiet.value = !next
    actionError.value = e?.message || '安静设置没有保存成功，请重试'
  })
}

function hideCompanion() {
  actionError.value = ''
  hiddenPref.value = true
  open.value = false
  void saveCompanion({ hidden: true }).catch((e: Error) => {
    hiddenPref.value = false
    actionError.value = e?.message || '暂时收起没有保存成功，请重试'
  })
}

function restoreCompanion() {
  actionError.value = ''
  hiddenPref.value = false
  void saveCompanion({ hidden: false }).catch((e: Error) => {
    hiddenPref.value = true
    actionError.value = e?.message || '唤回没有保存成功，请重试'
  })
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && open.value) open.value = false
}

function onRouteChange() {
  cancelDrag()
  open.value = false
  released.value = false
  rolling.value = false
  resetPosition()
}

function onAuthChanged() {
  cancelDrag()
  open.value = false
  released.value = false
  rolling.value = false
  position.value = null
  restLeft.value = 0
  clearInterval(restTimer)
  hiddenPref.value = false
  quiet.value = false
  nickname.value = '小考'
  bubble.value = '我是小考。点点我，或者带我一起学。'
  restorePosition()
}

function syncCompanion(p: typeof companion.value) {
  companionReady.value = true
  if (!p) {
    nickname.value = '小考'
    quiet.value = false
    hiddenPref.value = false
    companionTone.value = 'calm'
    motionPref.value = 'standard'
    return
  }
  nickname.value = p.nickname || '小考'
  quiet.value = !!p.quiet
  hiddenPref.value = !!p.hidden
  companionTone.value = p.appearance?.tone || 'calm'
  motionPref.value = p.prefs?.motion || 'standard'
}

watch(companion, syncCompanion, { immediate: true })
watch(
  () => props.focused,
  (focused) => {
    if (focused) {
      cancelDrag()
      open.value = false
    }
  }
)
watch(
  () => props.account,
  () => {
    cancelDrag()
    open.value = false
    bubble.value = '我是小考。点点我，或者带我一起学。'
    restorePosition()
  }
)
watch(scope, (value) => {
  if (value !== 'global') {
    cancelDrag()
    open.value = false
  }
})
watch(visible, (value) => {
  if (value) void nextTick(resetPosition)
})

onMounted(async () => {
  restorePosition()
  window.addEventListener('resize', resetPosition)
  window.addEventListener('hashchange', onRouteChange)
  window.addEventListener('nengkao:auth-changed', onAuthChanged)
  window.addEventListener('nengkao:companion-open', openFromHome)
  window.addEventListener('nengkao:learning-event', event)
  window.addEventListener('nengkao:note-created', onNote)
  window.addEventListener('keydown', onKeydown)
  if (!companion.value) await loadCompanion()
  companionReady.value = true
})

onBeforeUnmount(() => {
  cancelDrag()
  clearInterval(restTimer)
  clearTimeout(feedbackTimer)
  clearTimeout(timer)
  window.removeEventListener('resize', resetPosition)
  window.removeEventListener('hashchange', onRouteChange)
  window.removeEventListener('nengkao:auth-changed', onAuthChanged)
  window.removeEventListener('nengkao:companion-open', openFromHome)
  window.removeEventListener('nengkao:learning-event', event)
  window.removeEventListener('nengkao:note-created', onNote)
  window.removeEventListener('keydown', onKeydown)
})
</script>

<template>
  <button
    v-if="showRestore"
    class="companion-restore placement-global"
    data-testid="companion-restore"
    @click="restoreCompanion"
  >
    唤回小考
  </button>
  <div
    v-else-if="visible"
    ref="dockEl"
    class="companion-dock placement-global"
    :class="[
      { 'is-open': open, 'is-dragging': dragging, 'just-released': released, 'is-rolling': rolling, 'panel-below': panelBelow },
      `tone-${companionTone}`,
      `edge-${edge || 'right'}`,
      motionPref === 'reduce' ? 'reduce-motion' : motionPref === 'off' ? 'no-motion' : ''
    ]"
    :style="style"
    data-testid="companion-dock"
  >
    <div
      v-if="open"
      ref="panelEl"
      class="companion-panel"
      data-testid="companion-panel"
      role="dialog"
      :aria-label="`${nickname}的陪伴面板`"
      :style="{ transform: `translateX(${panelShift}px)`, top: panelBelow ? '100%' : undefined, bottom: panelBelow ? 'auto' : undefined }"
    >
      <header>
        <b>{{ nickname }}</b>
        <span>各页面陪伴</span>
        <button aria-label="收起伙伴面板" @click="open = false">×</button>
      </header>
      <p aria-live="polite">{{ bubble }}</p>
      <p v-if="actionError" class="panel-error" role="alert">{{ actionError }}</p>
      <div v-if="restLeft" class="rest-clock">
        <span>一起休息 {{ restLabel }}</span>
        <button @click="stopRest">结束休息</button>
      </div>
      <div class="companion-actions">
        <button @click="pet">摸摸</button>
        <button @click="feed">喂块饼干</button>
        <button @click="sleep">一起歇会</button>
      </div>
      <button class="sea-entry" @click="openSea">去小考的海 · 知识投喂与泡泡</button>
      <footer>
        <button :aria-pressed="quiet" @click="toggleQuiet">{{ quiet ? '恢复回应' : '安静陪伴' }}</button>
        <button @click="hideCompanion">暂时收起</button>
      </footer>
    </div>
    <button
      class="companion-character"
      data-testid="companion-character"
      :aria-label="`${nickname}，学习伙伴；可拖动、点击摸摸、双击翻身，方向键移动`"
      :aria-expanded="open"
      @pointerdown.prevent="down"
      @pointermove="move"
      @pointerup="up"
      @pointercancel="cancelDrag"
      @lostpointercapture="cancelDrag"
      @dblclick.stop="roll"
      @click="pet"
      @keydown.left.prevent="keyMove(-14, 0)"
      @keydown.right.prevent="keyMove(14, 0)"
      @keydown.up.prevent="keyMove(0, -14)"
      @keydown.down.prevent="keyMove(0, 14)"
    >
      <WhaleAvatar :mood="mood" />
    </button>
  </div>
</template>

<style scoped>
.companion-dock {
  position: fixed;
  bottom: 24px;
  right: 24px;
  z-index: 75;
  width: 120px;
  touch-action: none;
}
.companion-dock.edge-left {
  left: 24px;
  right: auto;
}
.companion-dock.edge-left .companion-panel {
  left: 0;
  right: auto;
}
.companion-character {
  width: 120px;
  height: 110px;
  background: none;
  border: 0;
  padding: 0;
  touch-action: none;
  cursor: grab;
  display: block;
  filter: drop-shadow(0 10px 14px rgba(6, 45, 63, 0.22));
}
.companion-character:active {
  cursor: grabbing;
}
.companion-character:focus-visible {
  outline: 3px solid #365fc1;
  outline-offset: 3px;
  border-radius: 46%;
}
.companion-dock.tone-lively .companion-panel {
  border-color: #e5d3a8;
}
.companion-dock.tone-lively .companion-panel header b {
  color: #8f5418;
}
.companion-dock.tone-standard .companion-panel {
  border-color: #c9d7e7;
}
.companion-dock.reduce-motion *,
.companion-dock.no-motion * {
  transition: none !important;
  animation: none !important;
}
.companion-panel {
  max-height: calc(100dvh - 175px);
  overflow: auto;
  position: absolute;
  bottom: 112px;
  right: 0;
  width: 288px;
  max-width: calc(100vw - 32px);
  background: #fff;
  border: 1px solid #cfe0e4;
  border-radius: 18px;
  padding: 16px;
  box-shadow: 0 18px 42px rgba(12, 48, 64, 0.2);
}
.companion-dock.panel-below .companion-panel {
  max-height: calc(100dvh - 260px);
}
.companion-panel header {
  display: flex;
  gap: 8px;
  align-items: center;
}
.companion-panel header b {
  color: #1f5d6d;
  font-size: 15px;
}
.companion-panel header span {
  font-size: 12px;
  color: #6b7f86;
}
.companion-panel header button {
  margin-left: auto;
  background: none;
  border: 0;
  color: #566a72;
  font-size: 22px;
  line-height: 1;
  min-width: 44px;
  min-height: 44px;
  cursor: pointer;
}
.companion-panel p {
  font-size: 14px;
  line-height: 1.7;
  color: #294a52;
  margin: 6px 0 12px;
}
.companion-panel .panel-error {
  background: #fff1ea;
  color: #8a3d22;
  border-radius: 8px;
  padding: 9px 10px;
  font-size: 12px;
}
.companion-actions {
  display: flex;
  gap: 6px;
  flex-wrap: wrap;
}
.companion-actions button {
  flex: 1;
  min-height: 44px;
  padding: 7px 8px;
  border: 1px solid #d3e3e7;
  border-radius: 9px;
  background: #eff6f7;
  color: #215f6c;
  cursor: pointer;
  font: inherit;
  font-size: 13px;
}
.companion-actions button:hover {
  background: #e2f0f2;
}
.rest-clock {
  display: flex;
  align-items: center;
  justify-content: space-between;
  background: #edf6f5;
  padding: 9px;
  border-radius: 8px;
  font-size: 12px;
  margin-bottom: 10px;
  color: #2a6e62;
}
.rest-clock button {
  border: 0;
  background: transparent;
  color: #2a6e62;
  font-size: 12px;
  min-height: 44px;
  cursor: pointer;
}
.companion-panel footer {
  display: flex;
  justify-content: space-between;
  margin-top: 12px;
  border-top: 1px solid #e8eef1;
  padding-top: 6px;
}
.companion-panel footer button {
  background: none;
  border: 0;
  color: #5f727a;
  font-size: 12px;
  min-height: 44px;
  cursor: pointer;
}
.companion-panel :focus-visible,
.companion-restore:focus-visible {
  outline: 3px solid #365fc1;
  outline-offset: 2px;
}
.sea-entry {
  margin-top: 12px;
  width: 100%;
  min-height: 44px;
  border: 0;
  border-radius: 9px;
  background: #dcefee;
  color: #1f5b6a;
  font-size: 13px;
  cursor: pointer;
}
.sea-entry:hover {
  background: #cfe8e7;
}
.companion-restore {
  position: fixed;
  right: 20px;
  bottom: 28px;
  border: 1px solid #bfd8dc;
  background: #f1f8f8;
  color: #205c67;
  padding: 9px 14px;
  border-radius: 24px;
  z-index: 75;
  min-height: 44px;
  cursor: pointer;
}
.is-dragging .companion-character :deep(.whale-body) {
  animation: none;
  transform: rotate(-8deg);
}
.just-released .companion-character :deep(.whale-body) {
  animation: release-wobble 1s ease-out;
}
.is-rolling .companion-character :deep(.whale-body) {
  animation: pet-roll 1s ease-in-out;
}
@keyframes release-wobble {
  20% {
    transform: rotate(14deg);
  }
  45% {
    transform: rotate(-10deg);
  }
  70% {
    transform: rotate(6deg);
  }
}
@keyframes pet-roll {
  to {
    transform: rotate(360deg);
  }
}

@media (max-width: 760px) {
  .product-shell .companion-dock.placement-global {
    display: block;
    width: 84px;
    bottom: 84px;
    right: 12px;
  }
  .product-shell .companion-dock.placement-global:not(.is-open) {
    display: block;
  }
  .companion-dock.placement-global .companion-character {
    width: 84px;
    height: 76px;
  }
  .companion-dock.placement-global .companion-panel {
    bottom: 88px;
    right: 0;
  }
  .product-shell .companion-restore.placement-global {
    display: block;
    bottom: 92px;
    right: 12px;
  }
}

@media (max-width: 360px) {
  .companion-dock.placement-global {
    width: 76px;
  }
  .companion-dock.placement-global .companion-character {
    width: 76px;
    height: 68px;
  }
  .companion-panel {
    width: calc(100vw - 32px);
  }
}

@media (prefers-reduced-motion: reduce) {
  .companion-dock *,
  .companion-restore {
    animation: none !important;
    transition: none !important;
  }
}
</style>
