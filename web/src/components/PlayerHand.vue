<script setup lang="ts">
import { computed, ref } from 'vue'
import CivilCard from './CivilCard.vue'
import MilitaryCardFace from './MilitaryCardFace.vue'
import MilitaryDeckBack from './MilitaryDeckBack.vue'
import type { LegalAction, PlayerView } from '../types'

type HandCardAction = Extract<LegalAction, {
  type: 'develop_technology' | 'change_government' | 'play_leader' | 'play_action_card'
    | 'play_build_action_card' | 'play_upgrade_action_card'
    | 'play_population_action_card' | 'play_stored_goods_action_card'
    | 'play_reserve_action_card' | 'play_technology_action_card'
    | 'play_wonder_action_card'
}>
type TargetedActionCardAction = Extract<HandCardAction, {
  type: 'play_build_action_card' | 'play_upgrade_action_card'
    | 'play_population_action_card' | 'play_stored_goods_action_card'
    | 'play_reserve_action_card' | 'play_technology_action_card'
    | 'play_wonder_action_card'
}>
type MilitaryDiscardAction = Extract<LegalAction, { type: 'discard_military_card' }>
type PrepareEventAction = Extract<LegalAction, { type: 'prepare_event' }>
type DeclareAggressionAction = Extract<LegalAction, { type: 'declare_aggression' }>
type OfferPactAction = Extract<LegalAction, { type: 'offer_pact' }>
type DeclareWarAction = Extract<LegalAction, { type: 'declare_war' }>
type PlayTacticAction = Extract<LegalAction, { type: 'play_tactic' }>

const props = defineProps<{
  player: PlayerView
  active?: boolean
  handCardActions?: HandCardAction[]
  militaryDiscardActions?: MilitaryDiscardAction[]
  prepareEventActions?: PrepareEventAction[]
  aggressionActions?: DeclareAggressionAction[]
  offerPactActions?: OfferPactAction[]
  declareWarActions?: DeclareWarAction[]
  playTacticActions?: PlayTacticAction[]
}>()
const emit = defineEmits<{ play: [action: LegalAction] }>()
const selectedActionCardId = ref<string | null>(null)
const selectedAggressionId = ref<string | null>(null)
const selectedPactId = ref<string | null>(null)
const selectedWarId = ref<string | null>(null)
const selectedWarActions = computed(() =>
  props.declareWarActions?.filter(action => action.instance_id === selectedWarId.value) ?? [],
)
function warActionsFor(instanceId: string): DeclareWarAction[] {
  return props.active ? props.declareWarActions?.filter(action => action.instance_id === instanceId) ?? [] : []
}
const selectedPactActions = computed(() =>
  props.offerPactActions?.filter(action => action.instance_id === selectedPactId.value) ?? [],
)
function pactActionsFor(instanceId: string): OfferPactAction[] {
  return props.active ? props.offerPactActions?.filter(action => action.instance_id === instanceId) ?? [] : []
}
const selectedAggressionActions = computed(() =>
  props.aggressionActions?.filter(action => action.instance_id === selectedAggressionId.value) ?? [],
)
function aggressionActionsFor(instanceId: string): DeclareAggressionAction[] {
  return props.active ? props.aggressionActions?.filter(action => action.instance_id === instanceId) ?? [] : []
}
function prepareEventActionFor(instanceId: string): PrepareEventAction | undefined {
  return props.active
    ? props.prepareEventActions?.find(action => action.instance_id === instanceId)
    : undefined
}
function playTacticActionFor(instanceId: string): PlayTacticAction | undefined {
  return props.active
    ? props.playTacticActions?.find(action => action.instance_id === instanceId)
    : undefined
}
function discardActionFor(instanceId: string): MilitaryDiscardAction | undefined {
  return props.active
    ? props.militaryDiscardActions?.find(action => action.instance_id === instanceId)
    : undefined
}

function handCardActionId(action: HandCardAction): string {
  if (action.type === 'change_government' || action.type === 'develop_technology') return action.technology_id
  if (action.type === 'play_leader') return action.leader_id
  return action.card_id
}

