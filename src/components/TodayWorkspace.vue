<script setup lang="ts">
import { computed, onMounted, watch, ref } from 'vue'
import { useCourses } from '../composables/useCourses'
import { useMaterials } from '../composables/useMaterials'
import { useWorkspace } from '../composables/useWorkspace'
import { useFocus } from '../composables/useFocus'
import { openStudy } from '../logic/pointRoute'
import WhaleAvatar from './WhaleAvatar.vue'
import AppIcon from './AppIcon.vue'
const { selectedExam, examPlan } = useCourses()
const { materials } = useMaterials()
const { navigate, workspace } = useWorkspace()
const focus = useFocus()
const journeyError = ref('')
const tasks = computed(() => examPlan.value?.fitted || [])
const next = computed(() => tasks.value.find((t: any) => t.available))
const countdown = computed(() => focus.countdowns.value.find(e => selectedExam.value ? e.id === selectedExam.value.id : e.current) || null)
const activeFocus = computed(() => focus.current.value?.active || null)
const day = new Intl.DateTimeFormat('zh-CN', { month: 'long', day: 'numeric', weekday: 'long' }).format(new Date())
function openCompanion() { window.dispatchEvent(new Event('nengkao:companion-open')) }
function start(t: any) {
 if (!t.available) return
 journeyError.value = ''
 if (!t.materialId || !t.nodeId) { journeyError.value = '这项任务暂未关联知识点，请刷新今日计划后重试。'; return }
 openStudy({ examId: selectedExam.value?.id, materialId: t.materialId, nodeId: t.nodeId, pageNo: t.pageNo, tab: 'practice', source: 'today' })
}
function refresh() { void Promise.allSettled([focus.loadCountdowns(), focus.loadCurrent()]) }
onMounted(refresh)
watch(() => workspace.value, v => { if (v === 'today') refresh() })
</script>
<template>
 <div class="today-workspace">
  <header class="daily-heading"><div><h1>今天，先学一点。</h1><p>{{ day }}</p></div><button class="daily-friend" aria-label="和小考互动" @click="openCompanion"><WhaleAvatar mood="idle"/><span>小考陪你</span></button></header>
  <div class="daily-context tide-band"><AppIcon name="courses" :size="22"/><div><b>{{ countdown?.name || selectedExam?.name || '还没有选择考试' }}</b><span v-if="countdown?.status==='upcoming'">距离考试还有 <strong>{{ countdown.days }}</strong> 天</span><span v-else-if="countdown?.status==='today'">今天考试，按自己的节奏来</span><span v-else-if="countdown?.status==='ended'">本次考试已结束</span><span v-else>{{ countdown ? '考试日期尚未设置' : '先选择考试，安排这次要学的内容' }}</span></div><button class="text-action" @click="navigate('courses')">{{ selectedExam ? '调整' : '设置' }}<AppIcon name="chevron" :size="16"/></button></div>
  <div class="daily-layout">
   <section class="daily-plan">
    <div class="section-heading"><h2>今日安排</h2><span>{{ examPlan?.total || 0 }} / {{ examPlan?.budget || 0 }} 分钟<span class="estimate-label"> · 预计</span></span></div>
    <p v-if="journeyError" role="alert" class="feedback err">{{ journeyError }}</p>
    <template v-if="tasks.length">
     <button v-for="t in tasks" :key="t.key" class="daily-task" :class="{ 'next-task': next?.key===t.key }" :disabled="!t.available" @click="start(t)">
      <span class="task-check"><AppIcon :name="t.review?'records':'practice'" :size="20"/></span>
      <span class="daily-task-copy"><b>{{ t.pointName || t.title }}</b><span>{{ t.review ? '到期复习' : '专项练习' }}<span class="meta-dot">·</span>{{ t.minutes }} 分钟<span v-if="next?.key===t.key" class="task-next-label">从这里继续</span></span></span>
      <span class="daily-task-action">{{ next?.key===t.key ? '开始' : '练习' }}<AppIcon name="chevron" :size="18"/></span>
     </button>
    </template>
    <div v-else class="daily-empty"><AppIcon name="materials" :size="36"/><h3>从一份自己的资料开始</h3><p>导入讲义，把它纳入当前考试，今日计划就会出现在这里。</p><button class="primary-btn" @click="navigate('materials')">导入第一份资料</button><button class="text-action" @click="navigate('courses')">选择或创建考试</button></div>
    <details v-if="examPlan?.deferred?.length" class="today-deferred"><summary>查看另外 {{ examPlan.deferred.length }} 项顺延安排</summary><p v-for="t in examPlan.deferred" :key="t.key">{{ t.pointName || t.title }}：{{ t.reason }}</p></details>
   </section>
   <aside class="daily-aside">
    <section class="daily-focus recessed-block"><div class="daily-focus-copy"><AppIcon name="focus" :size="24"/><h2>{{ activeFocus ? '接着专注' : '留一段专注时间' }}</h2><p>{{ activeFocus ? (activeFocus.task_title || '本次专注') + (activeFocus.status==='paused'?' · 已暂停':' · 进行中') : '选一个小目标，一次只做一件事。' }}</p></div><button class="primary-btn" @click="navigate('focus')">{{ activeFocus ? '继续专注' : '专注一下' }}<AppIcon name="play" :size="18"/></button></section>
    <section class="daily-tools"><h2>学习工具</h2><div class="tool-grid"><button @click="navigate('materials')"><AppIcon name="materials" :size="23"/><b>我的资料</b><span>{{ materials.length }} 份</span></button><button @click="navigate('map')"><AppIcon name="map" :size="23"/><b>知识地图</b><span>找到下一站</span></button><button @click="navigate('practice')"><AppIcon name="practice" :size="23"/><b>练习与错题</b><span>把问题学明白</span></button><button @click="navigate('mock')"><AppIcon name="mock" :size="23"/><b>模拟考试</b><span>准备好再开始</span></button></div><button class="daily-records" @click="navigate('records')"><AppIcon name="records" :size="20"/><span>学习记录与专注统计</span><AppIcon name="chevron" :size="18"/></button></section>
   </aside>
  </div>
 </div>
</template>
