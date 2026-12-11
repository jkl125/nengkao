<script setup lang="ts">
import { computed, ref } from 'vue'
import { useNengkao } from '../composables/useNengkao'
import { DIAGNOSTIC } from '../data/catalog'
import { judgeSlope } from '../logic/slopeJudge'

const { state, submitSlope, submitIntercept, submitInterceptIsolated, saveError } = useNengkao()

const slopeLogs = computed(() => state.logs.filter((l) => l.step === 'slope'))
const slopeDone = computed(() => slopeLogs.value.length > 0)
const lastSlope = computed(() => slopeLogs.value[slopeLogs.value.length - 1])
const slopeCorrect = computed(() => Boolean(lastSlope.value?.correct))

const interceptLogs = computed(() =>
  state.logs.filter((l) => l.step === 'intercept' || l.step === 'intercept_isolated')
)
const interceptDone = computed(() => interceptLogs.value.length > 0)
const lastIntercept = computed(() => interceptLogs.value[interceptLogs.value.length - 1])
const isolatedDone = computed(() => state.logs.some((l) => l.step === 'intercept_isolated'))

const selectedExpr = ref('')
const customExpr = ref('')
const localError = ref('')
const slopeHint = ref(false)
const slopeUsedHint = ref(false)

const interceptInput = ref('')
const interceptHint = ref(false)
const interceptUsedHint = ref(false)

const showIsolated = ref(false)
const isolatedInput = ref('')
const isolatedHint = ref(false)
const isolatedUsedHint = ref(false)

function revealSlopeHint() {
  slopeHint.value = true
  slopeUsedHint.value = true
}

async function submitSlopeStep() {
  const expr = customExpr.value.trim() || selectedExpr.value
  if (!expr) {
    localError.value = '请选择一个算式，或自己填写。'
    return
  }
  if (judgeSlope(expr).verdict === 'unparsable') {
    localError.value = '没能识别算式，请按 (7-3)/(3-1) 的格式填写。'
    return
  }
  localError.value = ''
  await submitSlope(expr, slopeUsedHint.value)
}

async function submitInterceptStep() {
  if (interceptInput.value.trim() === '') return
  await submitIntercept(Number(interceptInput.value), interceptUsedHint.value)
  if (!saveError.value) interceptInput.value = ''
}

async function submitIsolatedStep() {
  if (isolatedInput.value.trim() === '') return
  await submitInterceptIsolated(Number(isolatedInput.value), isolatedUsedHint.value)
  if (!saveError.value) isolatedInput.value = ''
}

const slopeBadge = computed(() => {
  if (!lastSlope.value) return null
  return lastSlope.value.correct ? 'ok' : 'err'
})
</script>