function handCardActionsFor(cardId: string): HandCardAction[] {
  return props.handCardActions?.filter(action => handCardActionId(action) === cardId) ?? []
}

function targetedActionsFor(cardId: string): TargetedActionCardAction[] {
  return handCardActionsFor(cardId).filter(
    (action): action is TargetedActionCardAction => (
      action.type === 'play_build_action_card'
        || action.type === 'play_upgrade_action_card'
        || action.type === 'play_population_action_card'
        || action.type === 'play_stored_goods_action_card'
        || action.type === 'play_reserve_action_card'
        || action.type === 'play_technology_action_card'
        || action.type === 'play_wonder_action_card'
    ),
  )
}

function inlineActionsFor(cardId: string): HandCardAction[] {
  return handCardActionsFor(cardId).filter(action => (
    action.type !== 'play_build_action_card'
      && action.type !== 'play_upgrade_action_card'
      && action.type !== 'play_population_action_card'
      && action.type !== 'play_stored_goods_action_card'
      && action.type !== 'play_reserve_action_card'
      && action.type !== 'play_technology_action_card'
      && action.type !== 'play_wonder_action_card'
  ))
}

const selectedTargetedActions = computed(() => (
  selectedActionCardId.value
    ? targetedActionsFor(selectedActionCardId.value)
    : []
))

const selectedActionCardName = computed(() => (
  props.player.civil_hand.find(
    card => card.card_id === selectedActionCardId.value,
  )?.name_zh ?? ''
))


function directCardAction(cardId: string): LegalAction | undefined {
  const actions = handCardActionsFor(cardId)
  return actions.length === 1 ? actions[0] : undefined
}

function handCardActionLabel(action: HandCardAction): string {
  if (action.type === 'develop_technology') {
    const cost = action.use_gutenberg
      ? props.player.gutenberg_research_costs[action.technology_id]
      : props.player.effective_research_costs[action.technology_id]
    const label = action.use_gutenberg
      ? `古登堡 · 研发 · ${cost}科技 · 不花白点 · 获得2文化`
      : `研发 · ${cost}科技 · 花费1白`
    return `${label}${action.use_jobs ? ' · 乔布斯：付1矿得4文化' : ''}`
  }
  if (action.type === 'change_government') {
    const label = action.revolution
      ? props.player.leader?.card_id === 'maximilien_robespierre'
        ? '革命 · 花光永久红点 · 获得3文化'
        : '革命 · 花光白点'
      : '和平演变'
    return `${label}${action.use_jobs ? ' · 乔布斯：付1矿得4文化' : ''}`
  }
  if (action.type === 'play_leader') {
    const payment = action.use_hammurabi || props.player.available_civil_actions === 0
      ? '花费1红（汉谟拉比）' : '花费1白'
    const blueReturn = action.blue_loss
      ? ` · 归还蓝银行${action.blue_loss.from_bank}箱${action.blue_loss.from_technologies.length
        ? `、${action.blue_loss.from_technologies.map(([id, count]) => `${technologyName(id)}${count}箱`).join('、')}` : ''}`
      : ''
    if (action.homer_wonder_id) {
      const wonder = props.player.completed_wonders.find(card => card.card_id === action.homer_wonder_id)
      return `上任 · 荷马留在${wonder?.name_zh ?? action.homer_wonder_id}下 · 花费1白，不返还${blueReturn}`
    }
    const replacement = props.player.leader_replacement_refund === 0
      ? `上任 · ${payment} · 替换，不返还白点`
      : props.player.leader_replacement_refund > 1
        ? `上任 · ${payment} · 替换，最多返还${props.player.leader_replacement_refund}白`
        : `上任 · ${payment} · 替换，返还1白`
    return `${props.player.leader ? replacement : `上任 · ${payment}`}${blueReturn}`
  }
  return '打出'
}


function technologyName(technologyId: string): string {
  const technology = props.player.technologies[technologyId]
  const card = props.player.civil_hand.find(
    candidate => candidate.card_id === technologyId,
  ) ?? (props.player.unfinished_wonder?.card_id === technologyId
    ? props.player.unfinished_wonder
    : undefined)
  return technology?.name_zh || technology?.name_en
    || card?.name_zh || card?.name || technologyId
}

