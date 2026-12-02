<script setup lang="ts">
import { ref } from 'vue'
import type { AccountSession, LobbyView } from '../api'

defineProps<{
  account: AccountSession | null
  lobby: LobbyView | null
  busy: boolean
  error: string
}>()
const emit = defineEmits<{
  authenticate: [username: string, password: string, register: boolean]
  logout: []
  enter: [number: number, password: string, playerCount: number, aiCount: number]
  leave: [number: number]
  ready: [number: number, ready: boolean]
  resume: [number: number]
}>()
const register = ref(false)
const username = ref('')
const password = ref('')
const roomPasswords = ref<Record<number, string>>({})
const playerCounts = ref<Record<number, number>>({ 1: 2, 2: 2, 3: 2 })
const aiCounts = ref<Record<number, number>>({ 1: 0, 2: 0, 3: 0 })
</script>

<template>
  <main class="lobby-screen">
    <section v-if="!account" class="setup-card lobby-login">
      <span class="eyebrow">历史巨轮 · 朋友联机</span>
      <h1>{{ register ? '注册账号' : '登录账号' }}</h1>
      <p>首次使用请注册，已有账号直接登录。</p>
      <form @submit.prevent="emit('authenticate', username, password, register)">
        <label>用户名<input v-model.trim="username" autocomplete="username" minlength="2" maxlength="24" required /></label>
        <label>密码<input v-model="password" type="password" :autocomplete="register ? 'new-password' : 'current-password'" minlength="8" maxlength="128" required /></label>
        <button class="primary" type="submit" :disabled="busy">{{ register ? '注册并进入大厅' : '登录大厅' }}</button>
      </form>
      <button type="button" class="lobby-text-button" @click="register = !register">
        {{ register ? '已有账号？登录' : '第一次来？注册' }}
      </button>
      <a class="lobby-local-link" href="?local=1">进入本机热座／本地测试</a>
      <a class="lobby-local-link" href="?replay=1">载入对局回放</a>
      <p v-if="error" class="error-message">{{ error }}</p>
    </section>
    <template v-else>
      <header class="lobby-heading">
        <div><span class="eyebrow">历史巨轮 · 朋友联机</span><h1>大厅</h1></div>
        <div>你好，<strong>{{ account.username }}</strong><a class="lobby-local-link" href="?local=1">本机热座</a><a class="lobby-local-link" href="?replay=1">对局回放</a><button type="button" @click="emit('logout')">退出登录</button></div>
      </header>
      <p v-if="error" class="error-message">{{ error }}</p>
      <section class="setup-card lobby-online">
        <h2>在线玩家 {{ lobby?.online.length ?? 0 }}/10</h2>
        <span v-for="person in lobby?.online ?? []" :key="person.id" class="lobby-person">{{ person.username }}</span>
      </section>
      <div class="lobby-rooms">
        <section v-for="room in lobby?.rooms ?? []" :key="room.number" class="setup-card lobby-room">
          <h2>房间 {{ room.number }}</h2>
          <p>
            {{ room.status === 'empty' ? '空闲' : room.status === 'waiting' ? '等待准备' : room.status === 'countdown' ? '即将开始' : room.status === 'finished' ? '对局已结束' : '游戏进行中' }}
            <template v-if="room.status !== 'empty'"> · {{ room.members.length }}/{{ room.player_count - room.ai_count }} 真人 · {{ room.ai_count }} AI</template>
          </p>
          <div v-if="room.members.length" class="lobby-members">
            <span v-for="member in room.members" :key="member.user_id">
              {{ member.username }}{{ member.user_id === room.host_id ? '（房主）' : '' }} · {{ member.ready ? '已准备' : '未准备' }}
            </span>
          </div>
          <template v-if="room.members.some(member => member.user_id === account?.user_id)">
            <button v-if="room.status === 'running' || room.status === 'finished'" type="button" @click="emit('resume', room.number)">{{ room.status === 'finished' ? '查看终局' : '进入对局' }}</button>
            <p v-if="room.status === 'countdown'">全员已准备，{{ Math.max(0, Math.ceil((room.countdown_until ?? 0) - Date.now() / 1000)) }} 秒后随机分配座次。</p>
            <button v-if="room.status === 'waiting' || room.status === 'countdown'" type="button" :disabled="busy"
              @click="emit('ready', room.number, !room.members.find(member => member.user_id === account?.user_id)?.ready)">
              {{ room.members.find(member => member.user_id === account?.user_id)?.ready ? '取消准备' : '准备' }}
            </button>
            <button type="button" :disabled="busy" @click="emit('leave', room.number)">{{ room.status === 'running' ? '退出房间并解散对局' : '退出房间' }}</button>
          </template>
          <template v-else-if="room.status === 'empty' || room.status === 'waiting'">
            <label>房间密码<input v-model="roomPasswords[room.number]" type="password" autocomplete="off" minlength="4" /></label>
            <template v-if="room.status === 'empty'">
              <label>总人数<select v-model.number="playerCounts[room.number]" @change="aiCounts[room.number] = Math.min(aiCounts[room.number], playerCounts[room.number] - 1)"><option :value="2">2</option><option :value="3">3</option><option :value="4">4</option></select></label>
              <label>AI 数量<select v-model.number="aiCounts[room.number]"><option v-for="count in playerCounts[room.number]" :key="count - 1" :value="count - 1">{{ count - 1 }}</option></select></label>
            </template>
            <button type="button" :disabled="busy || !roomPasswords[room.number] || room.members.length >= room.player_count - room.ai_count"
              @click="emit('enter', room.number, roomPasswords[room.number], playerCounts[room.number], aiCounts[room.number])">
              {{ room.status === 'empty' ? '创建房间' : '加入房间' }}
            </button>
          </template>
        </section>
      </div>
    </template>
  </main>
</template>
