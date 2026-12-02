<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import CivilRow from './components/CivilRow.vue'
import CivilCatalogDialog from './components/CivilCatalogDialog.vue'
import PlayerHand from './components/PlayerHand.vue'
import PlayerPanel from './components/PlayerPanel.vue'
import type { CivilCardCatalog, LegalAction, Observation } from './types'

interface PositionSummary {
  id: string
  seed: number
  action_count: number
  phase: string
  labeled: boolean
  source_position_id: string | null
  review_only?: boolean
  title?: string
}
interface PositionDetail {
  id: string
  seat: number
  observation: Observation
  legal_actions: LegalAction[]
  review?: { verdict: string; notes: string } | null
  review_metadata?: { title: string; own_turn: number; preparation: { action: string; reason: string }[] } | null
}

const positions = ref<PositionSummary[]>([])
const reviewMode = computed(() => positions.value.some(item => item.review_only))
const reviewVerdict = ref('unsure')
const reviewNotes = ref('')
const reviewSaved = ref('')
const position = ref<PositionDetail | null>(null)
const mode = ref<'positions' | 'opening'>('positions')
const openingSeed = ref(5000000)
const openingFinished = ref(false)
const civilCatalogDialog = ref<InstanceType<typeof CivilCatalogDialog> | null>(null)
const chosenIndex = ref<number | null>(null)
const busy = ref(false)
const error = ref('')
const filter = ref('')
const current = computed(() => position.value?.observation.players.find(
  player => player.player_id === position.value?.seat,
))
const others = computed(() => position.value?.observation.players.filter(
  player => player.player_id !== position.value?.seat,
) ?? [])
const remaining = computed(() => positions.value.filter(item => !item.labeled))
const orderedPositions = computed(() => [...positions.value].sort(
  (first, second) => first.seed - second.seed || first.action_count - second.action_count
    || first.id.localeCompare(second.id),
))
const selectedPositionLabeled = computed(() => mode.value === 'positions'
  && positions.value.some(item => item.id === position.value?.id && item.labeled))
const visibleActions = computed(() => position.value?.legal_actions.map((action, index) => ({ action, index }))
  .filter(item => actionLabel(item.action).toLowerCase().includes(filter.value.toLowerCase())
    || JSON.stringify(item.action).toLowerCase().includes(filter.value.toLowerCase())) ?? [])
const selectedAction = computed(() => chosenIndex.value === null
  ? null : position.value?.legal_actions[chosenIndex.value] ?? null)

function cardName(cardId: string): string {
  const observation = position.value?.observation
  const player = current.value
  if (!observation || !player) return cardId
  const technology = player.technologies[cardId]
  if (technology) return technology.name_zh || technology.name_en || cardId
  const cards = [
    ...observation.civil_row,
    ...player.civil_hand,
    ...(player.military_hand ?? []),
    player.leader,
    player.unfinished_wonder,
    ...player.completed_wonders,
  ]
  const card = cards.find(item => item && (
    ('card_id' in item && item.card_id === cardId)
    || ('instance_id' in item && item.instance_id === cardId)
  ))
  return card?.name_zh || card?.name_en || cardId
}

function actionLabel(action: LegalAction): string {
  const value = action as unknown as Record<string, unknown>
  const names: Record<string, string> = {
    take_card: '拿牌', end_turn: '结束回合', skip_political_action: '跳过政治行动',
    increase_population: '增加人口', build: '建造', upgrade: '升级', destroy: '拆除',
    develop_technology: '研发科技', change_government: '更换政体', play_leader: '打出领袖',
    build_wonder: '建造奇观', declare_aggression: '发动侵略', declare_war: '宣战',
    defend_aggression: '防御侵略', concede_aggression: '放弃防御',
    prepare_event: '准备事件', play_tactic: '打出阵型', offer_pact: '提出条约',
  }
  const details: string[] = []
  if (typeof value.slot === 'number') {
    const card = position.value?.observation.civil_row[value.slot]
    details.push(`${value.slot + 1}号位 ${card?.name_zh || card?.name_en || ''}`)
  }
  for (const key of ['card_id', 'source_id', 'target_id', 'technology_id', 'leader_id', 'wonder_id', 'instance_id', 'target_player_id']) {
    const item = value[key]
    if (typeof item === 'string') details.push(cardName(item))
    if (typeof item === 'number') details.push(`玩家 ${item + 1}`)
  }
  return `${names[action.type] ?? action.type}${details.length ? ' · ' + details.join(' · ') : ''}`
}