function tokenLayoutLabel(layout: Array<[string, number]>): string {
  const tokens = layout
    .filter(([, count]) => count > 0)
    .map(([id, count]) => `${technologyName(id)} × ${count}`)
  return tokens.length ? tokens.join('，') : '无蓝色标记'
}


function wonderCostLabel(wonderId: string): string {
  return props.player.unfinished_wonder?.card_id === wonderId
    && props.player.unfinished_wonder.wonder_cost_kind === 'food'
    ? '粮食' : '矿石'
}


function targetedActionLabel(action: TargetedActionCardAction): string {
  if (action.type === 'play_build_action_card') {
    return `建造 ${technologyName(action.technology_id)} · ${action.resource_cost} 矿石 · 共 1 白点`
  }
  if (action.type === 'play_upgrade_action_card') {
    return `升级 ${technologyName(action.source_id)} → ${technologyName(action.target_id)} · ${action.resource_cost} 矿石 · 共 1 白点`
  }
  if (action.type === 'play_population_action_card') {
    return `增加人口 · 支付 ${action.food_cost} 粮食 · 结算后粮食蓝箱：${tokenLayoutLabel(action.food_gain)}`
  }
  if (action.type === 'play_stored_goods_action_card') {
    return `结算后粮食蓝箱：${tokenLayoutLabel(action.food_gain)}；矿石蓝箱：${tokenLayoutLabel(action.resource_gain)}`
  }
  if (action.type === 'play_reserve_action_card') {
    return `选择${action.gain_kind === 'food' ? '粮食' : '矿石'} · 自动入库（最多 ${action.amount}）`
  }
  if (action.type === 'play_technology_action_card') {
    return `研发 ${technologyName(action.technology_id)} · 先支付 ${action.science_cost} 科技点，再返还 ${action.science_gain} 科技点${action.use_jobs ? ' · 乔布斯：付1矿得4文化' : ''}`
  }
  return `建造 ${technologyName(action.wonder_id)}一个阶段 · 支付 ${action.resource_cost} ${wonderCostLabel(action.wonder_id)} · 共 1 白点${action.food_gain ? ` · 完工后粮食蓝箱：${tokenLayoutLabel(action.food_gain)}` : ''}`
}

function activateHandCard(cardId: string): void {
  const direct = directCardAction(cardId)
  if (direct) {
    emit('play', direct)
    return
  }
  if (handCardActionsFor(cardId).length > 1 || targetedActionsFor(cardId).length) {
    selectedActionCardId.value = (
      selectedActionCardId.value === cardId ? null : cardId
    )
  }
}
</script>

