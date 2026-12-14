<script setup lang="ts">
import { computed, nextTick, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import WhaleAvatar from './WhaleAvatar.vue'
import OceanWaves from './OceanWaves.vue'
import { acquireDragScrollGuard } from '../logic/dragScrollGuard'
import AppIcon from './AppIcon.vue'
import { useLearning, type CompanionKnowledgeItem, type CompanionVM } from '../composables/useLearning'
import { useWorkspace } from '../composables/useWorkspace'
import { useCourses } from '../composables/useCourses'
import { openStudy, type StudyTab } from '../logic/pointRoute'
import { companionIsHidden, resolvePlacement, type CompanionPlacement } from '../logic/companionPlacement'

const props = defineProps<{ focused?: boolean }>()
const { companion, loadCompanion, saveCompanion, recordEvent, error, loadCompanionKnowledge, feedCompanionKnowledge } = useLearning()
const { navigate } = useWorkspace()
const { selectedExam, selectedExamId } = useCourses()

const sea = ref<HTMLElement>()
const fish = ref<HTMLButtonElement>()
const knowledgeDeck = ref<HTMLElement>()
const companionReady = ref(false)
const pageHidden = ref(false)
const x = ref(0.48)
const y = ref(0.48)
const facing = ref(1)
const mood = ref('idle')
const reaction = ref('')
const dragging = ref(false)
const night = ref(false)
const swimming = ref(true)
const mode = ref<'free' | 'food' | 'bubbles' | 'knowledge'>('free')
const message = ref('我把小书放下啦。拖着我，一起去海里转转。')
const food = ref<{ x: number; y: number } | null>(null)
const pops = ref(0)
const touches = ref(0)
const snacks = ref(0)
const bubbles = ref<{ id: number; x: number; y: number }[]>([])
const restUntil = ref(0)
const now = ref(Date.now())
const busy = ref(false)
const failure = ref('')
const log = ref<string[]>(['来到小考的海'])
const reducedSystem = ref(false)
const knowledgeDeckOpen = ref(false)
const knowledgeLoading = ref(false)
const knowledgeError = ref('')
const knowledge = ref<{ exam_id: string; items: CompanionKnowledgeItem[]; fed_today_count: number; note: string } | null>(null)
const fedTodayCount = ref(0)
const selectedKnowledge = ref<CompanionKnowledgeItem | null>(null)
const knowledgeBubble = ref<{ item: CompanionKnowledgeItem; x: number; y: number } | null>(null)
const feedState = ref<'idle' | 'chasing' | 'posting' | 'done' | 'error'>('idle')
const feedCreated = ref<boolean | null>(null)
const feedResult = ref<CompanionKnowledgeItem | null>(null)
const feedNote = ref('')
const feedError = ref('')
const feedBusy = ref(false)
let knowledgeRequest = 0
let feedGeneration = 0
const query = ref('')
const revealed = ref('')
const matches = computed(() => {
  const key = query.value.trim().toLowerCase()
  return sortedKnowledge.value.filter(item =>
    [item.title, item.material_filename, item.evidence_quote].join(' ').toLowerCase().includes(key))
})
function resetDeck() {
  ++feedGeneration
  ++knowledgeRequest
  query.value = revealed.value = ''
  knowledge.value = null
  knowledgeLoading.value = feedBusy.value = false
  knowledgeError.value = ''
  fedTodayCount.value = 0
}

const name = computed(() => companion.value?.nickname || '小考')
const placement = computed<CompanionPlacement>(() => resolvePlacement(companion.value))
const hiddenEffective = computed(() => companionIsHidden(companion.value, placement.value))
const motion = computed(() => companion.value?.prefs?.motion || 'standard')
const noAuto = computed(() => motion.value === 'off' || motion.value === 'reduce' || reducedSystem.value)
const restLeft = computed(() => Math.max(0, Math.ceil((restUntil.value - now.value) / 1000)))
const clock = computed(() => `${Math.floor(restLeft.value / 60)}:${String(restLeft.value % 60).padStart(2, '0')}`)
const breath = computed(() => (Math.floor((now.value - (restUntil.value - 180000)) / 1000) % 10 < 4 ? '慢慢吸气' : '轻轻呼气'))
const knowledgeItems = computed(() => knowledge.value?.items || [])
const sortedKnowledge = computed(() => [...knowledgeItems.value].sort((a, b) => Number(a.fed_today) - Number(b.fed_today)))
const feedItem = computed(() => feedResult.value || selectedKnowledge.value)
const examName = computed(() => selectedExam.value?.name || '当前考试')
const knowledgeEmptyNote = computed(() => knowledge.value?.note || '当前考试还没有带已验证原文依据的考点。')

let tx = 0.65
let ty = 0.4
let last = 0
let nextTurn = 0
let raf = 0
let clockTimer: ReturnType<typeof setInterval> | undefined
let pressX = 0
let pressY = 0
let originX = 0
let originY = 0
const pointer = ref(-1)
let moved = false
let clickTimer: ReturnType<typeof setTimeout> | undefined
let reactionTimer: ReturnType<typeof setTimeout> | undefined
let mq: MediaQueryList | undefined
let releaseScrollGuard: (() => void) | undefined

function releaseScroll() {
  releaseScrollGuard?.()
  releaseScrollGuard = undefined
}
function note(text: string) {
  log.value = [text, ...log.value].slice(0, 4)
}
function say(text: string) {
  if (!companion.value?.quiet) message.value = text
}
function react(kind: string) {
  reaction.value = ''
  requestAnimationFrame(() => (reaction.value = kind))
  clearTimeout(reactionTimer)
  reactionTimer = setTimeout(() => {
    reaction.value = ''
    mood.value = restUntil.value ? 'sleep' : 'idle'
  }, 1300)
}
function limit(px: number, py: number) {
  const r = sea.value?.getBoundingClientRect()
  const f = fish.value?.getBoundingClientRect()
  const hx = r && f ? f.width / r.width / 2 + 0.02 : 0.2
  const hy = r && f ? f.height / r.height / 2 + 0.02 : 0.2
  return { x: Math.max(hx, Math.min(1 - hx, px)), y: Math.max(hy, Math.min(1 - hy, py)) }
}
function destination(px: number, py: number) {
  const p = limit(px, py)
  tx = p.x
  ty = p.y
  if (noAuto.value) {
    x.value = tx
    y.value = ty
    eat()
  }
}
function eat() {
  if (food.value) {
    food.value = null
    snacks.value++
    mood.value = 'fed'
    react('happy')
    say('咔嚓！在海里追到的饼干，也特别香。')
    note('小考追到了饼干')
  }
}

function shortTitle(title: string) {
  const clean = (title || '').trim()
  return clean.length > 11 ? clean.slice(0, 11) + '…' : clean || '知识点'
}

function frame(t: number) {
  const dt = Math.min(0.05, (t - last) / 1000 || 0)
  last = t
  if (!document.hidden && companionReady.value && !hiddenEffective.value && !props.focused && !dragging.value && !restUntil.value && !noAuto.value) {
    const r = sea.value?.getBoundingClientRect()
    if (r) {
      if (knowledgeBubble.value) {
        const dx = (knowledgeBubble.value.x - x.value) * r.width
        const dy = (knowledgeBubble.value.y - y.value) * r.height
        const d = Math.hypot(dx, dy)
        if (d > 8) {
          const step = Math.min(d, 175 * dt)
          if (Math.abs(dx) > 2) facing.value = dx > 0 ? -1 : 1
          x.value += (dx / d) * step / r.width
          y.value += (dy / d) * step / r.height
        } else {
          void finishKnowledge()
        }
      } else if (food.value) {
        const dx = (food.value.x - x.value) * r.width
        const dy = (food.value.y - y.value) * r.height
        const d = Math.hypot(dx, dy)
        if (d > 2) {
          const step = Math.min(d, 145 * dt)
          if (Math.abs(dx) > 2) facing.value = dx > 0 ? -1 : 1
          x.value += (dx / d) * step / r.width
          y.value += (dy / d) * step / r.height
        } else {
          eat()
        }
      } else if (swimming.value) {
        const dx = (tx - x.value) * r.width
        const dy = (ty - y.value) * r.height
        const d = Math.hypot(dx, dy)
        if (d > 2) {
          const step = Math.min(d, 42 * dt)
          if (Math.abs(dx) > 2) facing.value = dx > 0 ? -1 : 1
          x.value += (dx / d) * step / r.width
          y.value += (dy / d) * step / r.height
        } else if (t > nextTurn) {
          const p = limit(0.2 + Math.random() * 0.6, 0.26 + Math.random() * 0.43)
          tx = p.x
          ty = p.y
          nextTurn = t + 5000
        }
      }
    }
  }
  raf = requestAnimationFrame(frame)
}

function down(e: PointerEvent) {
  if (hiddenEffective.value || props.focused || dragging.value || !e.isPrimary || e.button !== 0) return
  releaseScroll()
  releaseScrollGuard = acquireDragScrollGuard(cancel)
  fish.value?.focus({ preventScroll: true })
  pointer.value = e.pointerId
  dragging.value = true
  moved = false
  pressX = e.clientX
  pressY = e.clientY
  originX = x.value
  originY = y.value
  fish.value?.setPointerCapture(e.pointerId)
}
function move(e: PointerEvent) {
  if (!dragging.value || pointer.value !== e.pointerId) return
  const r = sea.value!.getBoundingClientRect()
  const dx = e.clientX - pressX
  const dy = e.clientY - pressY
  if (Math.hypot(dx, dy) > 6) moved = true
  const p = limit(originX + dx / r.width, originY + dy / r.height)
  x.value = p.x
  y.value = p.y
  if (Math.abs(dx) > 4) facing.value = dx > 0 ? -1 : 1
}
function up(e: PointerEvent) {
  if (!dragging.value || pointer.value !== e.pointerId) return
  releaseScroll()
  dragging.value = false
  fish.value?.releasePointerCapture(e.pointerId)
  tx = x.value
  ty = y.value
  nextTurn = performance.now() + 4000
  if (moved) {
    react('wobble')
    say('嘿，兜了一小圈！再让我自己游一会。')
    note('带着小考游了一圈')
  } else {
    clearTimeout(clickTimer)
    clickTimer = setTimeout(pet, 210)
  }
}
function cancel() {
  releaseScroll()
  dragging.value = false
  tx = x.value
  ty = y.value
}
function keyMove(dx: number, dy: number) {
  if (hiddenEffective.value || props.focused) return
  const p = limit(x.value + dx, y.value + dy)
  x.value = p.x
  y.value = p.y
  tx = p.x
  ty = p.y
  nextTurn = performance.now() + 4000
  if (dx) facing.value = dx > 0 ? -1 : 1
}
function resize() {
  const p = limit(x.value, y.value)
  x.value = p.x
  y.value = p.y
  const target = limit(tx, ty)
  tx = target.x
  ty = target.y
}
function pet() {
  if (hiddenEffective.value || props.focused) return
  touches.value++
  mood.value = 'happy'
  react('happy')
  say(['摸摸收到了，我也碰一下你的手。', '你一来，这片海就热闹了。', '今天不赶路，我陪着你。'][touches.value % 3])
  note('摸了摸小考')
}
function flip() {
  clearTimeout(clickTimer)
  if (restUntil.value || hiddenEffective.value || props.focused) return
  mood.value = 'happy'
  react('roll')
  say('看我翻个跟头！')
  note('小考翻了个跟头')
}
function choose(next: 'free' | 'food' | 'bubbles' | 'knowledge') {
  if (feedBusy.value) return
  if (restUntil.value) endRest()
  if (next !== 'knowledge') {
    knowledgeDeckOpen.value = false
    if (feedState.value === 'chasing') {
      knowledgeBubble.value = null
      feedState.value = 'idle'
    }
  }
  mode.value = next
  bubbles.value = []
  food.value = null
  if (next === 'food') say('点一下海水，把饼干放在那里。我来追！')
  if (next === 'bubbles') {
    bubbles.value = Array.from({ length: 5 }, (_, i) => ({ id: i, x: 0.12 + i * 0.18, y: 0.32 + (i % 2) * 0.28 }))
    say('点点泡泡，听海里安静下来。')
  }
  if (next === 'free') say('你可以拖动我，点点我，也可以双击让我翻个身。')
}
function water(e: MouseEvent) {
  if (hiddenEffective.value || props.focused) return
  if ((e.target as HTMLElement).closest('button')) return
  if (mode.value === 'knowledge') return
  const r = sea.value!.getBoundingClientRect()
  if (mode.value === 'food') {
    const p = limit((e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height)
    food.value = p
    destination(p.x, p.y)
  } else if (mode.value === 'free') {
    destination((e.clientX - r.left) / r.width, (e.clientY - r.top) / r.height)
  }
}
function feedHere() {
  if (hiddenEffective.value || props.focused || feedBusy.value) return
  choose('food')
  const p = limit(x.value > 0.55 ? x.value - 0.25 : x.value + 0.25, y.value > 0.5 ? y.value - 0.15 : y.value + 0.15)
  food.value = p
  destination(p.x, p.y)
}
function pop(id: number) {
  bubbles.value = bubbles.value.filter((b) => b.id !== id)
  pops.value++
  if (!bubbles.value.length) {
    mood.value = 'happy'
    react('happy')
    say('五个泡泡都散开啦。想玩就再来一轮。')
    note('完成了一轮泡泡游戏')
  }
}
async function rest() {
  if (hiddenEffective.value || props.focused) return
  choose('free')
  restUntil.value = Date.now() + 180000
  try {
    sessionStorage.setItem('nengkao:ocean-rest', String(restUntil.value))
  } catch {
    /* ignore */
  }
  now.value = Date.now()
  mood.value = 'sleep'
  say('一起慢慢呼吸，不用急着完成什么。')
  note('开始三分钟呼吸休息')
  try {
    await recordEvent('rest', 'ignored', { source: 'ocean' })
  } catch {
    failure.value = '休息仍可继续，联网后可重新记录。'
  }
}
function endRest() {
  try {
    sessionStorage.removeItem('nengkao:ocean-rest')
  } catch {
    /* ignore */
  }
  restUntil.value = 0
  mood.value = 'idle'
  say('准备好了就继续，也可以再待一会。')
  note('结束呼吸休息')
}
async function pref(value: Partial<CompanionVM>) {
  busy.value = true
  failure.value = ''
  try {
    await saveCompanion(value)
  } catch (e) {
    failure.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
async function restoreEverywhere() {
  busy.value = true
  failure.value = ''
  try {
    await saveCompanion({
      hidden: false,
      prefs: { ...(companion.value?.prefs || {}), placement: 'global' }
    })
    note('把小考恢复到各页面陪伴')
  } catch (e) {
    failure.value = (e as Error).message
  } finally {
    busy.value = false
  }
}
function settings() {
  sessionStorage.setItem('nengkao_records_tab', 'companion')
  navigate('records')
}

async function loadKnowledge() {
  const examId = selectedExamId.value
  const req = ++knowledgeRequest
  knowledgeError.value = ''
  if (!examId) {
    knowledge.value = null
    knowledgeLoading.value = false
    return
  }
  knowledgeLoading.value = true
  try {
    const data = await loadCompanionKnowledge(examId)
    if (req !== knowledgeRequest || examId !== selectedExamId.value) return
    knowledge.value = data
    fedTodayCount.value = Number(data.fed_today_count) || 0
  } catch (e) {
    if (req === knowledgeRequest) {
      knowledge.value = null
      knowledgeError.value = (e as Error).message || '知识气泡读取失败，请重试'
    }
  } finally {
    if (req === knowledgeRequest) knowledgeLoading.value = false
  }
}

function openKnowledge() {
  if (hiddenEffective.value || props.focused || feedBusy.value) return
  mode.value = 'knowledge'
  knowledgeDeckOpen.value = true
  bubbles.value = []
  food.value = null
  if (feedState.value === 'chasing') {
    knowledgeBubble.value = null
    feedState.value = 'idle'
  }
  if (!knowledge.value || knowledge.value.exam_id !== selectedExamId.value) void loadKnowledge()
  say('挑一颗知识泡泡，让我追过去。只喂当前考试里有原文依据的考点。')
  void nextTick(() => {
    knowledgeDeck.value?.scrollIntoView({ block: 'start', behavior: noAuto.value ? 'auto' : 'smooth' })
  })
}
function closeKnowledge() {
  if (feedBusy.value) return
  knowledgeDeckOpen.value = false
  if (mode.value === 'knowledge') mode.value = 'free'
  if (feedState.value === 'chasing') {
    knowledgeBubble.value = null
    feedState.value = 'idle'
  }
}
function toggleKnowledge() {
  if (knowledgeDeckOpen.value) closeKnowledge()
  else openKnowledge()
}

function chooseKnowledge(item: CompanionKnowledgeItem) {
  if (hiddenEffective.value || props.focused || feedBusy.value || !selectedExamId.value) return
  if (restUntil.value) endRest()
  selectedKnowledge.value = item
  feedResult.value = null
  feedCreated.value = null
  feedNote.value = ''
  feedError.value = ''
  feedState.value = 'chasing'
  const spot = { x: 0.2 + Math.random() * 0.6, y: 0.27 + Math.random() * 0.42 }
  knowledgeBubble.value = { item, x: spot.x, y: spot.y }
  food.value = null
  bubbles.value = []
  mode.value = 'knowledge'
  note(`放出了知识泡泡：${item.title}`)
  void nextTick(() => {
    sea.value?.scrollIntoView({ block: 'center', behavior: noAuto.value ? 'auto' : 'smooth' })
  })
  if (noAuto.value) {
    x.value = spot.x
    y.value = spot.y
    void finishKnowledge()
    return
  }
  tx = spot.x
  ty = spot.y
  nextTurn = performance.now() + 9000
  mood.value = 'thinking'
  say(`我去追“${shortTitle(item.title)}”那颗知识泡泡。`)
}

async function finishKnowledge(retry = false) {
  if (feedBusy.value || !selectedKnowledge.value || !selectedExamId.value) return
  if (!retry && feedState.value !== 'chasing') return
  feedBusy.value = true
  const generation = ++feedGeneration
  feedState.value = 'posting'
  feedError.value = ''
  if (retry) {
    feedNote.value = ''
    feedResult.value = null
    feedCreated.value = null
  }
  const item = selectedKnowledge.value
  const examId = selectedExamId.value
  mood.value = 'thinking'
  try {
    const res = await feedCompanionKnowledge(examId, item.node_id)
    if (generation !== feedGeneration) return
    const result = res.item || item
    feedResult.value = result
    feedCreated.value = !!res.created
    feedNote.value = res.note || ''
    fedTodayCount.value = Number.isFinite(Number(res.fed_today_count)) ? Number(res.fed_today_count) : fedTodayCount.value
    item.fed_today = true
    if (res.item) Object.assign(item, res.item)
    feedState.value = 'done'
    mood.value = 'happy'
    react('happy')
    if (res.created) {
      say(`吃掉了“${item.title}”这颗知识泡泡。投喂只算陪伴，不增加掌握度。`)
      note(`投喂了知识点：${item.title}`)
    } else {
      say('这颗知识泡泡今天已经喂过了，服务端没有重复记录。我们还可以再看一遍原文。')
      note('今天已喂过同一知识点，未重复记录')
    }
  } catch (e) {
    if (generation !== feedGeneration) return
    feedState.value = 'error'
    feedError.value = (e as Error).message || '投喂失败，请重试'
    feedResult.value = null
    mood.value = 'idle'
    say('这颗知识泡泡还没吃到，海水有点急。可以再试一次。')
    note('投喂没有完成，等待重试')
  } finally {
    if (generation !== feedGeneration) return
    feedBusy.value = false
    knowledgeBubble.value = null
    if (feedState.value === 'done' || feedState.value === 'error') {
      void nextTick(() => {
        const el = knowledgeDeck.value?.querySelector('.feed-result') as HTMLElement | null
        el?.scrollIntoView({ block: 'center', behavior: noAuto.value ? 'auto' : 'smooth' })
      })
    }
  }
}
function retryFeed() {
  if (!selectedKnowledge.value || feedBusy.value) return
  void finishKnowledge(true)
}
function repeatFeed() {
  if (feedItem.value) chooseKnowledge(feedItem.value)
}
function pickAnother() {
  if (feedBusy.value) return
  feedResult.value = null
  selectedKnowledge.value = null
  feedState.value = 'idle'
  feedNote.value = ''
  feedError.value = ''
  openKnowledge()
}
function studySelected(tab: StudyTab) {
  const item = feedItem.value
  if (!item) return
  openStudy({
    materialId: item.material_id,
    nodeId: item.node_id,
    pageNo: item.page_no,
    tab,
    source: 'ocean'
  })
}

function onAuth() {
  cancel()
  resetDeck()
  try {
    sessionStorage.removeItem('nengkao:ocean-rest')
  } catch {
    /* ignore */
  }
  restUntil.value = 0
  food.value = null
  bubbles.value = []
  pops.value = 0
  touches.value = 0
  snacks.value = 0
  log.value = ['来到小考的海']
  x.value = 0.48
  y.value = 0.48
  knowledge.value = null
  knowledgeDeckOpen.value = false
  knowledgeError.value = ''
  knowledgeLoading.value = false
  fedTodayCount.value = 0
  selectedKnowledge.value = null
  knowledgeBubble.value = null
  feedState.value = 'idle'
  feedResult.value = null
  feedCreated.value = null
  feedNote.value = ''
  feedError.value = ''
  feedBusy.value = false
  void loadCompanion()
}

function onVisibility() {
  pageHidden.value = document.hidden
  if (document.hidden) cancel()
}

function onKeydown(e: KeyboardEvent) {
  if (e.key === 'Escape' && knowledgeDeckOpen.value && !feedBusy.value) closeKnowledge()
}

function motionChange() {
  reducedSystem.value = !!mq?.matches
}

watch(companion, (p) => {
  if (p) {
    companionReady.value = true
    const count = Number(p.fed_today_count)
    if (Number.isFinite(count)) fedTodayCount.value = count
  }
}, { immediate: true })

watch(selectedExamId, () => {
  resetDeck()
  feedResult.value = null
  selectedKnowledge.value = null
  knowledgeBubble.value = null
  feedState.value = 'idle'
  feedCreated.value = null
  feedNote.value = ''
  feedError.value = ''
  if (knowledgeDeckOpen.value) void loadKnowledge()
})

watch(noAuto, (value) => {
  if (value && knowledgeBubble.value && feedState.value === 'chasing') {
    x.value = knowledgeBubble.value.x
    y.value = knowledgeBubble.value.y
    void finishKnowledge()
  }
})

watch(hiddenEffective, (value) => {
  if (value) {
    cancel()
    knowledgeDeckOpen.value = false
    if (feedState.value === 'chasing') {
      knowledgeBubble.value = null
      feedState.value = 'idle'
    }
    food.value = null
  }
})

watch(() => props.focused, (value) => {
  if (value) {
    cancel()
    knowledgeDeckOpen.value = false
    if (feedState.value === 'chasing') {
      knowledgeBubble.value = null
      feedState.value = 'idle'
    }
    food.value = null
    bubbles.value = []
    mood.value = 'sleep'
  } else {
    mood.value = restUntil.value ? 'sleep' : 'idle'
  }
})

onMounted(() => {
  try {
    const until = Number(sessionStorage.getItem('nengkao:ocean-rest'))
    if (until > Date.now() && until <= Date.now() + 180000) {
      restUntil.value = until
      mood.value = 'sleep'
    }
  } catch {
    /* ignore */
  }
  if (!companion.value) void loadCompanion().then(() => (companionReady.value = true))
  else companionReady.value = true
  mq = matchMedia('(prefers-reduced-motion: reduce)')
  motionChange()
  mq.addEventListener('change', motionChange)
  raf = requestAnimationFrame(frame)
  clockTimer = setInterval(() => {
    now.value = Date.now()
    if (restUntil.value && restLeft.value === 0) endRest()
  }, 250)
  pageHidden.value = document.hidden
  window.addEventListener('nengkao:auth-changed', onAuth)
  window.addEventListener('resize', resize)
  window.addEventListener('keydown', onKeydown)
  document.addEventListener('visibilitychange', onVisibility)
})

onBeforeUnmount(() => {
  ++feedGeneration
  ++knowledgeRequest
  cancel()
  cancelAnimationFrame(raf)
  clearInterval(clockTimer)
  clearTimeout(clickTimer)
  clearTimeout(reactionTimer)
  mq?.removeEventListener('change', motionChange)
  window.removeEventListener('nengkao:auth-changed', onAuth)
  window.removeEventListener('resize', resize)
  window.removeEventListener('keydown', onKeydown)
  document.removeEventListener('visibilitychange', onVisibility)
})
</script>

<template>
<section class="ocean-page">
 <header class="ocean-heading"><div><h1>小考的海</h1><p>把紧绷放一放，陪 {{name}} 游一会。</p></div><button class="chip-btn" @click="settings"><AppIcon name="account"/>小考设置</button></header>
 <p v-if="failure||error" class="ocean-error" role="alert">{{failure||error}} <button @click="failure='';loadCompanion()">重试</button></p>
 <div class="ocean-layout">
  <div class="ocean-main">
   <div ref="sea" class="ocean-stage" :class="{night,dragging,'quiet-motion':noAuto}" aria-label="小考的互动海洋，三层抽象海浪与可拖动的小考" @click="water">
    <OceanWaves :night="night" :motion="noAuto?'off':'standard'" :paused="pageHidden" />
    <div class="sea-top"><span>{{night?'月光海湾':'晴日浅海'}}</span><button @click.stop="night=!night">{{night?'切换白天':'切换夜晚'}}</button></div>
    <div v-if="restUntil" class="breath-guide"><b>{{breath}}</b><span>{{clock}}</span></div>
    <template v-if="companionReady && !hiddenEffective && !focused">
     <span v-if="food" class="ocean-biscuit" :style="{left:food.x*100+'%',top:food.y*100+'%'}" aria-label="等待小考追逐的饼干"></span>
     <button v-for="b in bubbles" :key="b.id" class="play-bubble" :aria-label="`戳破泡泡 ${b.id+1}`" :style="{left:b.x*100+'%',top:b.y*100+'%'}" @click.stop="pop(b.id)"></button>
     <div v-if="knowledgeBubble" class="knowledge-bubble" :class="{posting:feedState==='posting'}" :style="{left:knowledgeBubble.x*100+'%',top:knowledgeBubble.y*100+'%'}" role="img" :aria-label="`知识泡泡：${knowledgeBubble.item.title}`">
      <span class="kb-icon"><AppIcon name="notes" :size="22" /></span>
      <span class="kb-label">{{ shortTitle(knowledgeBubble.item.title) }}</span>
     </div>
     <button ref="fish" class="ocean-fish" data-testid="ocean-fish" :class="[reaction,{held:dragging}]" :style="{left:x*100+'%',top:y*100+'%'}" aria-label="小考，可拖动、点击摸摸、双击翻身；方向键移动" @pointerdown.stop.prevent="down" @pointermove.stop="move" @pointerup.stop="up" @pointercancel="pointer===$event.pointerId && cancel()" @lostpointercapture="pointer===$event.pointerId && cancel()" @dblclick.stop="flip" @click.stop @keydown.enter.prevent="pet" @keydown.space.prevent="pet" @keydown.left.prevent="keyMove(-.06,0)" @keydown.right.prevent="keyMove(.06,0)" @keydown.up.prevent="keyMove(0,-.06)" @keydown.down.prevent="keyMove(0,.06)">
      <div class="fish-direction" :style="{transform:`scaleX(${facing})`}"><WhaleAvatar :mood="restUntil?'sleep':mood" /></div>
     </button>
    </template>
    <div v-else-if="hiddenEffective" class="sea-hidden">
     <p>{{ placement==='hidden' ? '小考现在在所有页面之外休息。' : '小考暂时去歇一会了。' }}</p>
     <button v-if="placement==='hidden'" @click.stop="restoreEverywhere" :disabled="busy">恢复各页面陪伴</button>
     <button v-else @click.stop="pref({hidden:false})" :disabled="busy">唤回小考</button>
     <button class="sea-hidden-link" @click.stop="settings">去陪伴设置</button>
    </div>
    <div v-else-if="focused" class="sea-exam-note"><b>模拟作答中</b><span>小考先安静等你，交卷后自动回来。</span></div>
    <div class="sea-caption">
     <span v-if="focused">模拟作答中，小考先安静待着</span>
     <span v-else-if="dragging">跟着你的手游动</span>
     <span v-else-if="restUntil">陪你呼吸 · 休息不计入专注时长</span>
     <span v-else-if="feedState==='posting'">小考正在吃掉这颗知识泡泡</span>
     <span v-else-if="knowledgeBubble">知识泡泡在前方，小考去追</span>
     <span v-else-if="mode==='food'">点海水放饼干 · 小考会游过去</span>
     <span v-else-if="mode==='bubbles'">点点泡泡 · 本次戳破 {{pops}} 个</span>
     <span v-else>拖动带它游 · 点击摸摸 · 双击翻身</span>
    </div>
   </div>
   <div class="ocean-dialogue" aria-live="polite"><b>{{name}}</b><p>{{companion?.quiet?'安静陪着你，想互动随时叫我。':message}}</p><button v-if="restUntil" @click="endRest">结束休息</button></div>
   <div class="sea-toolbar">
    <button @click="pet" :disabled="hiddenEffective||focused"><AppIcon name="companion"/>摸摸</button>
    <button class="knowledge-primary" data-testid="knowledge-open" :aria-pressed="knowledgeDeckOpen" @click="toggleKnowledge" :disabled="hiddenEffective||focused"><AppIcon name="notes"/>知识投喂</button>
    <button :aria-pressed="mode==='bubbles'" @click="choose('bubbles')" :disabled="hiddenEffective||focused"><AppIcon name="bubbles"/>玩泡泡</button>
    <button @click="rest" :disabled="!!restUntil||hiddenEffective||focused"><AppIcon name="focus"/>呼吸休息</button>
   </div>

   <section v-if="knowledgeDeckOpen" ref="knowledgeDeck" class="knowledge-deck" data-testid="knowledge-deck">
    <header class="knowledge-head">
     <div><h2>知识投喂</h2><p>挑一个真实考点，让小考追着知识泡泡吃掉它。只取当前考试范围内、有原文依据的考点。</p></div>
     <button class="text-action" @click="closeKnowledge" :disabled="feedBusy">收起</button>
    </header>
    <div class="knowledge-meta"><span>{{examName}}</span><span>今天已投喂 {{fedTodayCount}} 颗</span><span>不增加掌握度或成绩</span></div>
    <p v-if="knowledgeLoading" class="knowledge-state">正在找有原文依据的考点…</p>
    <p v-else-if="knowledgeError" class="knowledge-state knowledge-error" role="alert">{{knowledgeError}} <button @click="loadKnowledge">重试</button></p>
    <div v-else-if="!selectedExamId" class="knowledge-empty">
     <p>先在“课程与考试”里选一个考试；只会出现你有权访问的考点。</p>
     <div class="knowledge-empty-actions"><button class="primary-btn" @click="navigate('courses')">去选择考试</button><button class="text-action" @click="navigate('materials')">查看资料</button></div>
    </div>
    <div v-else-if="!knowledgeItems.length" class="knowledge-empty">
     <p>{{knowledgeEmptyNote}}</p>
     <div class="knowledge-empty-actions"><button class="primary-btn" @click="navigate('courses')">查看考试范围</button><button class="text-action" @click="navigate('materials')">整理资料</button></div>
    </div>
    <template v-else>
     <div class="recall-search">
      <input type="search" v-model="query" @input="revealed=''" aria-label="搜索考点、资料或原文" placeholder="搜索考点、资料或原文" />
      <span aria-live="polite">{{ matches.length }} 个考点</span>
     </div>
     <p v-if="!matches.length" class="knowledge-state">没有匹配的考点。<button class="knowledge-feed" @click="query=''">清空搜索</button></p>
     <ol v-else class="knowledge-list">
     <li v-for="item in matches" :key="item.node_id" data-testid="knowledge-item" :data-node-id="item.node_id">
      <div class="knowledge-copy">
       <b>{{item.title}}</b>
       <button class="recall-toggle" :aria-expanded="revealed===item.node_id" @click="revealed=revealed===item.node_id?'':item.node_id">{{ revealed===item.node_id?'收起原文 ↑':'先回忆，再核对原文 ↓' }}</button>
       <blockquote v-if="revealed===item.node_id">{{item.evidence_quote}}</blockquote>
       <span>{{item.material_filename || '材料'}} · 第 {{item.page_no}} 页</span>
       <span v-if="item.fed_today" class="fed-badge">今天喂过</span>
      </div>
      <button class="knowledge-feed" data-testid="knowledge-feed" :disabled="feedBusy||focused" @click="chooseKnowledge(item)">{{knowledgeBubble?.item.node_id===item.node_id && feedState==='chasing' ? '追赶中…' : item.fed_today ? '再喂一次' : '投喂'}}</button>
     </li>
    </ol>
    </template>
    <section v-if="selectedKnowledge && (feedState==='chasing'||feedState==='posting')" class="feed-result feed-pending" data-testid="knowledge-result" data-state="chasing">
     <div class="feed-status"><b>{{feedState==='posting'?'小考正在吃掉它…':'去追知识泡泡…'}}</b><span>{{feedState==='posting'?'服务端确认后才会记录；不会写入掌握度。':'它就在海里，等小考游过去。'}}</span></div>
    </section>
    <section v-else-if="selectedKnowledge && feedState==='done' && feedItem" class="feed-result" data-testid="knowledge-result" data-state="done" :data-created="String(feedCreated)" aria-live="polite">
     <header><small>{{feedCreated===false?'今天已投喂过':'知识泡泡吃掉了'}}</small><h3>{{feedItem.title}}</h3><p>{{feedItem.material_filename}} · 第 {{feedItem.page_no}} 页</p></header>
     <blockquote>{{feedItem.evidence_quote}}</blockquote>
     <p v-if="feedNote" class="feed-note">{{feedNote}}</p>
     <div class="feed-actions">
      <button class="primary-btn" data-testid="knowledge-study" @click="studySelected('practice')">去学这个点</button>
      <button class="text-action" data-testid="knowledge-source" @click="studySelected('source')">看原文</button>
      <button class="text-action" data-testid="knowledge-repeat" @click="repeatFeed" :disabled="feedBusy">再喂一次</button>
      <button class="text-action" @click="pickAnother">换一个</button>
     </div>
     <p class="feed-disclaimer">投喂只是陪伴互动，不增加作答、掌握度、计划或成绩。</p>
    </section>
    <section v-else-if="selectedKnowledge && feedState==='error'" class="feed-result feed-failed" data-testid="knowledge-result" data-state="error" aria-live="assertive">
     <div class="feed-status"><b>这次没有投喂成功</b><span>{{feedError}}</span></div>
     <div class="feed-actions"><button class="primary-btn" @click="retryFeed" :disabled="feedBusy">重试投喂</button><button class="text-action" @click="loadKnowledge">刷新考点</button><button class="text-action" @click="pickAnother">换一个</button></div>
     <p class="feed-disclaimer">没有伪造成功，也没有写入任何学习记录。</p>
    </section>
   </section>
  </div>
  <aside class="ocean-aside">
   <section><h2>按你的节奏</h2><button class="ocean-option" :aria-pressed="swimming" @click="swimming=!swimming"><span><b>自由游动</b><small>{{noAuto?'已遵循减少/关闭动态偏好':'不碰它的时候，自己在海里转转'}}</small></span><span>{{swimming?'开启':'暂停'}}</span></button><button class="ocean-option" :aria-pressed="companion?.quiet" :disabled="busy" @click="pref({quiet:!companion?.quiet})"><span><b>安静陪伴</b><small>保留互动，少一点话</small></span><span>{{companion?.quiet?'开启':'关闭'}}</span></button><button class="text-action" @click="choose('free')">回到自由陪伴</button><button class="text-action" @click="feedHere" :disabled="hiddenEffective||focused">追饼干（纯玩耍）</button></section>
   <section class="sea-log"><h2>这一会儿</h2><p>摸摸 {{touches}} 次 · 追到 {{snacks}} 块饼干</p><p>今天投喂 {{fedTodayCount}} 颗知识气泡</p><ol><li v-for="(line,i) in log" :key="i">{{line}}</li></ol><small>仅记录本次互动与陪伴事件，不计入成绩或掌握度。</small></section>
   <section class="sea-learning"><h2>准备好了，再出发</h2><p>可以回到今日安排，也可以和小考一起留一段专注时间。</p><button class="primary-btn" @click="navigate('focus')">一起专注 <AppIcon name="play"/></button><button class="text-action" @click="navigate('today')">看看今日安排</button></section>
   <button class="text-action" @click="placement==='hidden'?restoreEverywhere():pref({hidden:!companion?.hidden})" :disabled="busy">{{hiddenEffective?'唤回小考':'让小考歇一会'}}</button>
  </aside>
 </div>
</section>
</template>

<style scoped>
.ocean-page{max-width:1200px;margin:auto}
.ocean-heading{display:flex;align-items:center;justify-content:space-between;gap:16px;margin-bottom:24px}
.ocean-heading h1{font-size:28px;margin:0 0 6px}
.ocean-heading p{color:#626f84;margin:0}
.ocean-heading button{display:flex;align-items:center;gap:8px;flex:none;min-height:44px}
.ocean-layout{display:grid;grid-template-columns:minmax(0,1fr) 260px;gap:28px}
.ocean-main{min-width:0}
.ocean-stage{position:relative;height:530px;isolation:isolate;overflow:hidden;border-radius:16px;background:#06455f;cursor:crosshair}
.sea-top{position:absolute;z-index:3;top:18px;left:20px;right:20px;display:flex;justify-content:space-between;align-items:center;color:#fff;font-size:13px}
.sea-top>span{background:#083f60bd;padding:6px 10px;border-radius:7px}
.sea-top button{background:#f4fbffeb;color:#234b65;border:0;border-radius:8px;min-height:44px;padding:0 12px;cursor:pointer}
.ocean-fish{position:absolute;width:180px;height:150px;transform:translate(-50%,-50%);border:0;background:transparent;padding:0;touch-action:none;cursor:grab;z-index:3;filter:drop-shadow(0 12px 12px #023e5340)}
.held{cursor:grabbing}
.ocean-fish:focus-visible{outline:3px solid #fff;border-radius:50%}
.fish-direction{width:100%;height:100%}
.ocean-fish :deep(ellipse:first-child){display:none}
.ocean-fish :deep(.whale-body){animation:sea-swim 2.8s ease-in-out infinite}
.ocean-fish.held :deep(.whale-body){animation:none;transform:rotate(-8deg)}
.ocean-fish.wobble :deep(.whale-body){animation:sea-wobble 1s ease-out}
.ocean-fish.roll :deep(.whale-body){animation:sea-roll 1s ease-in-out}
.ocean-fish.happy :deep(.whale-body){animation:sea-happy .8s ease-out}
.knowledge-bubble{position:absolute;transform:translate(-50%,-50%);z-index:2;display:flex;flex-direction:column;align-items:center;gap:7px;pointer-events:none}
.kb-icon{width:56px;height:56px;border-radius:50%;display:grid;place-items:center;color:#1d6b80;background:#ffffffd9;border:2px solid #d6f3fb;box-shadow:0 10px 24px #032f4647,inset 0 0 0 7px #ffffff2e;animation:kb-float 3.6s ease-in-out infinite}
.kb-label{max-width:168px;white-space:nowrap;overflow:hidden;text-overflow:ellipsis;background:#063b58e6;color:#fff;font-size:12px;line-height:1.2;padding:5px 9px;border-radius:999px}
.knowledge-bubble.posting .kb-icon{animation:kb-eat .5s ease-in-out infinite alternate}
.sea-caption{position:absolute;bottom:16px;left:16px;right:16px;text-align:center;pointer-events:none;color:#fff;font-size:13px;z-index:4}
.sea-caption span{display:inline-block;background:#063b58d9;padding:8px 12px;border-radius:8px}
.ocean-dialogue{display:flex;align-items:baseline;gap:16px;padding:20px 0 18px;min-height:84px}
.ocean-dialogue>b{color:#246875;white-space:nowrap}
.ocean-dialogue p{font-size:15px;margin:0;line-height:1.7;color:#394f66}
.ocean-dialogue button{min-width:80px;min-height:44px;background:none;border:0;color:#365fc1;cursor:pointer}
.sea-toolbar{display:flex;gap:10px;flex-wrap:wrap}
.sea-toolbar button{min-height:48px;flex:1;display:flex;gap:7px;align-items:center;justify-content:center;border:1px solid #d6e2e7;border-radius:10px;background:#fff;color:#315b6b;white-space:nowrap;font-size:14px;padding:8px 10px;cursor:pointer}
.sea-toolbar button[aria-pressed=true]{background:#dfeeea;border-color:#72a79f}
.sea-toolbar .knowledge-primary{background:#e7f4f5;border-color:#8fc3c8;color:#1c6775;font-weight:700}
.sea-toolbar .knowledge-primary[aria-pressed=true]{background:#cfe9ea;border-color:#5fa9b1}
.sea-toolbar button:disabled{opacity:.5;cursor:not-allowed}
.ocean-aside{display:flex;flex-direction:column;gap:28px}
.ocean-aside section{padding-bottom:20px;border-bottom:1px solid #e2e6ee}
.ocean-aside h2{font-size:18px;margin:0 0 16px}
.ocean-option{display:flex;justify-content:space-between;align-items:center;gap:12px;text-align:left;width:100%;border:0;background:transparent;padding:8px 0 16px;color:#31506b;cursor:pointer}
.ocean-option b{font-size:14px;display:block}
.ocean-option small{font-size:12px;color:#626f84;display:block;margin-top:5px}
.ocean-option>span:last-child{font-size:12px;flex:none;background:#e6edf9;padding:6px 9px;border-radius:7px}
.sea-log p,.sea-learning p{font-size:14px;color:#626f84;line-height:1.7;margin:0 0 8px}
.sea-log ol{list-style:none;padding:0;font-size:14px;line-height:2.2;color:#3d596e;margin:8px 0}
.sea-log small{font-size:12px;color:#626f84;line-height:1.6;display:block}
.sea-learning .primary-btn{display:flex;align-items:center;justify-content:space-between;min-height:46px;width:100%}
.sea-learning .text-action{margin:0;width:100%;min-height:44px}
.feed-actions .text-action,.knowledge-head .text-action{margin:0}
.sea-learning .primary-btn,.feed-actions .primary-btn{background:transparent;color:#166678;border:0;box-shadow:none;padding-inline:0}
.sea-learning{background:linear-gradient(125deg,#edf8f7,#f3f7ff);padding:16px;border-radius:14px}
.ocean-error{background:#fff0e8;color:#8a402a;padding:12px;border-radius:8px}
.ocean-error button{background:none;border:0;text-decoration:underline;color:inherit;min-height:44px;cursor:pointer}
.ocean-biscuit{position:absolute;z-index:2;width:22px;height:22px;background:#efc684;border:3px dotted #ad7539;border-radius:50%;transform:translate(-50%,-50%)}
.play-bubble{position:absolute;z-index:4;transform:translate(-50%,-50%);width:48px;height:48px;border:2px solid #eefbffff;background:#bdeeff40;box-shadow:inset 5px 5px 0 #fff3;border-radius:50%;cursor:pointer}
.play-bubble:active{scale:.85}
.breath-guide{position:absolute;top:68px;left:0;right:0;text-align:center;color:#fff;z-index:2;pointer-events:none}
.breath-guide b{font-size:23px;display:block;text-shadow:0 2px 5px #194963}
.breath-guide span{font-size:14px;font-variant-numeric:tabular-nums}
.sea-hidden{position:absolute;inset:34% 0 auto;text-align:center;color:#fff;z-index:5;padding:0 20px}
.sea-hidden p{margin:0 0 14px;font-size:15px;line-height:1.7;text-shadow:0 2px 8px #032f46}
.sea-hidden button{min-height:44px;padding:8px 20px;border:0;border-radius:8px;color:#246875;background:#f4fbff;cursor:pointer;margin:0 4px 8px}
.sea-hidden .sea-hidden-link{background:transparent;color:#e8f7ff;text-decoration:underline}
.sea-exam-note{position:absolute;inset:38% 12% auto;text-align:center;color:#fff;z-index:5;background:#063b58d9;border-radius:12px;padding:18px 16px}
.sea-exam-note b{display:block;font-size:17px;margin-bottom:6px}
.sea-exam-note span{font-size:13px;line-height:1.6;color:#d9eef3}
.quiet-motion *,.quiet-motion :deep(*){animation:none!important;transition:none!important}

.knowledge-deck{margin-top:18px;background:#fff;border:1px solid #dbe7eb;border-radius:16px;padding:20px;scroll-margin-top:80px}
.knowledge-head{display:flex;justify-content:space-between;gap:14px;align-items:flex-start}
.knowledge-head h2{font-size:19px;margin:0 0 6px}
.knowledge-head p{margin:0;font-size:13px;line-height:1.65;color:#626f84;max-width:60ch}
.knowledge-head .text-action{flex:none;min-height:44px;border:0;background:none;color:#365fc1;cursor:pointer}
.knowledge-meta{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px}
.knowledge-meta span{font-size:11px;color:#3f6170;background:#eef5f7;border-radius:999px;padding:4px 9px}
.knowledge-state{margin:14px 0 0;font-size:13px;color:#626f84}
.knowledge-error{background:#fff1ea;color:#8a3d22;border-radius:9px;padding:10px 12px}
.knowledge-error button{border:0;background:none;color:inherit;text-decoration:underline;min-height:44px;cursor:pointer}
.knowledge-empty{margin-top:14px;padding:16px;background:#f7fafb;border:1px solid #e3ecef;border-radius:12px}
.knowledge-empty p{margin:0;font-size:13px;line-height:1.7;color:#4e6470}
.knowledge-empty-actions{display:flex;gap:8px;flex-wrap:wrap;margin-top:12px;align-items:center}
.knowledge-empty-actions .text-action{border:0;background:none;color:#365fc1;min-height:46px;padding:0 6px;cursor:pointer}
.recall-search{display:flex;align-items:center;gap:12px;margin-top:16px;border-bottom:1px solid #96bbb9;color:#426774;font-size:13px}
.recall-search input{font:inherit;font-size:16px;color:#193e4c;background:transparent;min-width:0;flex:1;border:none;padding:12px 2px}
.recall-toggle{align-self:flex-start;background:none;border:0;min-height:44px;color:#176675;font:inherit;font-size:13px;padding:0;cursor:pointer}
.knowledge-copy{overflow-wrap:anywhere}
.knowledge-copy blockquote{margin:0 0 8px;padding:9px 12px;border-left:3px solid #4c9694;background:#eff8f7;font-size:14px;line-height:1.75;color:#234751}
.knowledge-list{list-style:none;margin:12px 0 0;padding:0;max-height:330px;overflow:auto}
.knowledge-list li{display:flex;justify-content:space-between;align-items:center;gap:14px;padding:12px 2px;border-top:1px solid #eef2f4}
.knowledge-list li:first-child{border-top:0}
.knowledge-copy{min-width:0;display:flex;flex-direction:column;gap:3px}
.knowledge-copy b{font-size:14px;line-height:1.5;color:#26344b}
.knowledge-copy span{font-size:12px;color:#6b7b86}
.knowledge-copy .fed-badge{align-self:flex-start;background:#fdf1dc;color:#8a5a00;border-radius:999px;padding:1px 8px;font-size:11px;margin-top:2px}
.knowledge-feed{flex:none;border:0;background:none;color:#365fc1;font-weight:700;font-size:13px;min-height:44px;padding:8px 6px;cursor:pointer;white-space:nowrap}
.knowledge-feed:disabled{color:#8d99a6;cursor:not-allowed}
.feed-result{margin-top:16px;border:1px solid #dbe8ec;border-radius:12px;padding:16px;background:#f4f9fa}
.feed-result header small{font-size:11px;color:#2f7180;font-weight:700}
.feed-result header h3{font-size:18px;line-height:1.45;margin:4px 0 3px;color:#22343f}
.feed-result header p{margin:0;font-size:12px;color:#627783}
.feed-result blockquote{margin:12px 0;background:#fff;border:1px solid #e3ebee;border-radius:10px;padding:12px 14px;font-size:14px;line-height:1.75;color:#38515c;white-space:pre-wrap}
.feed-note{margin:0 0 10px;font-size:12px;line-height:1.65;color:#2f6f61;background:#eaf6f2;border-radius:8px;padding:8px 10px}
.feed-actions{display:flex;gap:8px;flex-wrap:wrap;align-items:center}
.feed-actions .primary-btn{min-height:46px;padding:0 18px}
.feed-actions .text-action{border:0;background:none;color:#365fc1;min-height:46px;padding:0 6px;cursor:pointer}
.feed-actions .text-action:disabled{color:#8d99a6;cursor:not-allowed}
.feed-disclaimer{margin:10px 0 0;font-size:11px;line-height:1.6;color:#6b7b86}
.feed-pending{padding:18px}
.feed-status{display:flex;flex-direction:column;gap:4px}
.feed-status b{font-size:14px;color:#274b57}
.feed-status span{font-size:12px;color:#627783;line-height:1.6}
.feed-failed{background:#fff6f1;border-color:#f0d8ca}
.feed-failed .feed-status b{color:#8a3d22}

@keyframes sea-swim{50%{transform:translateY(-5px) rotate(2deg)}}
@keyframes sea-wobble{20%{transform:rotate(15deg)}40%{transform:rotate(-13deg)}65%{transform:rotate(7deg)}85%{transform:rotate(-3deg)}}
@keyframes sea-roll{to{transform:rotate(360deg)}}
@keyframes sea-happy{40%{transform:translateY(-12px) rotate(-5deg)}}
@keyframes kb-float{50%{transform:translateY(-7px)}}
@keyframes kb-eat{to{transform:scale(.82)}}

@media(max-width:1100px){.ocean-layout{grid-template-columns:minmax(0,1fr) 230px;gap:20px}.ocean-stage{height:500px}.sea-toolbar{gap:6px}.sea-toolbar button{font-size:13px;gap:4px}.knowledge-deck{padding:18px}}
@media(max-width:760px){
 .ocean-heading{align-items:flex-start;margin-bottom:18px}.ocean-heading h1{font-size:26px}.ocean-heading p{font-size:13px;max-width:25ch}.ocean-heading button{font-size:12px;padding:8px}.ocean-heading button svg{display:none}
 .ocean-layout{display:block}.ocean-stage{height:440px;border-radius:14px}.ocean-fish{width:140px;height:118px}.sea-top{left:12px;right:12px;top:12px}.sea-caption{font-size:12px;left:8px;right:8px}
 .ocean-dialogue{padding:16px 0;gap:12px;min-height:90px}.ocean-dialogue p{font-size:14px}
 .sea-toolbar{display:grid;grid-template-columns:1fr 1fr;gap:8px}
 .ocean-aside{margin-top:28px;gap:24px}.sea-top>span{font-size:12px}.ocean-aside section{padding-bottom:18px}
 .knowledge-deck{margin-top:16px;padding:16px}.knowledge-head{flex-direction:column;gap:4px}.knowledge-head .text-action{align-self:flex-end}
 .knowledge-list{max-height:290px}.feed-actions .primary-btn,.feed-actions .text-action{flex:1;min-width:120px}
 .kb-icon{width:50px;height:50px}.kb-label{max-width:140px}
 .sea-exam-note{inset:36% 6% auto}
}
@media(max-width:360px){.ocean-stage{height:400px}.ocean-fish{width:124px;height:104px}.ocean-heading button{max-width:92px;white-space:normal}.ocean-heading p{max-width:19ch}.knowledge-deck{padding:14px}.knowledge-list li{gap:8px}}
</style>