async function request<T>(url: string, init?: RequestInit): Promise<T> {
  const response = await fetch(url, init)
  if (!response.ok) {
    const body = await response.json().catch(() => ({})) as { detail?: string }
    throw new Error(body.detail || `${response.status} ${response.statusText}`)
  }
  return response.json() as Promise<T>
}

async function openPosition(id: string): Promise<void> {
  busy.value = true
  error.value = ''
  try {
    position.value = await request<PositionDetail>(`/api/curation/positions/${encodeURIComponent(id)}`)
    chosenIndex.value = null
    reviewVerdict.value = position.value.review?.verdict ?? 'unsure'
    reviewNotes.value = position.value.review?.notes ?? ''
    reviewSaved.value = ''
    filter.value = ''
    window.scrollTo({ top: 0 })
  } catch (cause) {
    error.value = String(cause)
  } finally {
    busy.value = false
  }
}

async function refresh(nextId?: string): Promise<void> {
  positions.value = await request<PositionSummary[]>('/api/curation/positions')
  const id = nextId ?? remaining.value[0]?.id
  if (id) await openPosition(id)
  else position.value = null
}

async function startOpening(): Promise<void> {
  if (!Number.isSafeInteger(openingSeed.value) || openingSeed.value < 0) {
    error.value = '请输入非负整数种子'
    return
  }
  busy.value = true
  error.value = ''
  try {
    const next = await request<PositionDetail | { finished: true }>(
      `/api/curation/openings/${openingSeed.value}`, { method: 'POST' },
    )
    mode.value = 'opening'
    openingFinished.value = 'finished' in next
    position.value = 'finished' in next ? null : next
    chosenIndex.value = null
    filter.value = ''
  } catch (cause) {
    error.value = String(cause)
  } finally {
    busy.value = false
  }
}

async function showPositions(): Promise<void> {
  mode.value = 'positions'
  openingFinished.value = false
  try {
    await refresh()
  } catch (cause) {
    error.value = String(cause)
  }
}

async function openCivilCatalog(): Promise<void> {
  if (!position.value) return
  error.value = ''
  try {
    const url = mode.value === 'opening'
      ? `/api/curation/openings/${openingSeed.value}/civil-catalog`
      : `/api/curation/positions/${encodeURIComponent(position.value.id)}/civil-catalog`
    civilCatalogDialog.value?.openCatalog(await request<CivilCardCatalog>(url))
  } catch (cause) {
    error.value = String(cause)
  }
}

async function submitLabel(): Promise<void> {
  if (reviewMode.value) return
  if (!position.value || chosenIndex.value === null || busy.value || selectedPositionLabeled.value) return
  busy.value = true
  error.value = ''
  try {
    if (mode.value === 'opening') {
      const next = await request<PositionDetail | { finished: true }>(
        `/api/curation/openings/${openingSeed.value}/actions`, {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify({ index: chosenIndex.value }),
        },
      )
      openingFinished.value = 'finished' in next
      position.value = 'finished' in next ? null : next
      chosenIndex.value = null
      filter.value = ''
    } else {
      await request(`/api/curation/positions/${encodeURIComponent(position.value.id)}/label`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ index: chosenIndex.value }),
      })
      const next = remaining.value.find(item => item.id !== position.value?.id)?.id
      await refresh(next)
    }
  } catch (cause) {
    error.value = String(cause)
  } finally {
    busy.value = false
  }
}

