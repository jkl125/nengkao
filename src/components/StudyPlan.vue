<script setup lang="ts">
import { useNengkao } from '../composables/useNengkao'

const { state, plan, recommendation, setBudget } = useNengkao()
</script>

<template>
  <section class="card">
    <h2 class="card-title">今天的复习任务 <span class="tag">周五数学测验</span></h2>

    <div class="budget-switch">
      <button :class="{ active: state.budget === 15 }" @click="setBudget(15)">15 分钟</button>
      <button :class="{ active: state.budget === 10 }" @click="setBudget(10)">10 分钟</button>
    </div>

    <div class="rec-banner" style="margin-top: 14px">推荐原因：{{ recommendation }}</div>

    <template v-if="plan.fitted.length > 0">
      <div v-for="t in plan.fitted" :key="t.key" class="task-item">
        <div class="task-time">{{ t.minutes }}′</div>
        <div class="task-body">
          <div class="task-name">{{ t.title }}</div>
          <div class="task-meta">对应知识点：{{ t.pointName }}</div>
          <div class="task-basis">推荐依据：{{ t.basis }}</div>
        </div>
      </div>
    </template>
    <div v-else class="muted" style="padding: 8px 0">当前预算下没有可安排的任务，请先完成上方诊断题。</div>

    <div class="plan-total">
      <span>任务总时长</span>
      <span>{{ plan.total }} / {{ plan.budget }} 分钟</span>
    </div>

    <template v-if="plan.deferred.length > 0">
      <h4 class="mini-head">被顺延的任务（{{ plan.deferred.length }}）</h4>
      <div class="defer-list">
        <div v-for="d in plan.deferred" :key="d.key" class="defer-item">
          <div class="defer-title">↷ {{ d.title }}（{{ d.pointName }}）</div>
          <div class="defer-reason">顺延原因：{{ d.reason }}</div>
        </div>
      </div>
    </template>

    <template v-if="plan.exempted.length > 0">
      <h4 class="mini-head">免修（已独立做对）</h4>
      <div v-for="e in plan.exempted" :key="e.pointName" class="defer-item">
        <div class="defer-title">✓ {{ e.pointName }}</div>
        <div class="defer-reason">{{ e.reason }}</div>
      </div>
    </template>
  </section>
</template>