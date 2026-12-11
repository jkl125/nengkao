<script setup lang="ts">
import { computed, ref } from 'vue'
import { useLearningEncouragement } from '../composables/useLearningEncouragement'

const props = defineProps<{
  kind: 'welcome' | 'correct' | 'incorrect' | 'hint' | 'explain' | 'deferred' | 'exam' | 'error'
}>()
const { encouragementEnabled } = useLearningEncouragement()
const welcomeIndex = ref(0)
const welcomeMessages = [
  '不用一下子学完。先弄懂一个小问题，也是在往前走。',
  '卡住时可以看提示、回原文。愿意提问，也是认真学习的一部分。',
  '今天时间少，可以先做一点，再按自己的节奏调整复习计划。'
]
const messages = {
  correct: '这道题答对了。可以回想一下刚才用到的方法，再决定是否换一道题。',
  incorrect: '这次没答对，不代表你学不会。先看看是哪一步和原文不同，不用急着换下一题。',
  hint: '需要提示很正常。先借一个思路，再试着自己往下走；暂时没想通，也可以回原文看看。',
  explain: '不用一开始就讲得完整。先说出你理解的部分，再慢慢补上遗漏。',
  deferred: '任务顺延是按时间预算做出的安排，不是你落后了。按今天的时间来就好，剩下的可以调整计划。',
  exam: '这份结果只是这次练习的记录，不是对你的评价。可以先选一道最想弄懂的题。',
  error: '先不用着急。看看操作提示，再决定重试或稍后回来。'
}
const message = computed(() => props.kind === 'welcome'
  ? welcomeMessages[welcomeIndex.value]
  : messages[props.kind])
</script>

<template>
  <aside v-if="encouragementEnabled" class="learning-encouragement" :data-kind="kind" aria-label="学习鼓励">
    <span class="encouragement-mark" aria-hidden="true">✦</span>
    <div class="encouragement-copy">
      <b v-if="kind === 'welcome'">按自己的节奏来</b>
      <span>{{ message }}</span>
    </div>
    <button
      v-if="kind === 'welcome'"
      class="encouragement-refresh"
      @click="welcomeIndex = (welcomeIndex + 1) % welcomeMessages.length"
    >换一句鼓励</button>
  </aside>
</template>

<style scoped>
.learning-encouragement { display: flex; align-items: flex-start; gap: 8px; padding: 10px 12px; margin: 10px 0; border: 1px solid #bbd9d0; border-radius: 10px; background: #f2f8f5; color: #2c5045; font-size: 12px; line-height: 1.7; text-align: left; overflow-wrap: anywhere; }
.encouragement-mark { flex: 0 0 auto; color: #39745f; }
.encouragement-copy { display: flex; flex: 1; flex-wrap: wrap; gap: 2px 8px; min-width: 0; }
.encouragement-copy b { font-weight: 700; }
.encouragement-refresh { flex: 0 0 auto; border: 1px solid #a8cabe; border-radius: 6px; padding: 3px 7px; color: #315b4e; background: #fff; font: inherit; cursor: pointer; min-height: 30px; }
.encouragement-refresh:hover { background: #e5f1ea; }
.encouragement-refresh:focus-visible { outline: 2px solid #39745f; outline-offset: 2px; }
@media (max-width: 480px) { .learning-encouragement { flex-wrap: wrap; } .encouragement-refresh { margin-left: 20px; } }
</style>