async function submitReview(): Promise<void> {
  if (!position.value || busy.value) return
  busy.value = true
  error.value = ''
  try {
    await request(`/api/curation/positions/${encodeURIComponent(position.value.id)}/review`, {
      method: 'POST', headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ verdict: reviewVerdict.value, notes: reviewNotes.value }),
    })
    const item = positions.value.find(item => item.id === position.value?.id)
    if (item) item.labeled = true
    reviewSaved.value = '已保存意见。可以继续查看下一题，也可以修改后再次保存。'
  } catch (cause) { error.value = String(cause) }
  finally { busy.value = false }
}

function skip(): void {
  const next = remaining.value.find(item => item.id !== position.value?.id)
  if (next) void openPosition(next.id)
}

function movePosition(offset: number): void {
  const currentIndex = orderedPositions.value.findIndex(item => item.id === position.value?.id)
  const next = orderedPositions.value[currentIndex + offset]
  if (next) void openPosition(next.id)
}

onMounted(() => { void refresh().catch(cause => { error.value = String(cause) }) })
</script>

<template>
  <main class="game-table curate-page">
    <header class="curate-header">
      <div>
        <span class="eyebrow">{{ reviewMode ? '课程候选 · 人工审题' : '人工选招 · 本机标注' }}</span>
        <h1>{{ reviewMode ? '这个局面值得教吗？' : mode === 'opening' ? '开局示范' : '关键局面' }}</h1>
        <p v-if="mode === 'opening'">从开局连续走棋；每次确认都会保存这一步的人类选择并进入下一决策。可随时退出，同种子继续。</p>
        <p v-else-if="reviewMode">从新种子经合法准备动作生成，尚未用于训练。请判断机会是否合理，无需走棋；只保存审题意见。</p>
        <p v-else>只展示当前决策座位可见的局面；点选原子动作后确认，不会推进对局。</p>
      </div>
      <div class="curate-navigation">
        <button type="button" :disabled="busy" @click="showPositions">局面题库</button>
        <label v-if="!reviewMode">种子 <input v-model.number="openingSeed" type="number" min="0" step="1" /></label>
        <button v-if="!reviewMode" type="button" :disabled="busy" @click="startOpening">开始／继续开局示范</button>
        <template v-if="mode === 'positions'">
          <span>{{ reviewMode ? '未审核' : '未标注' }} {{ remaining.length }} / {{ positions.length }}</span>
          <button type="button" :disabled="!position || orderedPositions[0]?.id === position.id" @click="movePosition(-1)">上一局面</button>
          <select :value="position?.id ?? ''" @change="openPosition(($event.target as HTMLSelectElement).value)">
            <option v-for="item in orderedPositions" :key="item.id" :value="item.id">
              {{ item.title || '局面' }} · seed {{ item.seed }} · {{ item.action_count }} 步{{ item.labeled ? '（已记录）' : '' }}
            </option>
          </select>
          <button type="button" :disabled="!position || orderedPositions[orderedPositions.length - 1]?.id === position.id" @click="movePosition(1)">下一局面</button>
          <button type="button" :disabled="!position || remaining.length < 2" @click="skip">跳过此题</button>
        </template>
      </div>
    </header>
    <p v-if="error" class="curate-error">{{ error }}</p>
    <p v-if="!position" class="curate-empty">{{ openingFinished ? '本局已结束；换一个种子可开始新示范。' : '暂无待标注局面。可从开局示范，或用命令行采样／导入局面。' }}</p>
    <template v-else>
      <div class="curate-meta">时代 {{ position.observation.current_age }} · 阶段 {{ position.observation.phase }} · 决策玩家 {{ position.seat + 1 }} · 已执行 {{ positions.find(item => item.id === position?.id)?.action_count }} 步 · {{ position.id }}</div>
      <p v-if="positions.find(item => item.id === position?.id)?.source_position_id" class="curate-meta">这是从上一局面选择另一动作后的分支，不沿原对局继续。</p>
      <p v-if="selectedPositionLabeled && !reviewMode" class="curate-meta">此局面已标注，可查看但不能重复提交。</p>
      <section v-if="reviewMode && position.review_metadata" class="curate-review">
        <h2>{{ position.review_metadata.title }} · 玩家自己的第 {{ position.review_metadata.own_turn }} 个民政回合</h2>
        <p>程序只检查了存在合法投资路径且当回合不会起义或缺粮；是否值得现在投入、整体经济是否合理，请你判断。</p>
        <label>你的判断 <select v-model="reviewVerdict" :disabled="busy">
          <option value="suitable">适合拿来练，现在值得投入</option>
          <option value="wait">局面合理，但可以等一等</option>
          <option value="prerequisite">先补粮食／笑脸／人口等配套</option>
          <option value="unrealistic">准备过程或局面不合理</option>
          <option value="unsure">不确定／几种走法都可以</option>
        </select></label>
        <textarea v-model="reviewNotes" maxlength="4000" rows="3" placeholder="可选：为什么这样判断？缺什么条件？哪些情况应当例外？" aria-label="审题备注" />
        <button type="button" class="primary" :disabled="busy" @click="submitReview">保存审题意见</button>
        <span role="status">{{ reviewSaved }}</span>
        <details><summary>查看最近的准备动作</summary><ol><li v-for="(step,index) in position.review_metadata.preparation" :key="index">{{ step.action }}：{{ step.reason }}</li></ol></details>
      </section>
      <button type="button" class="curate-catalog-button" @click="openCivilCatalog">查看本局领袖／奇观与内政牌目录</button>
      <CivilRow
        :cards="position.observation.civil_row"
        :costs="position.observation.civil_row_costs"
        :legal-slots="new Set<number>()"
        :current-age="position.observation.current_age"
        :civil-deck-count="position.observation.civil_deck_count"
        :military-deck-count="position.observation.military_deck_count"
        :current-event-count="position.observation.current_event_count"
        :current-events-by-age="position.observation.current_events_by_age"
        :future-event-count="position.observation.future_event_count"
        :future-events-by-age="position.observation.future_events_by_age"
        :common-tactic-count="position.observation.common_tactics.length"
        @open-civil-catalog="openCivilCatalog"
      />
      <CivilCatalogDialog ref="civilCatalogDialog" />
      <section v-if="position.observation.pending_aggression || position.observation.pending_pact || position.observation.pending_wars.length || position.observation.pending_event" class="curate-context">
        <h2>当前待决事项</h2>
        <pre>{{ JSON.stringify({ aggression: position.observation.pending_aggression, pact: position.observation.pending_pact, wars: position.observation.pending_wars, event: position.observation.pending_event }, null, 2) }}</pre>
      </section>
      <section v-if="current" class="curate-hand">
        <h2>玩家 {{ position.seat + 1 }} 的手牌</h2>
        <PlayerHand :player="current" />
      </section>
      <div class="curate-layout">
        <div>
          <PlayerPanel v-if="current" :player="current" :player-name="`玩家 ${position.seat + 1}`" />
          <section class="other-civilizations">
            <h2>其他玩家 · 仅公开信息</h2>
            <PlayerPanel v-for="player in others" :key="player.player_id" :player="player" :player-name="`玩家 ${player.player_id + 1}`" compact />
          </section>
        </div>
        <aside class="curate-actions">
          <h2>合法动作 · {{ position.legal_actions.length }}</h2>
          <input v-model="filter" type="search" placeholder="筛选动作或卡牌" aria-label="筛选合法动作" />
          <div class="curate-action-list">
            <div v-for="item in visibleActions" :key="item.index" class="curate-action" :class="{ selected: chosenIndex === item.index }">
              <label>
                <input v-if="!reviewMode" v-model="chosenIndex" type="radio" :value="item.index" name="curated-action" />
                <b>{{ item.index + 1 }}. {{ actionLabel(item.action) }}</b>
              </label>
              <details><summary>查看完整动作参数</summary><code>{{ JSON.stringify(item.action) }}</code></details>
            </div>
          </div>
          <div v-if="!reviewMode" class="curate-confirm">
            <p v-if="selectedAction">已选：{{ actionLabel(selectedAction) }}</p>
            <button type="button" class="primary" :disabled="chosenIndex === null || busy || selectedPositionLabeled" @click="submitLabel">{{ mode === 'opening' ? '确认并走这步' : '确认人工标签' }}</button>
          </div>
        </aside>
      </div>
    </template>
  </main>
