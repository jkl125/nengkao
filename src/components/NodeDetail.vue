<script setup lang="ts">
import { computed, ref } from 'vue'
import { useNengkao } from '../composables/useNengkao'
import { EXERCISES, POINT_META } from '../data/catalog'
import type { PointId } from '../types'

const props = defineProps<{ pointId: PointId }>()
const emit = defineEmits<{ (e: 'close'): void }>()

const { state, submitExercise, saveError } = useNengkao()

const meta = computed(() => POINT_META[props.pointId])
const exercise = computed(() => EXERCISES[props.pointId])
const node = computed(() => state.nodes[props.pointId])
const logs = computed(() => state.logs.filter((l) => l.pointId === props.pointId))

const answer = ref('')
const hintShown = ref(false)
const feedback = ref<{ ok: boolean; msg: string } | null>(null)

async function submit() {
  const v = Number(answer.value)
  if (answer.value.trim() === '' || Number.isNaN(v)) {
    feedback.value = { ok: false, msg: '请输入一个数字答案。' }
    return
  }
  const ok = await submitExercise(props.pointId, v)
  if (saveError.value) {
    feedback.value = { ok: false, msg: saveError.value }
    return
  }
  feedback.value = {
    ok,
    msg: ok ? '做得对！该节点已更新。' : `答错了，正确答案是 ${exercise.value.answer}。可看提示后再试。`
  }
  answer.value = ''
}

function formatTime(ts: number) {
  const d = new Date(ts)
  return `${String(d.getHours()).padStart(2, '0')}:${String(d.getMinutes()).padStart(2, '0')}`
}

const stepLabel: Record<string, string> = {
  slope: '求斜率',
  intercept: '求截距',
  intercept_isolated: '单独测截距',
  exercise: '节点练习'
}
</script>

<template>
  <div class="modal-mask" @click.self="emit('close')">
    <div class="modal-sheet">
      <div class="sheet-head">
        <h3>{{ meta.name }}</h3>
        <button class="close-x" @click="emit('close')">×</button>
      </div>
      <span class="status-badge" :class="`status-${node.status}`">
        当前状态：{{ node.status === 'mastered' ? '独立做对' : node.status === 'needs_hint' ? '需要提示' : '未测' }}
      </span>

      <div class="material-box">
        <span class="demo-tag">示例讲解</span>
        <div>{{ meta.material }}</div>
        <div style="margin-top: 6px; color: #56607a">例：{{ meta.example }}</div>
        <div v-if="node.errorPattern" style="margin-top: 6px; color: #b3313c">
          错因记录：{{ node.errorPattern }}
        </div>
      </div>

      <h4 class="mini-head">我的作答记录</h4>
      <div v-if="logs.length === 0" class="muted">这个节点还没有作答记录。</div>
      <div v-for="l in logs" :key="l.id" class="log-row">
        <span :class="l.correct ? 'dot-ok' : 'dot-bad'">{{ l.correct ? '✓' : '✗' }}</span>
        <span style="flex: 1">
          <b>{{ stepLabel[l.step] }}</b>：{{ l.summary }}
          <span class="muted" v-if="l.usedHint">（用过提示）</span>
        </span>
        <span class="muted">{{ formatTime(l.at) }}</span>
      </div>

      <h4 class="mini-head">下一道练习</h4>
      <div class="material-box" style="background: #f3f6ff">
        <div style="font-weight: 700; margin-bottom: 4px">{{ exercise.stem }}</div>
        <div class="muted">{{ exercise.pointId === 'read-coords' ? '填一个数' : '填你的答案（数值）' }}</div>
      </div>
      <div class="field">
        <input v-model="answer" type="text" inputmode="decimal" placeholder="输入答案" @keyup.enter="submit" />
        <button class="chip-btn" @click="submit">提交</button>
      </div>
      <button v-if="!hintShown" class="chip-btn ghost" style="margin-top: 8px" @click="hintShown = true">
        给我一点提示
      </button>
      <div v-if="hintShown" class="hint-box"><b>示例讲解：</b>{{ exercise.hint }}</div>
      <div v-if="feedback" class="feedback" :class="feedback.ok ? 'ok' : 'err'">{{ feedback.msg }}</div>
    </div>
  </div>
</template>