<template>
    <div class="hands" :class="{ 'hands-active': active }">
      <div class="hand-zone">
        <span class="zone-label">内政手牌 · {{ player.civil_hand.length }}/{{ player.civil_hand_limit }}</span>
        <div class="hand-cards">
          <div
            v-for="(card, index) in player.civil_hand"
            :key="`${card.card_id}-${index}`"
            class="hand-card-entry"
            :class="{ 'has-card-actions': active && handCardActionsFor(card.card_id).length }"
          >
            <CivilCard
              :card="card"
              :effective-research-cost="player.effective_research_costs[card.card_id]"
              compact
              :interactive="active && handCardActionsFor(card.card_id).length > 0"
              :selected="selectedActionCardId === card.card_id"
              @activate="activateHandCard(card.card_id)"
            />
            <div
              v-if="active && inlineActionsFor(card.card_id).length
                && (handCardActionsFor(card.card_id).length === 1 || selectedActionCardId === card.card_id)"
              class="card-action-buttons"
            >
              <button
                v-for="action in inlineActionsFor(card.card_id)"
                :key="JSON.stringify(action)"
                type="button"
                @click="$emit('play', action)"
              >
                {{ handCardActionLabel(action) }}
              </button>
            </div>
          </div>
          <span v-if="!player.civil_hand.length" class="empty-hand">暂无内政牌</span>
        </div>
        <div v-if="active && selectedTargetedActions.length" class="card-action-picker">
          <strong>{{ selectedActionCardName }}：选择本次结算方式</strong>
          <button
            v-for="action in selectedTargetedActions"
            :key="JSON.stringify(action)"
            type="button"
            @click="$emit('play', action)"
          >
            {{ targetedActionLabel(action) }}
          </button>
        </div>
      </div>
      <div class="military-zone">
        <span class="zone-label">军事手牌 · {{ player.military_hand_count }}/{{ player.military_hand_limit }}</span>
        <div v-if="player.military_hand !== null" class="card-backs">
          <div v-for="card in player.military_hand" :key="card.instance_id" class="military-hand-entry">
            <MilitaryCardFace :card="card" />
            <button v-if="playTacticActionFor(card.instance_id)" type="button" class="military-aggression-button"
              @click="$emit('play', playTacticActionFor(card.instance_id)!)">打出阵型 · 1 红</button>
            <button v-if="prepareEventActionFor(card.instance_id)" type="button" class="military-event-button"
              @click="$emit('play', prepareEventActionFor(card.instance_id)!)">放置事件 · 得 {{ card.age }} 文化</button>
            <button v-if="aggressionActionsFor(card.instance_id).length" type="button" class="military-aggression-button"
              @click="selectedAggressionId = selectedAggressionId === card.instance_id ? null : card.instance_id">发起侵略</button>
            <button v-if="warActionsFor(card.instance_id).length" type="button" class="military-aggression-button"
              @click="selectedWarId = selectedWarId === card.instance_id ? null : card.instance_id">宣战</button>
            <button v-if="pactActionsFor(card.instance_id).length" type="button" class="military-aggression-button"
              @click="selectedPactId = selectedPactId === card.instance_id ? null : card.instance_id">提出条约</button>
            <button v-if="discardActionFor(card.instance_id)" type="button" class="military-discard-button"
              @click="$emit('play', discardActionFor(card.instance_id)!)">弃置此牌</button>
          </div>
          <div v-if="selectedAggressionActions.length" class="card-action-picker aggression-target-picker">
            <strong>选择侵略目标</strong>
            <button v-for="action in selectedAggressionActions" :key="`${action.target_player_id}:${action.himeji_unit_id ?? ''}`"
              type="button" @click="$emit('play', action)">
              玩家 {{ action.target_player_id + 1 }}<template v-if="selectedAggressionActions.some(candidate => candidate.himeji_unit_id)"> · {{ action.himeji_unit_id
                ? `姬路城牺牲 ${technologyName(action.himeji_unit_id)}（得 3 文化）`
                : '不使用姬路城' }}</template>
            </button>
          </div>
          <div v-if="selectedWarActions.length" class="card-action-picker aggression-target-picker">
            <strong>选择战争目标</strong>
            <button v-for="action in selectedWarActions" :key="action.target_player_id"
              type="button" @click="$emit('play', action)">玩家 {{ action.target_player_id + 1 }}</button>
          </div>
          <div v-if="selectedPactActions.length" class="card-action-picker aggression-target-picker">
            <strong>选择条约对象与 A／B 方</strong>
            <button v-for="action in selectedPactActions" :key="JSON.stringify(action)"
              type="button" @click="$emit('play', action)">
              玩家 {{ action.target_player_id + 1 }}<template v-if="selectedPactActions.some(candidate => !candidate.proposer_is_a)"> · 我方 {{ action.proposer_is_a ? 'A' : 'B' }} 方</template>
            </button>
          </div>
          <span v-if="!player.military_hand.length" class="empty-hand">暂无军事牌</span>
        </div>
        <div v-else class="card-backs">
          <div v-for="(age, index) in player.military_hand_ages" :key="index"
            class="military-deck-pile military-card-back-frame" role="img"
            :aria-label="`${age === 0 ? 'A' : ['?', 'I', 'II', 'III'][age] ?? '?'} 时代军事牌背`">
            <MilitaryDeckBack :age="age" />
          </div>
          <span v-if="!player.military_hand_count" class="empty-hand">暂无军事牌</span>
        </div>
      </div>
    </div>
</template>
