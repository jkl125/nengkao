<script setup lang="ts">
import { computed, ref } from 'vue'
import { useAccount } from '../composables/useAccount'
import { useWorkspace } from '../composables/useWorkspace'

const { status, loading, error, message, loadStatus, login, register, logout } = useAccount()
const { navigate } = useWorkspace()
const mode = ref<'login' | 'register'>('login')
const username = ref('')
const password = ref('')
const migrateGuest = ref(false)

const guestCounts = computed(() => status.value.data_counts)
const hasGuestData = computed(() => !status.value.authenticated && guestCounts.value.total > 0)

function switchMode(next: 'login' | 'register') {
  mode.value = next
  error.value = ''
  message.value = ''
  loadStatus()
}

async function submit() {
  if (!username.value.trim() || !password.value) {
    error.value = '请填写用户名和密码。'
    return
  }
  if (mode.value === 'register') {
    await register(username.value, password.value, migrateGuest.value)
  } else {
    await login(username.value, password.value, migrateGuest.value)
  }
}

async function doLogout() {
  await logout()
}
</script>

<template>
  <section class="card account-card">
    <div class="account-head">
      <h2 class="card-title">账号与跨设备同步 <span class="tag">可选</span></h2>
      <span v-if="status.authenticated" class="account-badge">已登录：{{ status.username }}</span>
      <span v-else class="account-badge guest">当前为访客</span>
    </div>

    <nav class="account-shortcuts" aria-label="学习入口">
      <button @click="navigate('records')">学习记录与专注统计</button>
      <button @click="navigate('map')">知识地图</button>
      <button @click="navigate('courses')">课程与考试</button>
      <button @click="navigate('practice')">练习与错题</button>
      <button @click="navigate('mock')">模拟考场</button>
      <button @click="navigate('focus')">专注</button>
    </nav>

    <template v-if="status.authenticated">
      <p class="muted account-text">
        账号已绑定个人数据；在另一浏览器登录同一账号即可恢复个人考试、材料、作答、错题、计划和助手历史。
        公共课程与已确认共享材料仍按现有规则可见。
      </p>
      <button class="chip-btn ghost" :disabled="loading" @click="doLogout">
        {{ loading ? '处理中…' : '退出登录' }}
      </button>
    </template>

    <template v-else>
      <p class="muted account-text">
        不注册也可以继续“先体验”。登录/注册后，可选择将当前访客的个人数据迁移到账号；
        目标账号已有个人数据时不会自动覆盖。
      </p>

      <div class="account-tabs">
        <button class="chip-btn mini" :class="{ active: mode === 'login' }" @click="switchMode('login')">登录</button>
        <button class="chip-btn ghost mini" :class="{ active: mode === 'register' }" @click="switchMode('register')">注册</button>
      </div>

      <form class="account-form" @submit.prevent="submit">
        <label>
          用户名
          <input v-model="username" autocomplete="username" maxlength="32" placeholder="3–32 位用户名" />
        </label>
        <label>
          密码
          <input
            v-model="password"
            type="password"
            :autocomplete="mode === 'register' ? 'new-password' : 'current-password'"
            maxlength="128"
            placeholder="至少 8 位"
          />
        </label>

        <label v-if="hasGuestData" class="account-migrate">
          <input v-model="migrateGuest" type="checkbox" />
          将当前访客数据迁移到账号
          <span class="muted">
            （{{ guestCounts.materials }} 份材料、{{ guestCounts.exams }} 个个人考试、{{ guestCounts.node_attempts + guestCounts.attempts }} 次作答、{{ guestCounts.assistant_messages }} 条助手记录）
          </span>
        </label>
        <div v-else-if="mode === 'register'" class="muted account-hint">
          当前访客暂无个人数据；注册后将使用新的个人空间。
        </div>

        <button class="primary-btn account-submit" type="submit" :disabled="loading">
          {{ loading ? '处理中…' : mode === 'login' ? '登录' : '注册并登录' }}
        </button>
      </form>

      <div v-if="error" class="feedback err">{{ error }}</div>
      <div v-if="message" class="feedback ok">{{ message }}</div>
      <p class="muted account-hint">
        密码不会以明文保存。退出登录不会删除学习记录。
      </p>
    </template>
  </section>
</template>

<style scoped>
.account-card { border-color: #c9d6ff; background: #fbfcff; }
.account-head { display: flex; justify-content: space-between; gap: 10px; align-items: center; flex-wrap: wrap; }
.account-badge { font-size: 11px; font-weight: 700; color: #0f7a55; background: var(--mastered-soft); border-radius: 999px; padding: 2px 9px; }
.account-badge.guest { color: var(--muted); background: #eef1f8; }
.account-text { font-size: 12px; line-height: 1.6; margin: 8px 0; }
.account-shortcuts { display: grid; grid-template-columns: repeat(auto-fit, minmax(140px, 1fr)); gap: 6px; margin: 10px 0 4px; }
.account-shortcuts button { border: 1px solid var(--line); background: #fff; border-radius: 9px; padding: 9px 10px; font-size: 12px; color: #3e5a4b; cursor: pointer; text-align: left; }
.account-shortcuts button:hover { border-color: #b8cbff; color: var(--brand); }
.account-tabs { display: flex; gap: 8px; margin: 8px 0; }
.account-tabs .active { color: #fff; background: var(--brand); }
.account-form { display: flex; flex-direction: column; gap: 8px; }
.account-form label { display: flex; flex-direction: column; gap: 4px; font-size: 12px; color: var(--muted); }
.account-form input:not([type='checkbox']) { padding: 9px 10px; border: 1px solid var(--line); border-radius: 9px; font-size: 13px; font-family: inherit; color: var(--ink); background: #fff; }
.account-migrate { flex-direction: row !important; align-items: flex-start; gap: 6px !important; color: var(--ink) !important; font-size: 12px; }
.account-migrate input { margin-top: 2px; }
.account-submit { width: auto; align-self: flex-start; padding: 9px 18px; }
.account-hint { font-size: 11px; margin-top: 6px; }
</style>