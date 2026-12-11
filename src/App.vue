<script setup lang="ts">
import {computed,onMounted,onBeforeUnmount,ref} from 'vue'
import AccountPanel from './components/AccountPanel.vue'
import MaterialExamPanel from './components/MaterialExamPanel.vue'
import CourseExamPanel from './components/CourseExamPanel.vue'
import MistakePanel from './components/MistakePanel.vue'
import SimulationPanel from './components/SimulationPanel.vue'
import KnowledgeExplorer from './components/KnowledgeExplorer.vue'
import StudyPointPage from './components/StudyPointPage.vue'
import TodayWorkspace from './components/TodayWorkspace.vue'
import LearningRecords from './components/LearningRecords.vue'
import StudyCompanion from './components/StudyCompanion.vue'
import FocusWorkspace from './components/FocusWorkspace.vue'
import AppIcon from './components/AppIcon.vue'
import WhaleAvatar from './components/WhaleAvatar.vue'
import OceanCompanion from './components/OceanCompanion.vue'
import {useWorkspace} from './composables/useWorkspace'
import {useCourses} from './composables/useCourses'
import {useAccount} from './composables/useAccount'
import {useMaterials} from './composables/useMaterials'
import {useSimulation} from './composables/useSimulation'
import {useLearning} from './composables/useLearning'
import {resolvePlacement} from './logic/companionPlacement'
const {workspace,navigate}=useWorkspace();const {selectedExam,loadAll,loadExamPlan}=useCourses();const {status}=useAccount();const {state}=useMaterials();const {current,submitting}=useSimulation();const {companion:companionState,loadCompanion}=useLearning()
const placement=computed(()=>resolvePlacement(companionState.value))
const companionHidden=computed(()=>placement.value==='hidden'||!!companionState.value?.hidden)
const simFocused=computed(()=>current.value?.status==='draft'||submitting.value)
const practiceTab=ref('practice')
const desktopLinks=[{id:'today',label:'今日',icon:'today'},{id:'records',label:'记录',icon:'records'},{id:'focus',label:'专注',icon:'focus'},{id:'map',label:'知识地图',icon:'map'},{id:'materials',label:'资料',icon:'materials'},{id:'courses',label:'课程与考试',icon:'courses'},{id:'practice',label:'练习',icon:'practice'},{id:'mock',label:'模拟',icon:'mock'},{id:'companion',label:'小考陪你',icon:'companion'}] as const
const mobileLinks=[{id:'today',label:'今日',icon:'today'},{id:'materials',label:'资料',icon:'materials'},{id:'focus',label:'专注',icon:'focus'},{id:'practice',label:'复习',icon:'practice'},{id:'account',label:'我的',icon:'account'}] as const
const title=computed(()=>workspace.value==='account'?'我的账号':workspace.value==='study'?'知识点学习':desktopLinks.find(x=>x.id===workspace.value)?.label||'今日')
function openCompanion(){if(placement.value==='global'&&!companionHidden.value)window.dispatchEvent(new Event('nengkao:companion-open'));else navigate('companion')}
function refresh(){void loadExamPlan()}
onMounted(()=>{void loadAll();if(!companionState.value)void loadCompanion();window.addEventListener('nengkao:data-changed',refresh);window.addEventListener('nengkao:practice-tab',onPracticeTab)})
onBeforeUnmount(()=>{window.removeEventListener('nengkao:data-changed',refresh);window.removeEventListener('nengkao:practice-tab',onPracticeTab)})
function onPracticeTab(e:Event){const detail=(e as CustomEvent).detail;if(detail==='practice'||detail==='mistakes')practiceTab.value=detail}
</script>
<template>
<div class="product-shell">
 <aside class="product-sidebar"><a href="#/today" class="brand"><span class="brand-symbol">考</span><b>能考</b></a><p class="brand-subtitle">让每一步复习都有方向</p><nav aria-label="主导航"><button v-for="l in desktopLinks" :key="l.id" :class="{active:workspace===l.id}" :aria-current="workspace===l.id?'page':undefined" @click="navigate(l.id)"><span class="nav-icon"><AppIcon :name="l.icon" /></span>{{l.label}}</button></nav><div class="sidebar-bottom"><span class="online-dot"></span>你的学习空间<button @click="navigate('account')">账号与设置</button></div></aside>
 <div class="product-main"><header class="product-topbar"><div class="mobile-brand">能考</div><span class="topbar-location">我的学习空间 <span>/</span> {{title}}</span><button v-if="workspace!=='companion'&&(placement!=='global'||companionHidden)" class="mobile-companion-entry" aria-label="和小考互动" @click="openCompanion"><WhaleAvatar mood="idle"/><span>小考</span></button><button class="account-entry" @click="navigate('account')"><span class="avatar">{{(status.username||'访').slice(0,1)}}</span><span class="account-name">{{status.username||'访客学习'}}</span></button></header><main class="workspace-main" :data-workspace="workspace">
  <OceanCompanion v-if="workspace==='companion'" :focused="simFocused" />
  <StudyPointPage v-if="workspace==='study'" />
  <div v-show="workspace==='today'"><TodayWorkspace /></div>
  <div v-show="workspace==='map'" class="page-workspace"><KnowledgeExplorer /></div>
  <div v-show="workspace==='records'" class="page-workspace"><LearningRecords /></div>
  <div v-show="workspace==='focus'" class="page-workspace"><FocusWorkspace /></div>
  <div v-show="workspace==='materials'||workspace==='practice'" class="page-workspace"><div class="page-heading"><div><h1>{{workspace==='practice'?'练习，把问题学明白':'我的资料'}}</h1><p>{{workspace==='practice'?(state?.material.filename||'先选择一份资料，再挑一个想练的考点。'):'把课件和讲义放在这里，原文、考点与共享范围都能找到。'}}</p></div><div v-if="workspace==='practice'" class="workspace-tabs"><button :class="{active:practiceTab==='practice'}" @click="practiceTab='practice'">专项练习</button><button :class="{active:practiceTab==='mistakes'}" @click="practiceTab='mistakes'">错题回顾</button></div></div><div v-show="workspace==='materials'||practiceTab==='practice'"><MaterialExamPanel :workspace="workspace==='practice'?'practice':'materials'" /></div><MistakePanel v-if="workspace==='practice'&&practiceTab==='mistakes'" /></div>
  <div v-show="workspace==='courses'" class="page-workspace"><div class="page-heading"><div><h1>课程与考试</h1><p>共享的是课程资料，每个人的作答与复习节奏仍然独立。</p></div></div><CourseExamPanel /></div>
  <div v-show="workspace==='mock'" class="page-workspace"><div class="page-heading"><div><h1>模拟考场</h1><p>先把题目准备好，再给自己一段专注的时间。</p></div></div><SimulationPanel /></div>
  <div v-if="workspace==='account'" class="page-workspace account-workspace"><div class="page-heading"><div><h1>我的账号</h1><p>登录后，在不同设备继续同一份学习记录。</p></div></div><AccountPanel /><section class="account-footnote"><h3>你的空间，你做主</h3><p>资料默认仅本人可见。小考可以拖动、收起或安静陪伴；模拟考试中会自动保持安静。</p><p>当前考试：{{selectedExam?.name||'尚未选择'}}</p><button class="chip-btn" @click="navigate('companion')">去小考的海</button></section></div>
 </main></div>
 <nav class="mobile-nav" aria-label="手机主导航"><button v-for="l in mobileLinks" :key="l.id" :class="{active:workspace===l.id}" @click="navigate(l.id)"><span class="nav-icon"><AppIcon :name="l.icon" /></span>{{l.label}}</button></nav>
 <StudyCompanion v-if="workspace!=='companion'" :placement="placement" :focused="simFocused" :account="status.username||''" :edge="workspace==='courses'||workspace==='account'?'left':'right'" />
</div>
</template>