<template>
  <section class="card">
    <h2 class="card-title">诊断题 <span class="tag">两步作答</span></h2>
    <p class="muted" style="margin-top: -4px">{{ DIAGNOSTIC.stem }}</p>

    <!-- 第一步：斜率 -->
    <div class="step" style="border-top: none; padding-top: 6px">
      <div class="step-head">
        <span class="step-index">1</span>
        <span class="step-title">先求斜率 k</span>
      </div>

      <template v-if="!slopeDone">
        <div class="option-list">
          <button
            v-for="opt in DIAGNOSTIC.slopeOptions"
            :key="opt.expr"
            class="option"
            :class="{ selected: selectedExpr === opt.expr }"
            @click="selectedExpr = opt.expr; customExpr = ''"
          >
            <span class="opt-mark">{{ selectedExpr === opt.expr ? '✓' : '' }}</span>
            <span style="flex: 1">
              <span>k = {{ opt.expr }}</span>
              <span class="opt-note">（{{ opt.note }}）</span>
            </span>
          </button>
        </div>
        <div class="field">
          <input
            v-model="customExpr"
            placeholder="或自己填写算式，例如 (7-3)/(3-1)"
            @input="selectedExpr = ''"
            @keyup.enter="submitSlopeStep"
          />
        </div>
        <button class="chip-btn ghost" style="margin-top: 10px" @click="revealSlopeHint">
          给我一点提示
        </button>
        <div v-if="slopeHint" class="hint-box">
          <b>示例讲解：</b>k = (y₂ - y₁) / (x₂ - x₁) = (7 - 3) / (3 - 1)。分子、分母要用一致的取点顺序；两者同时反向（如 (3-7)/(1-3)）也算对。
        </div>
        <div v-if="localError" class="feedback err">{{ localError }}</div>
        <button class="primary-btn" style="margin-top: 12px" @click="submitSlopeStep">提交斜率</button>
      </template>

      <template v-else>
        <div class="feedback" :class="slopeBadge === 'ok' ? 'ok' : 'err'">
          <div v-if="slopeCorrect">✓ 斜率正确：k = 2（{{ lastSlope?.summary }}）</div>
          <div v-else>
            ✗ 斜率算式有问题：{{ lastSlope?.summary }}
            <div v-if="state.nodes.slope.errorPattern" style="margin-top: 4px">
              错因：{{ state.nodes.slope.errorPattern }}
            </div>
          </div>
        </div>
      </template>
    </div>

    <!-- 第二步：截距（斜率正确时） -->
    <div v-if="slopeDone && slopeCorrect" class="step">
      <div class="step-head">
        <span class="step-index">2</span>
        <span class="step-title">再求截距 b</span>
      </div>

      <template v-if="!interceptDone">
        <p class="muted" style="margin: 0 0 8px">
          已知 k = 2、直线经过 (1, 3)，求解析式 y = 2x + b 中的截距 b。
        </p>
        <div class="field">
          <input v-model="interceptInput" type="text" inputmode="decimal" placeholder="输入 b 的值" @keyup.enter="submitInterceptStep" />
          <button class="chip-btn" @click="submitInterceptStep">提交</button>
        </div>
        <button class="chip-btn ghost" style="margin-top: 8px" @click="interceptHint = true; interceptUsedHint = true">
          给我一点提示
        </button>
        <div v-if="interceptHint" class="hint-box"><b>示例讲解：</b>b = y - k·x = 3 - 2×1 = 1（先乘后减）。</div>
      </template>

      <template v-else>
        <div class="feedback" :class="lastIntercept?.correct ? 'ok' : 'err'">
          <span v-if="lastIntercept?.correct">✓ 截距正确：b = 1，解析式为 y = 2x + 1。</span>
          <span v-else>✗ 截距算错了。{{ lastIntercept?.summary }}</span>
        </div>
      </template>
    </div>

    <!-- 斜率错误时：截距暂标未测 + 单独测截距 -->
    <div v-if="slopeDone && !slopeCorrect" class="step">
      <div class="step-head">
        <span class="step-index">2</span>
        <span class="step-title">截距（暂标为未测）</span>
      </div>
      <div class="feedback warn">
        斜率还没算对，截距先记为「未测」——不拿错误的斜率去判断你后一步的掌握情况。
      </div>

      <template v-if="!isolatedDone">
        <button
          v-if="!showIsolated"
          class="chip-btn"
          style="margin-top: 12px"
          @click="showIsolated = true"
        >
          单独测截距（已知正确斜率 k = 2）
        </button>
        <div v-else>
          <p class="muted" style="margin: 12px 0 8px">
            这里直接告诉你正确斜率：k = 2。直线经过 (1, 3)，求截距 b。
          </p>
          <div class="field">
            <input v-model="isolatedInput" type="text" inputmode="decimal" placeholder="输入 b 的值" @keyup.enter="submitIsolatedStep" />
            <button class="chip-btn" @click="submitIsolatedStep">提交</button>
          </div>
          <button class="chip-btn ghost" style="margin-top: 8px" @click="isolatedHint = true; isolatedUsedHint = true">
            给我一点提示
          </button>
          <div v-if="isolatedHint" class="hint-box"><b>示例讲解：</b>b = y - k·x = 3 - 2×1 = 1。</div>
        </div>
      </template>

      <template v-else>
        <div class="feedback" :class="lastIntercept?.correct ? 'ok' : 'err'" style="margin-top: 12px">
          <span v-if="lastIntercept?.correct">✓ 单独测截距正确：b = 1。截距节点已单独判定。</span>
          <span v-else>✗ 单独测截距仍算错，b 应为 1。</span>
        </div>
      </template>
    </div>
  </section>
</template>