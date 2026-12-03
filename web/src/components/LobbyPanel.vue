<script setup lang="ts">
import { ref, watch } from 'vue'
import type { AccountSession, LobbyView, ModelCatalog } from '../api'
import ModelFolder from './ModelFolder.vue'
import SeatButtons from './SeatButtons.vue'

const props = defineProps<{
  account: AccountSession | null
  lobby: LobbyView | null
  busy: boolean
  error: string
  catalog: ModelCatalog | null
  catalogError: string
}>()
const emit = defineEmits<{
  authenticate: [username: string, password: string, register: boolean]
  logout: []
  enter: [number: number, password: string, playerCount: number, aiSeats: string[]]
  refreshModels: []
  leave: [number: number]
  ready: [number: number, ready: boolean]
  resume: [number: number]
}>()
const register = ref(false)
const username = ref('')
const password = ref('')
const roomPasswords = ref<Record<number, string>>({})
const playerCounts = ref<Record<number, number>>({ 1: 2, 2: 2, 3: 2 })
const aiSeats = ref<Record<number, string[]>>({ 1: [], 2: [], 3: [] })
function setAiCount(room: number, count: number) {
  aiSeats.value[room] = Array.from({ length: count }, (_, i) => aiSeats.value[room][i] ?? 'random')
}
function setCount(room: number, count: number) {
  playerCounts.value[room] = count
  setAiCount(room, Math.min(aiSeats.value[room].length, count - 1))
  if (count !== 2) aiSeats.value[room] = aiSeats.value[room].map(key => key.startsWith('model') ? 'random' : key)
}
watch(() => props.catalog, next => {
  if (!next) return
  for (const [room, keys] of Object.entries(aiSeats.value)) {
    aiSeats.value[Number(room)] = keys.map(key => key.startsWith('model') && !next.models.some(m => m.id === key)
      ? 'random' : key)
  }
})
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
      <ModelFolder :catalog="catalog" :error="catalogError" @refresh="emit('refreshModels')" />
      <div class="lobby-rooms">
        <section v-for="room in lobby?.rooms ?? []" :key="room.number" class="setup-card lobby-room">
          <h2>房间 {{ room.number }}</h2>
          <p>
            {{ room.status === 'empty' ? '空闲' : room.status === 'waiting' ? '等待准备' : room.status === 'countdown' ? '即将开始' : room.status === 'finished' ? '对局已结束' : '游戏进行中' }}
            <template v-if="room.status !== 'empty'"> · {{ room.members.length }}/{{ room.player_count - room.ai_count }} 真人 · {{ room.ai_count }} AI</template>
            <span v-if="room.ai_names?.length">（{{ room.ai_names.join('、') }}）</span>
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
              <fieldset class="seat-buttons"><legend>总人数</legend>
                <button v-for="count in [2, 3, 4]" :key="count" type="button" :aria-pressed="playerCounts[room.number] === count"
                  @click="setCount(room.number, count)">{{ count }} 人</button>
              </fieldset>
              <fieldset class="seat-buttons"><legend>AI 数量</legend>
                <button v-for="n in playerCounts[room.number]" :key="n" type="button" :aria-pressed="aiSeats[room.number].length === n - 1"
                  @click="setAiCount(room.number, n - 1)">{{ n - 1 }}</button>
              </fieldset>
              <SeatButtons v-for="(_, index) in aiSeats[room.number]" :key="index" v-model="aiSeats[room.number][index]"
                :label="`AI ${index + 1}`" :count="playerCounts[room.number]" :catalog="catalog" />
            </template>
            <button type="button" :disabled="busy || !roomPasswords[room.number] || room.members.length >= room.player_count - room.ai_count"
              @click="emit('enter', room.number, roomPasswords[room.number], playerCounts[room.number], aiSeats[room.number])">
              {{ room.status === 'empty' ? '创建房间' : '加入房间' }}
            </button>
          </template>
        </section>
      </div>
    </template>
  </main>
</template>