</template>

<style scoped>
.curate-page { max-width: 1800px; }
.curate-review { padding: 18px; margin: 12px 0; border: 1px solid #8f7149; border-radius: 10px; background: #30251a; }
.curate-review select, .curate-review textarea { display: block; width: 100%; margin: 10px 0; padding: 10px; background: #201a13; color: #eee6d3; border: 1px solid #806b4b; border-radius: 6px; }
.curate-review span { margin-left: 12px; color: #cce6b3; }
.curate-review details { margin-top: 12px; }
.curate-header { display: flex; justify-content: space-between; gap: 20px; align-items: end; padding: 18px 0; }
.curate-header h1 { margin: 4px 0; }
.curate-header p { color: #c8b99d; margin: 0; }
.curate-navigation { display: flex; flex-wrap: wrap; align-items: center; justify-content: flex-end; gap: 10px; }
.curate-navigation label { display: flex; align-items: center; gap: 6px; }
.curate-navigation input { width: 100px; }
.curate-navigation select, .curate-navigation button, .curate-navigation input, .curate-actions input[type=search] { background: #282017; color: #eee6d3; border: 1px solid #806b4b; border-radius: 6px; padding: 9px; }
.curate-meta { margin: 8px 0 14px; color: #e8c887; }
.curate-catalog-button { margin-bottom: 12px; padding: 9px 14px; color: #f4ead6; border: 1px solid #8f7149; border-radius: 7px; background: #45321d; }
.curate-hand, .curate-context, .curate-actions { margin-top: 14px; border: 1px solid var(--line); border-radius: 10px; padding: 16px; background: #241d15; }
.curate-hand h2, .curate-context h2, .curate-actions h2 { margin-bottom: 12px; font-size: 1.2rem; }
.curate-context pre { overflow: auto; max-height: 240px; white-space: pre-wrap; }
.curate-layout { display: grid; grid-template-columns: minmax(0, 1fr) minmax(340px, 440px); gap: 14px; align-items: start; }
.curate-layout .other-civilizations { display: grid; }
.curate-actions { position: sticky; top: 12px; max-height: calc(100vh - 24px); display: flex; flex-direction: column; }
.curate-actions input[type=search] { width: 100%; margin-bottom: 10px; }
.curate-action-list { overflow-y: auto; flex: 1; }
.curate-action { padding: 9px; border-bottom: 1px solid var(--line); }
.curate-action:hover, .curate-action.selected { background: #45351f; }
.curate-action label { display: flex; gap: 8px; cursor: pointer; }
.curate-action details { margin: 6px 0 0 24px; color: #b9a989; font-size: .78rem; overflow-wrap: anywhere; }
.curate-action summary { cursor: pointer; }
.curate-confirm { border-top: 1px solid var(--line); padding-top: 12px; }
.curate-confirm button { width: 100%; }
.curate-error { color: #ffaaa0; }
.curate-empty { margin-top: 40px; }
@media (max-width: 1100px) { .curate-layout { grid-template-columns: 1fr; } .curate-actions { position: static; max-height: none; } .curate-action-list { max-height: 420px; } .curate-header { flex-direction: column; align-items: start; } }
</style>
