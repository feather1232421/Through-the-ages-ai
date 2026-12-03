<script setup lang="ts">
import { computed, nextTick, onMounted, onUnmounted, ref, watch } from 'vue'
import { ApiError, closeReplay, createMatch, enterLobbyRoom, getLobby, getMatch, getMatchRecord,
  getReplayStep, importReplay, joinMatch, leaveLobbyRoom,
  loginAccount, logoutAccount, readyLobbyRoom, registerAccount, setAccountToken,
  setSeatToken, submitAction, undo } from './api'
import { getModels, type ModelCatalog, type AccountSession, type LobbyView, type ReplayView } from './api'
import SeatButtons from './components/SeatButtons.vue'
import ModelFolder from './components/ModelFolder.vue'
import ActionPanel from './components/ActionPanel.vue'
import LobbyPanel from './components/LobbyPanel.vue'
import ActionLogDialog from './components/ActionLogDialog.vue'
import CivilRow from './components/CivilRow.vue'
import CivilCatalogDialog from './components/CivilCatalogDialog.vue'
import TacticsDialog from './components/TacticsDialog.vue'
import MilitaryCatalogDialog from './components/MilitaryCatalogDialog.vue'
import PlayerHand from './components/PlayerHand.vue'
import MilitaryCardFace from './components/MilitaryCardFace.vue'
import CurrentEventsDialog from './components/CurrentEventsDialog.vue'
import JoanPeekDialog from './components/JoanPeekDialog.vue'
import KnownEventsDialog from './components/KnownEventsDialog.vue'
import PlayerPanel from './components/PlayerPanel.vue'
import ScoreSummary from './components/ScoreSummary.vue'
import type { ColonizationResult, EventChoiceResult, LegalAction, MatchView, MilitaryHandCard } from './types'

const playerCount = ref(2)
const seats = ref<string[]>(['human', 'human'])
const catalog = ref<ModelCatalog | null>(null)
const catalogError = ref('')
async function refreshModels() {
  if (match.value || replayPage) return
  try {
    const next = await getModels()
    catalog.value = next
    catalogError.value = ''
    seats.value = seats.value.map(key => key.startsWith('model') && !next.models.some(m => m.id === key)
      ? 'human' : key)
  } catch { catalogError.value = '模型列表读取失败，请刷新重试。' }
}
const seed = ref(7)
const joinCode = ref('')
const joinSeat = ref(2)
const exitDialog = ref<HTMLDialogElement | null>(null)
const roomExitDialog = ref<HTMLDialogElement | null>(null)
const roomExitTarget = ref<number | null>(null)
const roomExitMode = ref<'running' | 'finished'>('running')
const endTurnDialog = ref<HTMLDialogElement | null>(null)
const cardDetailsDialog = ref<HTMLDialogElement | null>(null)
const cardDetails = ref<{ name: string; description: string } | null>(null)
type CardLongPress = { pointerId: number; x: number; y: number; card: HTMLElement; timer: number; triggered: boolean }
let cardLongPress: CardLongPress | null = null
let suppressCardClick: { card: HTMLElement; until: number } | null = null
let lastCardTouchAt = 0
const endTurnRequest = ref<{
  matchId: string; viewerId: number; revision: number; facesUprising: boolean; corruption: number; skills: string[]
} | null>(null)
const actionLogDialog = ref<InstanceType<typeof ActionLogDialog> | null>(null)
const sessionStorageKey = 'tta-seat-session'
const accountStorageKey = 'tta-account-session'
const replayPage = new URLSearchParams(window.location.search).get('replay') === '1'
const localMode = new URLSearchParams(window.location.search).get('local') === '1'
const replayState = ref<ReplayView | null>(null)
const replayFileName = ref('')
const replayJumpInput = ref(0)
const replayViewerId = ref(0)
const account = ref<AccountSession | null>(null)
const lobby = ref<LobbyView | null>(null)
const platformRoomNumber = ref<number | null>(null)
const suppressAutoJoin = ref(false)
let pollTimer: number | undefined
const match = ref<MatchView | null>(null)
function playerLabel(playerId: number): string {
  return match.value?.player_names?.[playerId] || `玩家 ${playerId + 1}`
}
const busy = ref(false)
const error = ref('')
const privacyCover = ref(false)
const showFinalResults = ref(false)
const recordBusy = ref(false)
const hideRecordNames = ref(false)
const recordError = ref('')
const selectedTakeSlot = ref<number | null>(null)
const selectedDefenseIds = ref<string[]>([])
const selectedDefenseHimejiUnitId = ref<string | null>(null)
const colonyBidActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'bid_colony' }> => action.type === 'bid_colony',
))
const colonySendActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'send_colonists' }> => action.type === 'send_colonists',
))
const colonyRewardActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'choose_colony_reward' }> =>
    action.type === 'choose_colony_reward',
))
const selectedColonyBid = ref<number | null>(null)
const selectedColonyForce = ref(0)
const selectedColonyBidAction = computed(() => colonyBidActions.value.find(
  action => action.amount === (selectedColonyBid.value ?? colonyBidActions.value[0]?.amount),
))
const selectedColonySendAction = computed(() => colonySendActions.value[selectedColonyForce.value]
  ?? colonySendActions.value[0])
function colonyForceLabel(action: Extract<LegalAction, { type: 'send_colonists' }>): string {
  const player = currentPlayer.value
  const troops = action.units.map(([id, count]) =>
    `${player?.technologies[id]?.name_zh || player?.technologies[id]?.name_en || id} ×${count}`)
  const cardName = (id: string) => player?.military_hand?.find(card => card.instance_id === id)?.name_zh || id
  const bonus = action.bonus_cards.map(cardName).join('、') || '未使用'
  const cook = action.cook_cards?.length
    ? `；库克暗弃 ${action.cook_cards.map(cardName).join('、')}` : ''
  const ore = player?.leader?.card_id === 'isabella_of_castile'
    ? `；伊莎贝拉付矿 ${action.isabella_ore}`
    : ''
  return `${troops.join('、')}；奖励卡 ${bonus}${cook}${ore}`
}
function colonizationResultUnits(result: ColonizationResult): string {
  const player = result.winner_id === null ? undefined : observation.value?.players[result.winner_id]
  return (result.units ?? []).map(([id, count]) =>
    `${player?.technologies[id]?.name_zh || player?.technologies[id]?.name_en || id} ×${count}`).join('、')
}
function colonizationResultLabel(result: ColonizationResult): string {
  if (result.winner_id === null) return '无人竞拍，地区进入往昔事件堆。'
  const name = result.card.name_zh || result.card.name_en
  const parts = [result.columbus
    ? `${playerLabel(result.winner_id)} 使用哥伦布殖民 ${name}。`
    : result.suez
      ? `${playerLabel(result.winner_id)} 使用苏伊士运河殖民 ${name}。`
      : `${playerLabel(result.winner_id)} 以 ${result.bid} 点报价获得 ${name}。`]
  if (result.units?.length) {
    parts.push(`派出：${colonizationResultUnits(result)}；实际殖民军力 ${result.force}。`)
    const cards = result.bonus_card_faces?.map(card =>
      `${card.name_zh || card.name_en}（殖民 +${card.bonus_colonization}）`).join('、')
    parts.push(`奖励卡：${cards || '未使用'}。`)
    if (result.cook_card_count) parts.push(`库克暗弃 ${result.cook_card_count} 张非奖励军事牌。`)
    if (result.isabella_ore) parts.push(`伊莎贝拉支付 ${result.isabella_ore} 矿石，获得额外殖民点数。`)
  }
  return parts.join(' ')
}
const latestColonizationSummary = computed(() => {
  const revealed = observation.value?.latest_revealed_event
  const result = observation.value?.last_colonization_result
  return revealed && result?.instance_id === revealed.instance_id
    ? colonizationResultLabel(result) : null
})
const aggressionActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'declare_aggression' }> =>
    action.type === 'declare_aggression',
))
const declareWarActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'declare_war' }> => action.type === 'declare_war',
))
const offerPactActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'offer_pact' }> => action.type === 'offer_pact',
))
const cancelPactActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'cancel_pact' }> => action.type === 'cancel_pact',
))
const exchangePactActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'exchange_pact_goods' }> =>
    action.type === 'exchange_pact_goods',
))
const selectedPactId = ref<string | null>(null)
const defenseActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'defend_aggression' }> =>
    action.type === 'defend_aggression',
))
const defenseHimejiUnitIds = computed(() => [...new Set(defenseActions.value
  .map(action => action.himeji_unit_id).filter((id): id is string => !!id))])
const selectedDefenseAction = computed(() => defenseActions.value.find(action =>
  action.instance_ids.length === selectedDefenseIds.value.length
    && action.instance_ids.every(id => selectedDefenseIds.value.includes(id))
    && (action.himeji_unit_id ?? null) === selectedDefenseHimejiUnitId.value,
))
const himejiWarActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'choose_himeji_unit' }> =>
    action.type === 'choose_himeji_unit',
))
function toggleDefenseCard(instanceId: string) {
  selectedDefenseIds.value = selectedDefenseIds.value.includes(instanceId)
    ? selectedDefenseIds.value.filter(id => id !== instanceId)
    : [...selectedDefenseIds.value, instanceId]
}
const militaryCatalogDialog = ref<InstanceType<typeof MilitaryCatalogDialog> | null>(null)
const civilCatalogDialog = ref<InstanceType<typeof CivilCatalogDialog> | null>(null)
const tacticsDialog = ref<InstanceType<typeof TacticsDialog> | null>(null)
const currentEventsDialog = ref<InstanceType<typeof CurrentEventsDialog> | null>(null)
const joanPeekDialog = ref<InstanceType<typeof JoanPeekDialog> | null>(null)
const knownEventsDialog = ref<InstanceType<typeof KnownEventsDialog> | null>(null)
const eventDialogShowing = ref(false)
let lastAutoJoanPeekKey: string | null = null
const nostradamusPopupQueue: MilitaryHandCard[] = []
const seenEventIdsByViewer = new Map<string, Set<string>>()
let knownEventsDialogShowing = false
const phaseNames: Record<string, string> = {
  opening: '开局',
  political_action: '政治行动',
  olympics_decision: '顾拜旦：举办奥运会',
  fleming_peek: '弗莱明：查看军事手牌',
  event_choice: '事件密封选择',
  colonization_bid: '殖民竞拍',
  colonization_send: '派出殖民军队',
  colonization_reward: '选择殖民奖励',
  united_nations_event: '联合国：展示事件',
  suez_colonization: '苏伊士运河：选择地区',
  pact_response: '条约回应',
  aggression_defense: '侵略防御',
  war_himeji: '战争结算：姬路城',
  attack_choice: '侵略结算选择',
  technology_war: '科技战争战利品',
  civil_action: '内政行动',
  military_discard: '弃置超限军事牌',
  blue_token_return: '归还蓝箱',
  saladin_choice: '萨拉丁选择',
  game_over: '对局结束',
}
let pendingEventReveal = false

watch(playerCount, count => {
  seats.value = Array.from({ length: count }, (_, index) => {
    const seat = seats.value[index] ?? 'human'
    return count === 2 || !seat.startsWith('model') ? seat : 'human'
  })
})

const observation = computed(() => match.value?.observation)
const selectedUnitedNationsOwnerId = ref<number | null>(null)
const showFlemingPeek = ref(false)
const selectedUnitedNationsReveal = computed(() => observation.value?.united_nations_reveals.find(
  item => item.owner_id === selectedUnitedNationsOwnerId.value) ?? null)
watch(() => observation.value?.united_nations_reveals.length, (count, previous) => {
  if (count && count > (previous ?? 0)) {
    selectedUnitedNationsOwnerId.value = observation.value?.united_nations_reveals[count - 1].owner_id ?? null
  }
})
const knownCurrentEventCards = computed(() => observation.value?.nostradamus_seen_events
  .filter(event => event.pile === 'current').map(event => event.card) ?? [])
watch(() => observation.value?.phase, phase => {
  if (phase === 'game_over' && !replayPage) showFinalResults.value = true
})
const currentPlayer = computed(() => {
  const view = observation.value
  return view && match.value ? view.players[match.value.viewer_id] : undefined
})
const otherPlayers = computed(() => {
  const view = observation.value
  if (!view || !match.value) return []
  return Array.from({ length: view.players.length - 1 }, (_, offset) =>
    view.players[(match.value!.viewer_id + offset + 1) % view.players.length],
  )
})
const canAct = computed(() => !!match.value
  && match.value.seat_types[match.value.viewer_id] === 'human'
  && match.value.legal_actions.length > 0
  && match.value.observation.phase !== 'game_over')
const isAiTurn = computed(() => !replayPage && !!match.value && match.value.current_controller !== 'human'
  && !canAct.value && !match.value.observation.pending_event
  && match.value.observation.phase !== 'game_over')
const latestAiAction = computed(() => {
  const entries = observation.value?.action_log ?? []
  const last = entries[entries.length - 1]
  return isAiTurn.value && last?.player_id === observation.value?.current_player
    ? last.label : null
})
const eventChoiceActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'submit_event_choice' }> =>
    action.type === 'submit_event_choice',
))
const unitedNationsActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'reveal_united_nations_event' }> =>
    action.type === 'reveal_united_nations_event',
))
const flemingPeekActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'peek_fleming_hand' }> =>
    action.type === 'peek_fleming_hand',
))
const attackChoiceActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'submit_attack_choice' }> =>
    action.type === 'submit_attack_choice',
))
const technologyWarActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'submit_technology_war' }> =>
    action.type === 'submit_technology_war',
))
const selectedWarTechnologies = ref<string[]>([])
const technologyWarCandidates = computed(() => [...new Set(
  technologyWarActions.value.flatMap(action => action.technology_ids),
)])
const selectedTechnologyWarAction = computed(() => technologyWarActions.value.find(action =>
  !action.blue_loss && action.technology_ids.length === selectedWarTechnologies.value.length
    && action.technology_ids.every(id => selectedWarTechnologies.value.includes(id)),
))
const technologyWarRemaining = computed(() => {
  const pending = observation.value?.pending_technology_war
  const loser = pending && observation.value?.players[pending.loser_id]
  return (pending?.science_limit ?? 0) - selectedWarTechnologies.value.reduce(
    (total, id) => total + (loser?.technologies[id]?.research_cost ?? 0), 0)
})
function toggleWarTechnology(id: string) {
  const next = selectedWarTechnologies.value.includes(id)
    ? selectedWarTechnologies.value.filter(key => key !== id)
    : [...selectedWarTechnologies.value, id]
  if (technologyWarActions.value.some(action => !action.blue_loss
    && action.technology_ids.length === next.length
    && action.technology_ids.every(key => next.includes(key)))) {
    selectedWarTechnologies.value = next
  }
}
function canToggleWarTechnology(id: string): boolean {
  if (selectedWarTechnologies.value.includes(id)) return true
  const next = [...selectedWarTechnologies.value, id]
  return technologyWarActions.value.some(action => !action.blue_loss
    && action.technology_ids.length === next.length
    && action.technology_ids.every(key => next.includes(key)))
}
function ownTechnologyNameForWar(id: string): string {
  const pending = observation.value?.pending_technology_war
  if (!pending || !observation.value) return '空'
  const target = observation.value.players[pending.loser_id].technologies[id]
  if (!target) return '空'
  return Object.values(observation.value.players[pending.winner_id].technologies)
    .find(own => own.kind === target.kind)?.name_zh ?? '空'
}
function warTechnologyIsRemoval(id: string): boolean {
  const pending = observation.value?.pending_technology_war
  if (!pending || !observation.value) return false
  const target = observation.value.players[pending.loser_id].technologies[id]
  if (!target) return false
  return Object.values(observation.value.players[pending.winner_id].technologies)
    .some(own => own.kind === target.kind && own.age >= target.age)
}
watch(() => observation.value?.pending_technology_war?.stage, () => {
  selectedWarTechnologies.value = []
})
function attackChoiceLabel(action: Extract<LegalAction, { type: 'submit_attack_choice' }>): string {
  if (action.choice === 'annex_colony') {
    const defender = observation.value?.players.find(player =>
      player.player_id === observation.value?.pending_attack_choice?.defender_id)
    const colony = defender?.colonies.find(card => card.instance_id === action.instance_id)
    return `夺取殖民地：${colony?.name_zh || colony?.name_en || action.instance_id}`
  }
  if (action.choice === 'kidnap_card') {
    const defender = observation.value?.players.find(player =>
      player.player_id === observation.value?.pending_attack_choice?.defender_id)
    const card = defender?.civil_hand.find(card => card.card_id === action.card_id)
    return `夺取 ${card?.name_zh ?? card?.name_en ?? action.card_id}`
  }
  if (action.choice === 'infiltrate_leader') {
    const defender = observation.value?.players.find(player =>
      player.player_id === observation.value?.pending_attack_choice?.defender_id)
    return `移除领袖 ${defender?.leader?.name_zh ?? ''}`
  }
  if (action.choice === 'infiltrate_wonder') {
    const defender = observation.value?.players.find(player =>
      player.player_id === observation.value?.pending_attack_choice?.defender_id)
    return `移除未完成奇观 ${defender?.unfinished_wonder?.name_zh ?? ''}`
  }
  if (action.choice === 'infiltrate_return_blue') {
    const loss = action.blue_loss
    return `归还蓝箱：银行 ${loss?.from_bank ?? 0}，粮矿 ${loss?.from_technologies.map(([id, count]) =>
      `${currentPlayer.value?.technologies[id]?.name_zh ?? id} ${count}`).join('、') || '无'}`
  }
  if (action.choice === 'plunder') {
    return `夺取 ${action.food_amount ?? 0} 粮食、${action.resource_amount ?? 0} 资源`
  }
  if (action.choice === 'raid_stop') return '不再拆除建筑，结算资源奖励'
  if (action.choice === 'raid_target') {
    const defender = observation.value?.players.find(player =>
      player.player_id === observation.value?.pending_attack_choice?.defender_id)
    return `拆除 ${defender?.technologies[action.technology_id ?? '']?.name_zh ?? action.technology_id} 的一名工人`
  }
  return `失去 ${currentPlayer.value?.technologies[action.technology_id ?? '']?.name_zh ?? action.technology_id} 上的 1 名工人`
}
function eventEffectName(effectId: string): string {
  const cards = [
    observation.value?.pending_event?.card,
    ...(observation.value?.pending_event?.candidates ?? []),
  ]
  return cards.find(card => card?.id === effectId)?.name_zh ?? effectId
}
function eventBuildLabel(effectId: string, technologyName: string): string {
  if (effectId === 'development_of_warfare') return '免费建造 1 个战士'
  if (effectId === 'development_of_religion') return '免费建造 1 座 A 时代寺庙'
  return `不花行动建造 · ${technologyName} · 少付 1 资源`
}
function eventChoiceLabel(action: Extract<LegalAction, { type: 'submit_event_choice' }>): string {
  if (action.choice === 'lose_colony') {
    const colony = currentPlayer.value?.colonies.find(card => card.instance_id === action.instance_id)
    return `独立宣言：失去 ${colony?.name_zh || colony?.name_en || action.instance_id}`
  }
  const name = action.technology_id
    ? currentPlayer.value?.technologies[action.technology_id]?.name_zh
      ?? currentPlayer.value?.civil_hand.find(card => card.card_id === action.technology_id)?.name_zh
      ?? action.technology_id
    : ''
  const choice = action.choice === 'food' ? '获得 2 食物'
    : action.choice === 'resources' ? '获得 2 资源'
    : action.choice === 'pass' ? action.effect_id === 'international_agreement' ? '结束拿牌' : '不执行'
    : action.choice === 'apply' ? '执行效果'
    : action.choice === 'gain_goods' ? `获得 ${action.food_amount ?? 0} 食物、${action.resource_amount ?? 0} 资源`
    : action.choice === 'lose_goods' ? `失去 ${action.food_amount ?? 0} 食物、${action.resource_amount ?? 0} 资源`
    : action.choice === 'lose_population' ? `失去人口 · 撤下 ${name} 的工人`
    : action.choice === 'lose_blue' ? `移除 ${name} 上的 1 个蓝箱`
    : action.choice === 'steal_food' ? '夺取 3 食物'
    : action.choice === 'steal_ore' ? '夺取 3 资源'
    : action.choice === 'steal_science' ? '夺取 3 科技点'
    : action.choice === 'retire_leader' ? '移除过时领袖'
    : action.choice === 'ruin_wonder'
      ? `将 ${currentPlayer.value?.completed_wonders.find(card => action.instance_id?.includes(`-${card.card_id}-`))?.name_zh ?? action.instance_id} 翻为废墟`
    : action.choice === 'discard_military'
      ? `暗弃 ${currentPlayer.value?.military_hand?.find(card => card.instance_id === action.instance_id)?.name_zh ?? '军事牌'}`
    : action.choice === 'destroy_urban'
      ? `摧毁玩家 ${(action.target_player_id ?? 0) + 1} 的 ${observation.value?.players[action.target_player_id ?? 0]?.technologies[action.technology_id ?? '']?.name_zh ?? action.technology_id}`
    : action.choice === 'move_worker'
      ? `从 ${currentPlayer.value?.technologies[action.source_technology_id ?? '']?.name_zh ?? action.source_technology_id} 移至 ${name}`
    : action.choice === 'take_card'
      ? `拿取牌列第 ${(action.slot ?? 0) + 1} 格 · ${observation.value?.civil_row[action.slot ?? 0]?.name_zh ?? '内政牌'}`
    : action.choice === 'destroy' ? `拆除 ${name} 的一座建筑`
    : action.choice === 'increase_population' ? '增加人口 · 少付 1 食物'
    : action.choice === 'build' ? eventBuildLabel(action.effect_id, name)
    : action.choice === 'develop_technology' ? `研发 · ${name} · 少付 1 科技 · 不花白点`
    : action.choice === 'declare_revolution' ? `革命 · ${name} · 少付 1 科技 · 花光白点`
    : action.choice
  const payment = action.payment
    ? ' · 支付后：' + (action.payment.filter(([, count]) => count > 0)
      .map(([id, count]) => `${currentPlayer.value?.technologies[id]?.name_zh ?? id} × ${count}`)
      .join('，') || '无粮矿标记')
    : ''
  return `${eventEffectName(action.effect_id)}：${choice}${payment}${action.use_jobs ? ' · 乔布斯' : ''}`
}
function eventResultLabel(result: EventChoiceResult['choices'][number]): string {
  if (result.choice === 'lose_colony') return `失去殖民地 ${result.instance_id}`
  const effect = result.effect_name_zh || result.effect_id
  const technology = result.technology_id
    ? observation.value?.players[result.player_id]?.technologies[result.technology_id]?.name_zh
      ?? result.technology_id
    : ''
  const action = result.choice === 'food' ? '获得 2 食物'
    : result.choice === 'resources' ? '获得 2 资源'
    : result.choice === 'pass' ? '不执行'
    : result.choice === 'apply' ? '执行效果'
    : result.choice === 'gain_goods' ? `获得 ${result.food_amount ?? 0} 食物、${result.resource_amount ?? 0} 资源`
    : result.choice === 'lose_goods' ? `失去 ${result.food_amount ?? 0} 食物、${result.resource_amount ?? 0} 资源`
    : result.choice === 'lose_population' ? `失去人口 · 撤下 ${technology} 的工人`
    : result.choice === 'lose_blue' ? `移除 ${technology} 上的 1 个蓝箱`
    : result.choice === 'steal_food' ? '夺取 3 食物'
    : result.choice === 'steal_ore' ? '夺取 3 资源'
    : result.choice === 'steal_science' ? '夺取 3 科技点'
    : result.choice === 'retire_leader' ? '移除过时领袖'
    : result.choice === 'ruin_wonder' ? `将奇观 ${result.instance_id ?? ''} 翻为废墟`
    : result.choice === 'discard_military' ? '暗弃 1 张军事牌'
    : result.choice === 'destroy_urban'
      ? `摧毁玩家 ${(result.target_player_id ?? 0) + 1} 的 ${observation.value?.players[result.target_player_id ?? 0]?.technologies[result.technology_id ?? '']?.name_zh ?? result.technology_id}`
    : result.choice === 'move_worker'
      ? `从 ${observation.value?.players[result.player_id]?.technologies[result.source_technology_id ?? '']?.name_zh ?? result.source_technology_id} 移至 ${technology}`
    : result.choice === 'take_card' ? `从牌列第 ${(result.slot ?? 0) + 1} 格拿牌`
    : result.choice === 'destroy' ? `拆除 ${technology} 的一座建筑`
    : result.choice === 'increase_population' ? '增加人口'
    : result.choice === 'build' ? eventBuildLabel(result.effect_id, technology)
    : result.choice === 'develop_technology' ? `研发 · ${technology}`
    : result.choice === 'declare_revolution' ? `革命 · ${technology} · 花光白点`
    : result.choice
  return `${effect} · ${action}`
}
const legalTakeSlots = computed(() => new Set(
  (match.value?.legal_actions ?? [])
    .filter((action): action is Extract<LegalAction, { type: 'take_card' }> => action.type === 'take_card')
    .map(action => action.slot),
))
const takeOptions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'take_card' }> =>
    action.type === 'take_card' && action.slot === selectedTakeSlot.value,
))
const handCardActions = computed(() => (
  (match.value?.legal_actions ?? [])
    .filter((action): action is Extract<LegalAction, {
      type: 'develop_technology' | 'change_government' | 'play_leader' | 'play_action_card'
        | 'play_build_action_card' | 'play_upgrade_action_card'
        | 'play_population_action_card' | 'play_stored_goods_action_card'
        | 'play_reserve_action_card' | 'play_technology_action_card'
        | 'play_wonder_action_card'
    }> => (
      [
        'develop_technology', 'change_government', 'play_leader', 'play_action_card',
        'play_build_action_card', 'play_upgrade_action_card',
        'play_population_action_card', 'play_stored_goods_action_card',
        'play_reserve_action_card', 'play_technology_action_card',
        'play_wonder_action_card',
      ].includes(action.type)
    ))
))
const prepareEventActions = computed(() => (
  (match.value?.legal_actions ?? []).filter(
    (action): action is Extract<LegalAction, { type: 'prepare_event' }> =>
      action.type === 'prepare_event',
  )
))
const playTacticActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'play_tactic' }> => action.type === 'play_tactic',
))
const copyTacticActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'copy_tactic' }> => action.type === 'copy_tactic',
))
const militaryDiscardActions = computed(() => (
  (match.value?.legal_actions ?? []).filter(
    (action): action is Extract<LegalAction, { type: 'discard_military_card' }> =>
      action.type === 'discard_military_card',
  )
))
const wonderActions = computed(() => (
  (match.value?.legal_actions ?? [])
    .filter((action): action is Extract<LegalAction, { type: 'build_wonder' }> => action.type === 'build_wonder')
))
const canEndTurn = computed(() => match.value?.legal_actions.some(action => action.type === 'end_turn') ?? false)
const canSkipPolitics = computed(() => match.value?.legal_actions.some(action => action.type === 'skip_political_action') ?? false)
const saladinChoices = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'choose_saladin_bonus' }> =>
    action.type === 'choose_saladin_bonus',
))
const leaderAbilityActions = computed(() => (match.value?.legal_actions ?? []).filter(
  (action): action is Extract<LegalAction, { type: 'recruit_with_barbarossa' | 'upgrade' | 'choose_churchill_benefit' | 'remove_alexander' | 'use_catherine_ability' | 'colonize_with_columbus' }> =>
    action.type === 'recruit_with_barbarossa' || action.type === 'choose_churchill_benefit'
      || action.type === 'remove_alexander' || action.type === 'use_catherine_ability'
      || action.type === 'colonize_with_columbus'
      || (action.type === 'upgrade' && !!action.use_bach),
))
const wonderAbilityActions = computed(() => (
  (match.value?.legal_actions ?? []).filter(
    (action): action is Extract<LegalAction, { type: 'use_wonder_ability' | 'exchange_wonder_tokens' }> =>
      action.type === 'use_wonder_ability' || action.type === 'exchange_wonder_tokens',
  )
))
const ageLabel = computed(() => {
  const age = observation.value?.current_age ?? 0
  return age === 0 ? 'A' : age === 4 ? 'IV' : ['?', 'I', 'II', 'III'][age]
})

function saveSession(matchId: string, token: string | null) {
  localStorage.setItem(sessionStorageKey, JSON.stringify({ matchId, token }))
  setSeatToken(token)
}

function openExitDialog() {
  exitDialog.value?.showModal()
}

function cancelCardLongPress() {
  if (cardLongPress) window.clearTimeout(cardLongPress.timer)
  cardLongPress = null
}

function startCardLongPress(event: PointerEvent) {
  if (event.pointerType !== 'touch' || !event.isPrimary || cardDetailsDialog.value?.open) return
  const card = event.target instanceof Element
    ? event.target.closest<HTMLElement>('.civil-card, .technology-card') : null
  const description = card?.getAttribute('title') || card?.getAttribute('aria-label')
  if (!card || !description) return
  cancelCardLongPress()
  lastCardTouchAt = Date.now()
  const pointerId = event.pointerId
  const timer = window.setTimeout(() => {
    if (!cardLongPress || cardLongPress.pointerId !== pointerId) return
    cardLongPress.triggered = true
    suppressCardClick = { card, until: Date.now() + 1500 }
    const name = card.querySelector('strong, .military-bonus-name')?.textContent?.trim() || '牌面详情'
    cardDetails.value = {
      name,
      description: description.startsWith(name) ? description.slice(name.length).trim() : description,
    }
    void nextTick(() => {
      if (cardDetails.value && !cardDetailsDialog.value?.open) cardDetailsDialog.value?.showModal()
    })
  }, 550)
  cardLongPress = { pointerId, x: event.clientX, y: event.clientY, card, timer, triggered: false }
}

function moveCardLongPress(event: PointerEvent) {
  if (!cardLongPress || cardLongPress.pointerId !== event.pointerId || cardLongPress.triggered) return
  if (Math.hypot(event.clientX - cardLongPress.x, event.clientY - cardLongPress.y) > 10) {
    cancelCardLongPress()
  }
}

function finishCardLongPress(event: PointerEvent) {
  if (!cardLongPress || cardLongPress.pointerId !== event.pointerId) return
  if (cardLongPress.triggered) {
    suppressCardClick = { card: cardLongPress.card, until: Date.now() + 700 }
  }
  cancelCardLongPress()
}

function preventLongPressCardClick(event: MouseEvent) {
  if (!suppressCardClick || Date.now() > suppressCardClick.until) return
  if (event.target instanceof Element && suppressCardClick.card.contains(event.target)) {
    event.preventDefault()
    event.stopPropagation()
    suppressCardClick = null
  }
}

function preventTouchCardContextMenu(event: MouseEvent) {
  if (Date.now() - lastCardTouchAt < 1500
      && event.target instanceof Element
      && event.target.closest('.civil-card, .technology-card')) event.preventDefault()
}

function closeCardDetails() {
  cardDetailsDialog.value?.close()
  cardDetails.value = null
}

function closeCardDetailsOnBackdrop(event: MouseEvent) {
  if (event.target === cardDetailsDialog.value) closeCardDetails()
}

function requestEndTurn() {
  if (!canAct.value || !canEndTurn.value || !match.value || !currentPlayer.value || busy.value) return
  const player = currentPlayer.value
  const actions = match.value.legal_actions
  const skills: string[] = []
  if (actions.some(action => action.type === 'choose_churchill_benefit')) {
    skills.push('丘吉尔：本回合的免费能力尚未使用')
  }
  if (actions.some(action => action.type === 'use_wonder_ability' && action.wonder_id === 'ocean_liner_service')) {
    skills.push('远洋邮轮：本回合还可免费增加 1 人口')
  }
  if (actions.some(action => action.type === 'play_leader' &&
      (action.use_hammurabi || player.leader?.card_id === 'hammurabi' && player.hammurabi_conversion_available))) {
    skills.push('汉谟拉比：还可用 1 红点支付领袖上任')
  }
  if (!player.faces_uprising && player.corruption === 0 && skills.length === 0) {
    void choose({ type: 'end_turn' })
    return
  }
  endTurnRequest.value = {
    matchId: match.value.match_id,
    viewerId: match.value.viewer_id,
    revision: match.value.revision,
    facesUprising: player.faces_uprising,
    corruption: player.corruption,
    skills,
  }
  endTurnDialog.value?.showModal()
}

function confirmEndTurn() {
  const request = endTurnRequest.value
  endTurnDialog.value?.close()
  endTurnRequest.value = null
  if (request && match.value?.match_id === request.matchId
      && match.value.viewer_id === request.viewerId
      && match.value.revision === request.revision
      && canAct.value && canEndTurn.value && !busy.value) {
    void choose({ type: 'end_turn' })
  }
}

function cancelEndTurn() {
  endTurnDialog.value?.close()
  endTurnRequest.value = null
}

watch(() => match.value?.revision, revision => {
  if (endTurnRequest.value && revision !== endTurnRequest.value.revision) {
    endTurnDialog.value?.close()
    endTurnRequest.value = null
  }
})

function leaveMatch() {
  if (exitDialog.value?.open) exitDialog.value.close()
  if (endTurnDialog.value?.open) endTurnDialog.value.close()
  endTurnRequest.value = null
  localStorage.removeItem(sessionStorageKey)
  setSeatToken(null)
  match.value = null
  showFlemingPeek.value = false
  suppressAutoJoin.value = true
  privacyCover.value = false
  pendingEventReveal = false
  eventDialogShowing.value = false
  lastAutoJoanPeekKey = null
  nostradamusPopupQueue.length = 0
  seenEventIdsByViewer.clear()
  knownEventsDialog.value?.close()
  knownEventsDialogShowing = false
  error.value = ''
}

function returnToLobby() {
  leaveMatch()
  if (localMode) window.location.assign(window.location.pathname)
}

async function loadReplayFile(event: Event) {
  const input = event.target as HTMLInputElement
  const file = input.files?.[0]
  if (!file) return
  input.value = ''
  await perform(async () => {
    const next = await importReplay(await file.text())
    replayState.value = next
    replayFileName.value = file.name
    replayJumpInput.value = next.step
    replayViewerId.value = next.view.viewer_id
    match.value = next.view
    showFinalResults.value = false
  })
}

async function jumpReplay(step: number) {
  const current = replayState.value
  if (!current || !Number.isFinite(step)) return
  await perform(async () => {
    const next = await getReplayStep(current.replay_id, Math.max(0, Math.trunc(step)), replayViewerId.value)
    replayState.value = next
    replayJumpInput.value = next.step
    match.value = next.view
    showFinalResults.value = false
  })
}

function closeReplayView() {
  const id = replayState.value?.replay_id
  if (id) void closeReplay(id).catch(() => { /* The server will evict old replays. */ })
  replayState.value = null
  replayFileName.value = ''
  replayJumpInput.value = 0
  replayViewerId.value = 0
  match.value = null
  showFinalResults.value = false
  error.value = ''
}

async function refreshLobby() {
  if (!account.value || localMode) return
  const next = await getLobby()
  lobby.value = next
  const room = next.rooms.find(item => item.members.some(member => member.user_id === next.user_id))
  if (match.value && platformRoomNumber.value !== null
      && (!room || room.number !== platformRoomNumber.value || room.match_id !== match.value.match_id)) {
    leaveMatch()
    platformRoomNumber.value = null
    error.value = '房间中的对局已解散，已返回大厅。'
    return
  }
  if ((room?.status === 'running' || room?.status === 'finished')
      && room.match_id && room.seat_token && !match.value && !suppressAutoJoin.value) {
    platformRoomNumber.value = room.number
    setSeatToken(room.seat_token)
    match.value = await getMatch(room.match_id)
  }
}

async function authenticateAccount(username: string, password: string, register: boolean) {
  await perform(async () => {
    const next = register ? await registerAccount(username, password) : await loginAccount(username, password)
    account.value = next
    setAccountToken(next.token)
    localStorage.setItem(accountStorageKey, JSON.stringify(next))
    await refreshLobby()
  })
}

async function signOutAccount() {
  await perform(async () => {
    await logoutAccount()
    account.value = null
    lobby.value = null
    setAccountToken(null)
    localStorage.removeItem(accountStorageKey)
  })
}

async function enterPlatformRoom(number: number, password: string, count: number, aiSeats: string[]) {
  await perform(async () => {
    await enterLobbyRoom(number, password, count, aiSeats)
    await refreshLobby()
  })
}

async function leavePlatformRoom(number: number) {
  await perform(async () => {
    await leaveLobbyRoom(number)
    if (platformRoomNumber.value === number) {
      if (match.value) leaveMatch()
      platformRoomNumber.value = null
    }
    await refreshLobby()
  })
}

function requestLeavePlatformRoom(number: number) {
  const room = lobby.value?.rooms.find(item => item.number === number)
  const currentMatchStatus = platformRoomNumber.value === number && match.value
    ? match.value.observation.phase === 'game_over' ? 'finished' : 'running' : null
  const status = currentMatchStatus ?? room?.status
  if (status !== 'running' && status !== 'finished') {
    void leavePlatformRoom(number)
    return
  }
  roomExitMode.value = status
  roomExitTarget.value = number
  roomExitDialog.value?.showModal()
}

function confirmLeavePlatformRoom() {
  const number = roomExitTarget.value
  roomExitDialog.value?.close()
  roomExitTarget.value = null
  if (number !== null) void leavePlatformRoom(number)
}

async function setPlatformReady(number: number, ready: boolean) {
  await perform(async () => {
    await readyLobbyRoom(number, ready)
    await refreshLobby()
  })
}

async function resumePlatformRoom(number: number) {
  suppressAutoJoin.value = false
  platformRoomNumber.value = number
  await perform(refreshLobby)
}

async function beginMatch(mode: 'hotseat' | 'seated') {
  await perform(async () => {
    setSeatToken(null)
    const next = await createMatch(playerCount.value, seats.value, seed.value, mode)
    saveSession(next.match_id, next.seat_token ?? null)
    match.value = next
    selectedTakeSlot.value = null
    selectedDefenseIds.value = []
    selectedDefenseHimejiUnitId.value = null
    privacyCover.value = false
  })
}

async function joinRoom() {
  await perform(async () => {
    setSeatToken(null)
    const next = await joinMatch(joinCode.value.trim(), joinSeat.value - 1)
    saveSession(next.match_id, next.seat_token ?? null)
    match.value = next
    privacyCover.value = false
  })
}

onMounted(() => {
  if (replayPage) return
  void refreshModels()
  window.addEventListener('focus', refreshModels)
  if (!localMode) {
    const storedAccount = localStorage.getItem(accountStorageKey)
    if (storedAccount) {
      try {
        const session = JSON.parse(storedAccount) as AccountSession
        setAccountToken(session.token)
        account.value = session
        void refreshLobby().catch(caught => {
          if (caught instanceof ApiError && caught.status === 401) {
            account.value = null
            lobby.value = null
            setAccountToken(null)
            localStorage.removeItem(accountStorageKey)
          } else {
            error.value = '暂时无法连接大厅，正在重试。'
          }
        })
      } catch { localStorage.removeItem(accountStorageKey) }
    }
  }
  const stored = localMode ? localStorage.getItem(sessionStorageKey) : null
  if (stored) {
    try {
      const session = JSON.parse(stored) as { matchId: string; token: string | null }
      setSeatToken(session.token)
      void getMatch(session.matchId).then(next => {
        if (!match.value && next && localStorage.getItem(sessionStorageKey) === stored) match.value = next
      }).catch(caught => {
        if (!match.value) {
          localStorage.removeItem(sessionStorageKey)
          setSeatToken(null)
          error.value = caught instanceof Error ? caught.message : String(caught)
        }
      })
    } catch { leaveMatch() }
  }
  pollTimer = window.setInterval(() => {
    if (!localMode && account.value) void refreshLobby().then(() => {
      if (error.value === '暂时无法连接大厅，正在重试。') error.value = ''
    }).catch(caught => {
      if (caught instanceof ApiError && caught.status === 401) {
        account.value = null
        lobby.value = null
        setAccountToken(null)
        localStorage.removeItem(accountStorageKey)
      }
    })
    const current = match.value
    if (!current || busy.value) return
    void getMatch(current.match_id, current.revision).then(next => {
      if (next && match.value?.match_id === next.match_id && next.revision > match.value.revision) {
        applyView(next)
      }
    }).catch(() => { /* A transient connection failure leaves the last view visible. */ })
  }, 1200)
})
onUnmounted(() => {
  window.removeEventListener('focus', refreshModels)
  window.clearInterval(pollTimer)
  cancelCardLongPress()
})

function openMilitaryCatalog() {
  if (observation.value) militaryCatalogDialog.value?.open(
    observation.value.players.length, observation.value.discarded_military_counts,
  )
}

function openCivilCatalog() {
  if (match.value) civilCatalogDialog.value?.open(match.value.match_id,
    replayState.value ? { step: replayState.value.step, viewerId: replayViewerId.value } : undefined)
}

function openTactics() {
  tacticsDialog.value?.open()
}

async function openCurrentEvents() {
  if (!observation.value) return
  eventDialogShowing.value = true
  await nextTick()
  currentEventsDialog.value?.open()
}

function onCurrentEventsClosed() {
  eventDialogShowing.value = false
  showJoanPeekIfReady()
  showNostradamusIfReady()
}

async function openFutureEvents() {
  if (!observation.value) return
  knownEventsDialogShowing = true
  await nextTick()
  knownEventsDialog.value?.open()
}

function onKnownEventsClosed() {
  knownEventsDialogShowing = false
  showNostradamusIfReady()
}

function showNostradamusIfReady() {
  if (!nostradamusPopupQueue.length || privacyCover.value || pendingEventReveal
      || eventDialogShowing.value || knownEventsDialogShowing || showFinalResults.value) return
  const card = nostradamusPopupQueue.shift()!
  knownEventsDialogShowing = true
  void nextTick(() => knownEventsDialog.value?.open(card))
}

async function openJoanPeek() {
  if (!observation.value?.joan_peek_card || privacyCover.value) return
  await nextTick()
  if (observation.value?.joan_peek_card && !privacyCover.value) joanPeekDialog.value?.open()
}

function showJoanPeekIfReady() {
  const view = match.value
  if (!view?.observation.joan_peek_card || view.observation.joan_peek_epoch === null
      || privacyCover.value || isAiTurn.value || pendingEventReveal || eventDialogShowing.value) return
  const key = `${view.match_id}:${view.viewer_id}:${view.observation.joan_peek_epoch}`
  if (key === lastAutoJoanPeekKey) return
  lastAutoJoanPeekKey = key
  void openJoanPeek()
}

watch(match, (next, previous) => {
  if (previous && (!next || next.match_id !== previous.match_id
      || next.viewer_id !== previous.viewer_id)) {
    showFlemingPeek.value = false
    nostradamusPopupQueue.length = 0
    knownEventsDialog.value?.close()
    knownEventsDialogShowing = false
  }
  if (next && !previous && next.play_mode === 'hotseat' && next.observation.joan_peek_card) {
    privacyCover.value = true
  }
  if (!observation.value?.joan_peek_card) joanPeekDialog.value?.close()
  if (next) {
    const key = `${next.match_id}:${next.viewer_id}`
    const seen = next.observation.nostradamus_seen_events
    const previousIds = seenEventIdsByViewer.get(key)
    if (previousIds) {
      nostradamusPopupQueue.push(...seen
        .filter(event => !previousIds.has(event.card.instance_id))
        .map(event => event.card))
    }
    seenEventIdsByViewer.set(key, new Set(seen.map(event => event.card.instance_id)))
  }
  showJoanPeekIfReady()
  showNostradamusIfReady()
})

function applyView(next: MatchView, previousPlayer?: number) {
  const previousPastCount = match.value?.observation.past_events.length ?? 0
  const oldViewer = previousPlayer ?? match.value?.viewer_id
  const changedViewer = oldViewer !== undefined && oldViewer !== next.viewer_id
  if (changedViewer) {
    showFlemingPeek.value = false
    nostradamusPopupQueue.length = 0
    knownEventsDialog.value?.close()
    knownEventsDialogShowing = false
  }
  match.value = next
  selectedTakeSlot.value = null
  selectedDefenseIds.value = []
  selectedDefenseHimejiUnitId.value = null
  if (next.play_mode === 'hotseat' && changedViewer && next.legal_actions.length > 0
      && next.observation.phase !== 'game_over') {
    privacyCover.value = true
  }
  if (next.observation.past_events.length > previousPastCount) pendingEventReveal = true
  showPendingEventIfReady()
}

function showPendingEventIfReady() {
  if (observation.value?.phase === 'game_over') {
    pendingEventReveal = false
    return
  }
  if (!isAiTurn.value && !privacyCover.value && !observation.value?.pending_event && pendingEventReveal) {
    pendingEventReveal = false
    void openCurrentEvents()
  }
}

function acceptPrivacyCover() {
  privacyCover.value = false
  showPendingEventIfReady()
  showJoanPeekIfReady()
  showNostradamusIfReady()
}

async function downloadRecord() {
  if (!match.value || recordBusy.value || observation.value?.phase !== 'game_over') return
  recordBusy.value = true
  recordError.value = ''
  try {
    const matchId = match.value.match_id
    const hideNames = hideRecordNames.value
    const { jsonl } = await getMatchRecord(matchId, hideNames)
    const url = URL.createObjectURL(new Blob([jsonl], { type: 'application/x-ndjson;charset=utf-8' }))
    const link = document.createElement('a')
    link.href = url
    link.download = hideNames ? 'tta-replay.jsonl' : `tta-${matchId}.jsonl`
    document.body.appendChild(link)
    link.click()
    link.remove()
    window.setTimeout(() => URL.revokeObjectURL(url), 0)
  } catch (caught) {
    recordError.value = caught instanceof Error ? caught.message : String(caught)
  } finally {
    recordBusy.value = false
  }
}

async function perform(operation: () => Promise<void>) {
  if (busy.value) return
  busy.value = true
  error.value = ''
  try {
    await operation()
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : String(caught)
  } finally {
    busy.value = false
  }
}

async function choose(action: LegalAction) {
  if (!canAct.value || !match.value) return
  const current = match.value.viewer_id
  await perform(async () => {
    const next = await submitAction(match.value!.match_id, current, action)
    applyView(next, current)
    if (action.type === 'peek_fleming_hand' && next.viewer_id === current
        && next.observation.fleming_last_peek && !privacyCover.value) {
      showFlemingPeek.value = true
    }
  })
}

async function takeCard(slot: number) {
  const options = match.value?.legal_actions.filter(
    action => action.type === 'take_card' && action.slot === slot,
  ) ?? []
  if (options.length === 1) await choose(options[0])
  else if (options.length > 1) selectedTakeSlot.value = selectedTakeSlot.value === slot ? null : slot
}

async function undoLast() {
  if (!match.value) return
  const current = match.value.viewer_id
  await perform(async () => {
    match.value = await undo(match.value!.match_id, current)
    selectedTakeSlot.value = null
    selectedDefenseIds.value = []
    selectedDefenseHimejiUnitId.value = null
  })
}

</script>

<template>
  <main v-if="replayPage && !match" class="setup-screen">
    <section class="setup-card replay-import-card">
      <span class="eyebrow">历史巨轮 · 对局回放</span>
      <h1>载入 JSONL 回放</h1>
      <p>选择本机保存的对局记录，逐步查看棋盘与双方行动。</p>
      <label>对局记录<input type="file" accept=".jsonl,application/x-ndjson,text/plain"
        :disabled="busy" @change="loadReplayFile" /></label>
      <p v-if="busy">正在载入回放…</p>
      <p v-if="error" class="error-message">{{ error }}</p>
      <a class="lobby-local-link" href="/">返回首页</a>
    </section>
  </main>
  <LobbyPanel v-else-if="!match && !localMode" :account="account" :lobby="lobby" :busy="busy" :error="error"
    :catalog="catalog" :catalog-error="catalogError" @refresh-models="refreshModels"
    @authenticate="authenticateAccount" @logout="signOutAccount" @enter="enterPlatformRoom"
    @leave="requestLeavePlatformRoom" @ready="setPlatformReady" @resume="resumePlatformRoom" />
  <main v-else-if="!match" class="setup-screen">
    <section class="setup-card">
      <span class="eyebrow">历史巨轮 · 本地对局</span>
      <h1>本机热座</h1>
      <a class="lobby-local-link" href="/">返回联机大厅</a>
      <a class="lobby-local-link" href="/?replay=1">载入对局回放</a>
      <fieldset class="seat-buttons"><legend>玩家人数</legend>
        <button v-for="count in [2, 3, 4]" :key="count" type="button" :aria-pressed="playerCount === count"
          @click="playerCount = count">{{ count }} 人</button>
      </fieldset>
      <SeatButtons v-for="(_, index) in seats" :key="index" v-model="seats[index]"
        :label="`玩家 ${index + 1}`" human :count="playerCount" :catalog="catalog" />
      <ModelFolder :catalog="catalog" :error="catalogError" @refresh="refreshModels" />

      <label>
        随机种子
        <input v-model.number="seed" type="number" />
      </label>
      <button class="primary" type="button" :disabled="busy" @click="beginMatch('hotseat')">
        {{ busy ? '正在准备…' : '开始热座对局' }}
      </button>
      <p v-if="error" class="error-message">{{ error }}</p>
    </section>
    <details class="setup-card setup-join local-test-panel">
      <summary>双浏览器独立座位测试</summary>
      <p>仅用于本地测试：在一个浏览器新建对局，另一个浏览器用对局码领取真人座位。刷新页面会自动恢复当前座位。</p>
      <button type="button" :disabled="busy" @click="beginMatch('seated')">新建双浏览器测试对局</button>
      <label>对局码<input v-model.trim="joinCode" autocomplete="off" /></label>
      <label>座位编号（从 1 开始）<input v-model.number="joinSeat" type="number" min="1" max="4" /></label>
      <button type="button" :disabled="busy || !joinCode" @click="joinRoom">领取未占用座位</button>
    </details>
  </main>

  <main v-else-if="observation && currentPlayer" class="game-table"
    @pointerdown.capture="startCardLongPress"
    @pointermove.capture="moveCardLongPress"
    @pointerup.capture="finishCardLongPress"
    @pointercancel.capture="finishCardLongPress"
    @click.capture="preventLongPressCardClick"
    @contextmenu.capture="preventTouchCardContextMenu">
    <div class="match-sticky-header">
      <header class="top-bar">
        <div class="brand-block">
          <span class="eyebrow">历史巨轮</span>
          <strong>时代 {{ ageLabel }}</strong>
        </div>
        <div class="turn-block">
          <span>{{ match.play_mode === 'seated' ? '我的座位' : '当前玩家' }}</span>
          <b>{{ playerLabel(match.viewer_id) }} <small class="player-order">顺位 {{ match.viewer_id + 1 }}</small></b>
          <em>当前操作：{{ playerLabel(observation.current_player) }}</em>
        </div>
        <div class="phase-block">
          <span>阶段</span>
          <b>{{ phaseNames[observation.phase] ?? observation.phase }}</b>
          <small v-if="observation.nobel_prize_established" title="任一文明单回合研发至少2项科技，回合结束获得4文化">诺贝尔奖 · 已设立</small>
          <small v-if="observation.olympics_active_player_id !== null" title="举办者下回合开始前，宣告战争或侵略的玩家失去至多8文化">奥运会进行中 · {{ playerLabel(observation.olympics_active_player_id) }}</small>
        </div>
        <div class="top-actions">
          <button v-if="observation.fleming_last_peek" type="button"
            @click="showFlemingPeek = true">弗莱明记录</button>
          <button v-if="!replayPage" type="button" :disabled="busy || !match.can_undo" @click="undoLast">↶ 回退</button>
          <button
            v-if="!replayPage && canSkipPolitics"
            class="end-turn"
            type="button"
            :disabled="busy || !canAct"
            @click="choose({ type: 'skip_political_action' })"
          >跳过政治行动 →</button>
          <button
            v-if="!replayPage"
            class="end-turn"
            type="button"
            :disabled="busy || !canAct || !canEndTurn"
            @click="requestEndTurn"
          >
            结束回合 →
          </button>
        </div>
      </header>
      <div class="score-summary-row">
        <ScoreSummary
          :players="observation.players"
          :current-player="observation.current_player"
          :starting-player="observation.starting_player"
          :player-names="match.player_names"
        />
        <button class="action-log-button" type="button" @click="actionLogDialog?.open()">日志</button>
        <button v-if="observation.phase === 'game_over'" class="action-log-button" type="button"
          @click="showFinalResults = true">查看终局结算</button>
      </div>
    </div>

    <section v-if="replayPage && replayState" class="replay-toolbar" aria-label="回放控制">
      <strong>{{ replayFileName }}</strong>
      <span>第 {{ replayState.step }} / {{ replayState.total_steps }} 步</span>
      <button type="button" :disabled="busy || replayState.step === 0"
        @click="jumpReplay(replayState.step - 1)">上一步</button>
      <button type="button" :disabled="busy || replayState.step >= replayState.total_steps"
        @click="jumpReplay(replayState.step + 1)">下一步</button>
      <label>跳到第 <input v-model.number="replayJumpInput" type="number" min="0"
        @keyup.enter="jumpReplay(replayJumpInput)" /> 步</label>
      <button type="button" :disabled="busy" @click="jumpReplay(replayJumpInput)">跳转</button>
      <label>查看 <select v-model.number="replayViewerId" :disabled="busy" @change="jumpReplay(replayState.step)">
        <option v-for="(_, index) in observation.players" :key="index" :value="index">{{ playerLabel(index) }}</option>
      </select></label>
      <button type="button" @click="closeReplayView">退出回放</button>
    </section>

    <section class="room-info">
      <template v-if="replayPage">
        <strong>只读回放</strong>
        <span>当前行动：{{ playerLabel(observation.current_player) }}</span>
      </template>
      <template v-else-if="platformRoomNumber !== null">
        <strong>房间 {{ platformRoomNumber }}</strong>
      </template>
      <template v-else-if="match.play_mode === 'seated'">
        <strong>对局码：{{ match.match_id }}</strong>
        <span v-for="(seat, index) in match.seat_types" :key="index">
          玩家 {{ index + 1 }}：{{ seat === 'human' ? match.seat_claimed[index] ? '已领取' : '待领取' : playerLabel(index) }}
        </span>
      </template>
      <strong v-else>本机热座</strong>
      <details v-if="!replayPage" class="match-options">
        <summary>对局选项</summary>
        <button type="button" :disabled="busy" @click="observation.phase === 'game_over' ? returnToLobby() : openExitDialog()">
          {{ observation.phase === 'game_over' || platformRoomNumber !== null ? '返回大厅' : '退出游戏' }}
        </button>
        <button v-if="platformRoomNumber !== null" type="button" :disabled="busy"
          @click="requestLeavePlatformRoom(platformRoomNumber)">
          {{ observation.phase === 'game_over' ? '退出房间' : '退出房间并解散对局' }}
        </button>
      </details>
    </section>
    <dialog ref="exitDialog" class="exit-game-dialog">
      <h2>退出当前对局？</h2>
      <p v-if="platformRoomNumber !== null">将返回大厅；对局仍会继续，之后可从房间重新进入。</p>
      <p v-else>将返回本地设置页，并清除本浏览器的自动恢复记录。{{ match.play_mode === 'seated' ? '双浏览器测试对局仍会继续，已退出的座位无法在此重新领取。' : '退出热座后无法从页面恢复当前对局。' }}</p>
      <div class="exit-game-actions">
        <button type="button" @click="exitDialog?.close()">继续游戏</button>
        <button type="button" class="exit-game-confirm" @click="leaveMatch">确认退出</button>
      </div>
    </dialog>
    <dialog ref="cardDetailsDialog" class="card-details-dialog"
      @cancel="cardDetails = null" @click="closeCardDetailsOnBackdrop">
      <div class="dialog-heading">
        <h2>{{ cardDetails?.name }}</h2>
        <button type="button" aria-label="关闭牌面详情" @click="closeCardDetails">×</button>
      </div>
      <p>{{ cardDetails?.description }}</p>
    </dialog>
    <dialog ref="endTurnDialog" class="exit-game-dialog" @cancel="endTurnRequest = null">
      <h2>你确定现在结束回合吗？</h2>
      <p v-if="endTurnRequest?.facesUprising">你即将经历一场起义。</p>
      <p v-else-if="endTurnRequest?.corruption">你即将因为腐败损失 {{ endTurnRequest.corruption }} 资源。</p>
      <p v-for="skill in endTurnRequest?.skills ?? []" :key="skill">{{ skill }}。结束回合将跳过它。</p>
      <div class="exit-game-actions">
        <button type="button" @click="cancelEndTurn">继续行动</button>
        <button type="button" class="exit-game-confirm" :disabled="busy" @click="confirmEndTurn">确认结束回合</button>
      </div>
    </dialog>
    <ActionLogDialog ref="actionLogDialog" :entries="observation.action_log" :player-names="match.player_names" />

    <p v-if="error" class="error-banner">{{ error }}</p>

    <div v-if="isAiTurn" class="ai-turn-status" role="status" aria-live="polite">
      <strong>{{ playerLabel(observation.current_player) }} 正在行动</strong>
      <span>{{ latestAiAction || '正在思考下一步…' }}</span>
    </div>
    <div v-if="observation.phase === 'saladin_choice'" class="card-action-picker">
      <strong>萨拉丁：回合产出已结算，请选择持续效果</strong>
      <button v-for="action in saladinChoices" :key="action.bonus" type="button"
        :disabled="busy || !canAct" @click="choose(action)">
        {{ action.bonus === 'strength' ? '军力 +2' : '内政行动点 +1' }}
      </button>
    </div>

    <CivilRow
      :cards="observation.civil_row"
      :costs="observation.civil_row_costs"
      :legal-slots="legalTakeSlots"
      :current-age="observation.current_age"
      :civil-deck-count="observation.civil_deck_count"
      :military-deck-count="observation.military_deck_count"
      :current-event-count="observation.current_event_count"
      :current-events-by-age="observation.current_events_by_age"
      :future-event-count="observation.future_event_count"
      :future-events-by-age="observation.future_events_by_age"
      :common-tactic-count="observation.common_tactics.length"
      @take="takeCard"
      @open-military-catalog="openMilitaryCatalog"
      @open-civil-catalog="openCivilCatalog"
      @open-tactics="openTactics"
      @open-current-events="openCurrentEvents"
      @open-future-events="openFutureEvents"
    />
    <MilitaryCatalogDialog ref="militaryCatalogDialog" />
    <CurrentEventsDialog ref="currentEventsDialog"
      :latest-revealed-event="observation.latest_revealed_event"
      :latest-result-text="latestColonizationSummary"
      :current-events-by-age="observation.current_events_by_age"
      :origin-snapshot="observation.current_event_origin_snapshot"
      :revealed-since-shuffle="observation.current_event_revealed_since_shuffle"
      :player-names="match.player_names"
      :past-event-count="observation.past_events.length"
      :known-current-events="knownCurrentEventCards"
      @closed="onCurrentEventsClosed"
      />
    <JoanPeekDialog ref="joanPeekDialog" :card="observation.joan_peek_card" />
    <KnownEventsDialog ref="knownEventsDialog"
      :seen-events="observation.nostradamus_seen_events"
      :future-event-count="observation.future_event_count"
      :future-event-origins-by-age="observation.future_event_origins_by_age"
      :player-names="match.player_names"
      @closed="onKnownEventsClosed" />
    <CivilCatalogDialog ref="civilCatalogDialog" />
    <TacticsDialog ref="tacticsDialog"
      :common-tactics="observation.common_tactics"
      :players="observation.players"
      :player-names="match.player_names"
      :copy-tactic-actions="copyTacticActions"
      :busy="busy" :can-act="canAct"
      @copy-tactic="choose" />
    <section v-if="observation.pending_himeji_war" class="card-action-picker aggression-defense-panel">
      <strong>姬路城：结算战争时选择牺牲单位</strong>
      <MilitaryCardFace :card="observation.pending_himeji_war.card" />
      <p>{{ playerLabel(observation.pending_himeji_war.attacker_id) }} 进攻；{{ playerLabel(observation.pending_himeji_war.defender_id) }} 防守。进攻方选中单位可获得 3 文化，防守方另加 3 军力；所选单位结算后返回黄银行。</p>
      <div v-if="canAct" class="aggression-defense-controls">
        <button v-for="action in himejiWarActions" :key="action.technology_id ?? 'skip'"
          type="button" :disabled="busy" @click="choose(action)">
          {{ action.technology_id ? `牺牲 ${currentPlayer.technologies[action.technology_id]?.name_zh ?? action.technology_id}` : '不使用姬路城' }}
        </button>
      </div>
    </section>
    <section v-if="observation.pending_wars.length" class="card-action-picker aggression-defense-panel">
      <strong>待结算战争</strong>
      <div v-for="war in observation.pending_wars" :key="war.instance_id">
        <MilitaryCardFace :card="war.card" />
        <p>{{ playerLabel(war.attacker_id) }} 向 {{ playerLabel(war.defender_id) }} 宣战；将在进攻方下回合开始时比较军力。</p>
        <p v-if="war.happiness_penalty">混合战争：双方从宣战起各少 {{ war.happiness_penalty }} 幸福，结算战争后恢复。</p>
      </div>
    </section>
    <p v-if="observation.last_war_result" class="aggression-outcome">
      {{ observation.last_war_result.card.name_zh || observation.last_war_result.card.name_en }}：
      {{ observation.last_war_result.winner_id === null ? '双方军力相同，无胜者' : '玩家 ' + (observation.last_war_result.winner_id + 1) + ' 获胜，领先 ' + observation.last_war_result.strength_difference + ' 军力' }}。
      <template v-if="observation.last_war_result.transfer_amount !== undefined">
        从败方夺取 {{ observation.last_war_result.transfer_amount }} 文化。
      </template>
      <template v-else-if="observation.last_war_result.yellow_tokens_transferred !== undefined">
        从败方黄银行取得 {{ observation.last_war_result.yellow_tokens_transferred }} 枚黄标。
      </template>
      <template v-else-if="observation.last_war_result.science_transferred !== undefined">
        从败方夺取 {{ observation.last_war_result.science_transferred }} 科技点
        <template v-if="observation.last_war_result.stolen_technology_names?.length">
          ，并夺取 {{ observation.last_war_result.stolen_technology_names.join('、') }}
        </template>
        <template v-if="observation.last_war_result.destroyed_technology_names?.length">
          ，移除败方的 {{ observation.last_war_result.destroyed_technology_names.join('、') }}
        </template>。
      </template>
      <template v-else-if="observation.last_war_result.winner_id !== null">
        牌面收益与损失尚未结算。
      </template>
      <template v-if="observation.last_war_result.happiness_penalty">
        双方的临时 −{{ observation.last_war_result.happiness_penalty }} 幸福已结束。
      </template>
    </p>
    <section v-if="observation.pending_technology_war" class="card-action-picker technology-war-panel">
      <strong>科技战争：{{ playerLabel(observation.pending_technology_war.winner_id) }} 选择战利品</strong>
      <template v-if="observation.pending_technology_war.stage === 'winner_choice'">
        <p>军力差提供 {{ observation.pending_technology_war.science_limit }} 科技额度；剩余 {{ technologyWarRemaining }}。
          确定后实际夺取至多 {{ Math.min(technologyWarRemaining, observation.players[observation.pending_technology_war.loser_id].science) }} 科技点。</p>
        <div class="technology-war-headings"><strong>己方</strong><strong>对方</strong></div>
        <div v-for="id in technologyWarCandidates" :key="id" class="technology-war-row">
          <template v-if="selectedWarTechnologies.includes(id)">
            <button class="technology-war-slot" type="button" :disabled="busy || !canAct"
              @click="toggleWarTechnology(id)">
              <strong>{{ warTechnologyIsRemoval(id) ? ownTechnologyNameForWar(id) : observation.players[observation.pending_technology_war.loser_id].technologies[id]?.name_zh }}</strong>
              <small>{{ warTechnologyIsRemoval(id)
                ? `保留己方科技；移除对方的 ${observation.players[observation.pending_technology_war.loser_id].technologies[id]?.name_zh}`
                : ownTechnologyNameForWar(id) === '空' ? '新增' : `替换 ${ownTechnologyNameForWar(id)}` }}；点击放回右侧</small>
            </button>
            <div class="technology-war-slot">空</div>
          </template>
          <template v-else>
            <div class="technology-war-slot">{{ ownTechnologyNameForWar(id) }}</div>
            <button class="technology-war-slot" type="button" :disabled="busy || !canAct || !canToggleWarTechnology(id)"
              @click="toggleWarTechnology(id)">
              {{ observation.players[observation.pending_technology_war.loser_id].technologies[id]?.name_zh }}
              · {{ observation.players[observation.pending_technology_war.loser_id].technologies[id]?.research_cost }} 科技
            </button>
          </template>
        </div>
        <button type="button" :disabled="busy || !canAct || !selectedTechnologyWarAction"
          @click="selectedTechnologyWarAction && choose(selectedTechnologyWarAction)">确定掠夺方案</button>
      </template>
      <template v-else>
        <p>败方选择如何退还被夺特殊科技提供的蓝箱；胜方已选的科技：{{ observation.pending_technology_war.technology_ids?.join('、') }}。</p>
        <button v-for="action in technologyWarActions" :key="JSON.stringify(action)" type="button"
          :disabled="busy || !canAct" @click="choose(action)">
          银行退 {{ action.blue_loss?.from_bank ?? 0 }}；粮矿退 {{ action.blue_loss?.from_technologies.map(([id, count]) =>
            `${currentPlayer?.technologies[id]?.name_zh ?? id} ${count}`).join('、') || '无' }}
        </button>
      </template>
    </section>
    <div v-if="observation.pending_pact" class="card-action-picker aggression-defense-panel">
      <strong>{{ playerLabel(observation.pending_pact.proposer_id) }} 向 {{ playerLabel(observation.pending_pact.target_player_id) }} 提出条约</strong>
      <MilitaryCardFace :card="observation.pending_pact.card" />
      <p>A 方：{{ playerLabel(observation.pending_pact.a_player_id) }}；B 方：{{ playerLabel(observation.pending_pact.b_player_id) }}。接受后条约立即生效。</p>
      <div class="aggression-defense-controls">
        <button type="button" :disabled="busy || !canAct" @click="choose({ type: 'respond_pact', accept: true })">同意</button>
        <button type="button" :disabled="busy || !canAct" @click="choose({ type: 'respond_pact', accept: false })">拒绝</button>
      </div>
    </div>
    <section v-if="observation.active_pacts.length" class="card-action-picker aggression-defense-panel">
      <strong>生效中的条约</strong>
      <div v-for="pact in observation.active_pacts" :key="pact.instance_id" class="active-pact-entry">
        <button type="button" class="active-pact-select"
          :aria-expanded="selectedPactId === pact.instance_id"
          @click="selectedPactId = selectedPactId === pact.instance_id ? null : pact.instance_id">
          <MilitaryCardFace :card="pact.card" />
        </button>
        <p>提出者：{{ playerLabel(pact.proposer_id) }}；A 方：{{ playerLabel(pact.a_player_id) }}；B 方：{{ playerLabel(pact.b_player_id) }}</p>
        <template v-if="pact.card.id === 'trade_routes_agreement'">
          <p>A 方：{{ pact.exchange_used_player_ids?.includes(pact.a_player_id) ? '本回合已使用' : '本回合未使用' }}；
            B 方：{{ pact.exchange_used_player_ids?.includes(pact.b_player_id) ? '本回合已使用' : '本回合未使用' }}</p>
        </template>
        <div v-if="selectedPactId === pact.instance_id" class="active-pact-controls">
          <template v-if="pact.card.id === 'trade_routes_agreement'">
            <p>A 方可用 1 粮换 1 矿；B 方可用 1 矿换 1 粮。双方各限每回合一次，不花行动点。</p>
            <button v-if="match.viewer_id === pact.a_player_id || match.viewer_id === pact.b_player_id"
              type="button" :disabled="busy || !canAct || !exchangePactActions.some(item => item.proposer_id === pact.proposer_id)"
              @click="choose(exchangePactActions.find(item => item.proposer_id === pact.proposer_id)!)">
              {{ pact.exchange_used_player_ids?.includes(match.viewer_id) ? '本回合已使用'
                : exchangePactActions.some(item => item.proposer_id === pact.proposer_id)
                  ? (match.viewer_id === pact.a_player_id ? '使用：1 粮换 1 矿' : '使用：1 矿换 1 粮')
                  : '本回合未使用（当前无法兑换）' }}
            </button>
          </template>
          <button v-for="action in cancelPactActions.filter(item => item.proposer_id === pact.proposer_id)"
            :key="action.proposer_id" type="button" :disabled="busy || !canAct"
            @click="choose(action)">解除条约</button>
        </div>
      </div>
    </section>
    <p v-if="observation.last_pact_result && observation.phase === 'civil_action'" class="aggression-outcome">
      {{ observation.last_pact_result.card.name_zh || observation.last_pact_result.card.name_en }}：
      {{ observation.last_pact_result.accepted ? '已同意' : '已拒绝，条约牌回到提出者手牌' }}。
      接受的条约已生效。
    </p>
    <div v-if="observation.pending_colonization" class="card-action-picker aggression-defense-panel">
      <strong>殖民竞拍 · {{ observation.pending_colonization.card.name_zh || observation.pending_colonization.card.name_en }}</strong>
      <div class="event-choice-card">
        <MilitaryCardFace :card="observation.pending_colonization.card" />
      </div>
      <p>当前报价 {{ observation.pending_colonization.bid }}；领投玩家：{{ observation.pending_colonization.winner_id === null ? '无' : `玩家 ${observation.pending_colonization.winner_id + 1}` }}。</p>
      <template v-if="canAct && observation.phase === 'colonization_bid'">
        <label v-if="colonyBidActions.length">报价
          <select v-model.number="selectedColonyBid">
            <option v-for="action in colonyBidActions" :key="action.amount" :value="action.amount">{{ action.amount }}</option>
          </select>
        </label>
        <div class="aggression-defense-controls">
          <button v-if="selectedColonyBidAction" type="button" :disabled="busy" @click="choose(selectedColonyBidAction)">叫价</button>
          <button type="button" :disabled="busy" @click="choose({ type: 'pass_colony' })">放弃竞拍</button>
        </div>
      </template>
      <template v-if="canAct && observation.phase === 'colonization_send'">
        <p>至少派出 1 个单位；牺牲的黄点返回黄银行，使用的奖励卡公开弃置。</p>
        <label v-if="colonySendActions.length">派兵方案
          <select v-model.number="selectedColonyForce">
            <option v-for="(action, index) in colonySendActions" :key="index" :value="index">{{ colonyForceLabel(action) }}</option>
          </select>
        </label>
        <button v-if="selectedColonySendAction" type="button" :disabled="busy" @click="choose(selectedColonySendAction)">确认派兵</button>
      </template>
      <div v-if="canAct && observation.phase === 'colonization_reward'" class="aggression-defense-controls">
        <button v-for="action in colonyRewardActions" :key="action.kind" type="button" :disabled="busy"
          @click="choose(action)">选择 {{ { science: '4 科技', ore: '5 矿石', food: '6 粮食', culture: '7 文化' }[action.kind] }}</button>
      </div>
    </div>
    <div v-if="observation.pending_aggression" class="card-action-picker aggression-defense-panel">
      <strong>{{ playerLabel(observation.pending_aggression.attacker_id) }} 向 {{ playerLabel(observation.pending_aggression.defender_id) }} 发起侵略</strong>
      <MilitaryCardFace :card="observation.pending_aggression.card" />
      <p>进攻方军力 {{ observation.pending_aggression.attacker_strength }}；防守军力 {{ observation.pending_aggression.defender_strength }}（含适用的临时加成）。最多使用 {{ currentPlayer.military_actions }} 张军事牌。</p>
      <div v-if="canAct" class="aggression-defense-options">
        <label v-for="card in currentPlayer.military_hand ?? []" :key="card.instance_id">
          <input type="checkbox" :checked="selectedDefenseIds.includes(card.instance_id)" @change="toggleDefenseCard(card.instance_id)" />
          {{ card.name_zh || card.name_en }}（防御 +{{ card.kind === 'bonus' ? card.bonus_strength : 1 }}）
        </label>
      </div>
      <p v-if="!defenseActions.length">现有手牌无法防住这次侵略。</p>
      <div v-if="canAct" class="aggression-defense-controls">
        <button type="button" :disabled="busy || !selectedDefenseAction || !canAct"
          @click="selectedDefenseAction && choose(selectedDefenseAction)">打出所选牌，防御成功</button>
        <button type="button" :disabled="busy || !canAct"
          @click="choose({ type: 'concede_aggression' })">放弃防御，侵略成功</button>
      </div>
    </div>
    <p v-if="observation.phase === 'blue_token_return' && observation.pending_blue_token_returns.length"
      class="aggression-outcome">
      {{ playerLabel(observation.pending_blue_token_returns[0].player_id) }} 需要归还
      {{ observation.pending_blue_token_returns[0].amount }} 个蓝箱；请在合法行动中选择退箱位置。
    </p>
    <div v-if="observation.pending_attack_choice" class="card-action-picker aggression-defense-panel">
      <strong>{{ playerLabel(observation.pending_attack_choice.chooser_id) }}：选择侵略结算</strong>
      <MilitaryCardFace :card="observation.pending_attack_choice.card" />
      <p v-if="observation.pending_attack_choice.raid_step">第 {{ observation.pending_attack_choice.raid_step }} 座建筑</p>
      <div v-if="canAct" class="aggression-defense-controls">
        <button v-for="action in attackChoiceActions" :key="JSON.stringify(action)" type="button"
          :disabled="busy" @click="choose(action)">{{ attackChoiceLabel(action) }}</button>
      </div>
      <label v-if="canAct && defenseHimejiUnitIds.length" class="aggression-defense-options">
        姬路城牺牲单位
        <select v-model="selectedDefenseHimejiUnitId">
          <option :value="null">不使用姬路城</option>
          <option v-for="id in defenseHimejiUnitIds" :key="id" :value="id">
            {{ currentPlayer.technologies[id]?.name_zh ?? id }}（单位军力 + 3 防守军力）
          </option>
        </select>
      </label>
    </div>
    <p v-if="observation.last_aggression_result && observation.phase === 'civil_action'" class="aggression-outcome">
      {{ observation.last_aggression_result.card.name_zh || observation.last_aggression_result.card.name_en }}：
      {{ observation.last_aggression_result.defended ? '防御成功，侵略失败' : '侵略成功' }}。
      <template v-if="observation.last_aggression_result.transfer_amount !== undefined">
        从守方夺取 {{ observation.last_aggression_result.transfer_amount }}{{ observation.last_aggression_result.transfer_kind === 'science' ? '科技' : '文化' }}。
      </template>
      <template v-else-if="observation.last_aggression_result.food_lost !== undefined">
        守方失去 {{ observation.last_aggression_result.food_lost }} 粮、{{ observation.last_aggression_result.resources_lost }} 矿；进攻方得到 {{ observation.last_aggression_result.food_gained }} 粮、{{ observation.last_aggression_result.resources_gained }} 矿。
        <template v-if="observation.last_aggression_result.science_transferred !== undefined">
          另夺取 {{ observation.last_aggression_result.science_transferred }} 科技、{{ observation.last_aggression_result.culture_transferred }} 文化。
        </template>
      </template>
      <template v-else-if="observation.last_aggression_result.population_lost !== undefined">
        守方失去 {{ observation.last_aggression_result.population_lost }} 人口；进攻方得到 {{ observation.last_aggression_result.food_gained }} 粮、{{ observation.last_aggression_result.resources_gained }} 矿。
      </template>
      <template v-else-if="observation.last_aggression_result.destroyed_buildings !== undefined">
        拆除 {{ observation.last_aggression_result.destroyed_buildings.length }} 座城市建筑；印刷成本折半应得 {{ observation.last_aggression_result.raid_resource_award }} 矿，实际入库 {{ observation.last_aggression_result.resources_gained }} 矿。
      </template>
      <template v-else-if="observation.last_aggression_result.culture_gained !== undefined">
        <template v-if="observation.last_aggression_result.removed_card">移除 {{ observation.last_aggression_result.removed_card.name_zh }}；</template>
        进攻方获得 {{ observation.last_aggression_result.culture_gained }} 文化。
      </template>
      <template v-else-if="observation.last_aggression_result.stolen_card">
        进攻方夺取 {{ observation.last_aggression_result.stolen_card.name_zh }}；本回合打出该牌可得 3 文化。
      </template>
      <template v-else-if="observation.last_aggression_result.stolen_colony">
        夺取殖民地 {{ observation.last_aggression_result.stolen_colony.name_zh || observation.last_aggression_result.stolen_colony.name_en }}；持续收益转移，一次性殖民奖励不重复领取。
      </template>
      <template v-else-if="!observation.last_aggression_result.defended">
        牌面奖励与损失尚未结算。
      </template>
    </p>
    <PlayerHand :player="currentPlayer" active :play-tactic-actions="playTacticActions" :hand-card-actions="handCardActions" :prepare-event-actions="prepareEventActions" :aggression-actions="aggressionActions" :declare-war-actions="declareWarActions" :offer-pact-actions="offerPactActions" :military-discard-actions="militaryDiscardActions" @play="choose" />
    <div v-if="selectedTakeSlot !== null && takeOptions.length > 1" class="card-action-picker row-take-picker">
      <strong>拿取第 {{ selectedTakeSlot + 1 }} 格：选择是否使用古登堡</strong>
      <button v-for="action in takeOptions" :key="JSON.stringify(action)" type="button" @click="choose(action)">
        {{ action.use_gutenberg ? '使用古登堡 · 少花1白 · 获得2文化' : '普通拿牌 · 保留古登堡本回合能力' }}
      </button>
    </div>

    <div v-if="observation.phase === 'fleming_peek'" class="card-action-picker aggression-defense-panel">
      <strong>弗莱明 · 私下查看一名对手的军事手牌</strong>
      <p>不能连续两个自己的回合查看同一玩家。查看后会保存当时的手牌快照，只有你能重看；查看到新信息后不能回退。</p>
      <div v-if="canAct" class="aggression-defense-options">
        <button v-for="action in flemingPeekActions" :key="action.target_player_id" type="button"
          :disabled="busy" @click="choose(action)">查看 {{ playerLabel(action.target_player_id) }}</button>
        <button type="button" :disabled="busy" @click="choose({ type: 'skip_fleming_peek' })">本回合不查看</button>
      </div>
    </div>

    <div v-if="observation.phase === 'olympics_decision'" class="card-action-picker aggression-defense-panel">
      <strong>顾拜旦 · 举办奥运会</strong>
      <p>每局限一次。现在举办获得8文化；直到你下回合开始前，宣告侵略或战争的玩家失去至多8文化。本次选择不占政治行动次数。</p>
      <div v-if="canAct" class="aggression-defense-options">
        <button type="button" :disabled="busy" @click="choose({ type: 'hold_olympics' })">举办奥运会</button>
        <button type="button" :disabled="busy" @click="choose({ type: 'skip_olympics' })">本回合暂不举办</button>
      </div>
    </div>

    <div v-if="observation.phase === 'united_nations_event'" class="card-action-picker aggression-defense-panel">
      <strong>联合国 · 可展示一张手中的 III 时代事件</strong>
      <p>立即为所有文明结算事件，牌仍留在手中。展示后其他玩家也能查看牌与本次得分。</p>
      <div v-if="canAct" class="aggression-defense-options">
        <button v-for="action in unitedNationsActions" :key="action.instance_id" type="button" :disabled="busy"
          @click="choose(action)">
          展示 {{ currentPlayer.military_hand?.find(card => card.instance_id === action.instance_id)?.name_zh || action.instance_id }}
        </button>
        <button type="button" :disabled="busy" @click="choose({ type: 'skip_united_nations_event' })">不展示</button>
      </div>
    </div>

    <div class="active-layout">
      <PlayerPanel
        :player="currentPlayer"
        :player-name="playerLabel(currentPlayer.player_id)"
        active
        :wonder-actions="wonderActions"
        :wonder-ability-actions="wonderAbilityActions"
        :leader-ability-actions="leaderAbilityActions"
        :joan-peek-available="!!observation.joan_peek_card"
        :fleming-peek-available="!!observation.fleming_last_peek && currentPlayer?.leader?.card_id === 'ian_fleming'"
        :united-nations-revealed="observation.united_nations_reveals.some(item => item.owner_id === currentPlayer?.player_id)"
        @play="choose"
        @peek-joan="openJoanPeek"
        @open-fleming-peek="showFlemingPeek = true"
        @open-united-nations="selectedUnitedNationsOwnerId = currentPlayer?.player_id ?? null"
      />
      <ActionPanel :actions="match.legal_actions" :player="currentPlayer" @choose="choose" />
    </div>

    <section class="other-civilizations">
      <div class="section-title">
        <div>
          <span class="eyebrow">座次</span>
          <h2>其他玩家</h2>
        </div>
        <p>公开信息完整显示，军事牌保持隐藏</p>
      </div>
      <PlayerPanel
        v-for="player in otherPlayers"
        :key="player.player_id"
        :player="player"
        :player-name="playerLabel(player.player_id)"
        compact
        :fleming-peek-marker="observation.fleming_last_peek?.target_player_id === player.player_id"
        :united-nations-revealed="observation.united_nations_reveals.some(item => item.owner_id === player.player_id)"
        @open-united-nations="selectedUnitedNationsOwnerId = player.player_id"
        @open-fleming-peek="showFlemingPeek = true"
      />
    </section>

    <section v-if="observation.last_event_choice_result
      && observation.last_event_choice_result.revealer_id === observation.current_player
      && observation.phase === 'civil_action'"
      class="card-action-picker event-choice-result">
      <strong>{{ observation.last_event_choice_result.card.name_zh || observation.last_event_choice_result.card.name_en }} · 已共同揭示</strong>
      <p v-for="choice in observation.last_event_choice_result.choices" :key="choice.player_id">
        {{ playerLabel(choice.player_id) }}：{{ eventResultLabel(choice) }}
      </p>
    </section>
    <div v-if="observation.pending_event && !privacyCover" class="privacy-overlay">
      <div class="privacy-dialog event-choice-dialog">
        <span class="eyebrow">事件 · 同时选择</span>
        <h2>{{ observation.pending_event.card.name_zh || observation.pending_event.card.name_en }}</h2>
        <div class="event-choice-card">
          <MilitaryCardFace :card="observation.pending_event.card" />
        </div>
        <p>各座位先密封提交；全员提交后才会公开选择并结算效果。</p>
        <div class="event-choice-status">
          <span v-for="player in observation.players" :key="player.player_id">
            {{ playerLabel(player.player_id) }}：{{ observation.pending_event.submitted_player_ids.includes(player.player_id) ? '已提交' : '待提交' }}
          </span>
        </div>
        <div v-if="observation.pending_event.candidates.length" class="event-choice-candidates">
          <span>规划的发展：本次公开的 3 张候选事件</span>
          <div v-for="card in observation.pending_event.candidates"
            :key="card.instance_id" class="event-choice-candidate-card">
            <MilitaryCardFace :card="card" />
          </div>
        </div>
        <div v-if="eventChoiceActions.length" class="event-choice-options">
          <button v-for="action in eventChoiceActions" :key="JSON.stringify(action)"
            type="button" :disabled="busy || privacyCover" @click="choose(action)">
            {{ eventChoiceLabel(action) }}
          </button>
        </div>
        <p v-else>你的选择已提交，等待其他玩家。</p>
      </div>
    </div>

    <div v-if="showFlemingPeek && observation.fleming_last_peek && !privacyCover"
      class="privacy-overlay" @click.self="showFlemingPeek = false">
      <div class="privacy-dialog fleming-peek-dialog">
        <span class="eyebrow">弗莱明 · 仅你可见</span>
        <h2>上次查看 {{ playerLabel(observation.fleming_last_peek.target_player_id) }} 的军事手牌</h2>
        <p>这是查看当时的快照；对方之后的摸牌和弃牌不会更新这里。</p>
        <div v-if="observation.fleming_last_peek.cards.length" class="military-catalog-grid">
          <div v-for="card in observation.fleming_last_peek.cards" :key="card.instance_id"
            class="fleming-peek-card"><MilitaryCardFace :card="card" /></div>
        </div>
        <p v-else>查看时，对方没有军事手牌。</p>
        <button type="button" @click="showFlemingPeek = false">关闭</button>
      </div>
    </div>

    <div v-if="selectedUnitedNationsReveal" class="privacy-overlay" @click.self="selectedUnitedNationsOwnerId = null">
      <div class="privacy-dialog final-results-dialog">
        <span class="eyebrow">联合国 · 已公开展示</span>
        <h2>{{ playerLabel(selectedUnitedNationsReveal.owner_id) }} 展示了 {{ selectedUnitedNationsReveal.card.name_zh || selectedUnitedNationsReveal.card.name_en }}</h2>
        <div class="final-event-card"><MilitaryCardFace :card="selectedUnitedNationsReveal.card" /></div>
        <p>{{ selectedUnitedNationsReveal.card.effect_zh }}</p>
        <p v-for="(change, playerId) in selectedUnitedNationsReveal.culture_changes" :key="playerId">
          {{ playerLabel(playerId) }}：{{ change >= 0 ? '+' : '' }}{{ change }} 文化
        </p>
        <p>展示的牌仍留在原玩家的军事手牌中。</p>
        <button type="button" @click="selectedUnitedNationsOwnerId = null">关闭</button>
      </div>
    </div>

    <div v-if="observation.phase === 'game_over' && showFinalResults" class="privacy-overlay">
      <div class="privacy-dialog final-results-dialog">
        <span class="eyebrow">对局结束</span>
        <h2>终局结算</h2>
        <p v-if="observation.final_standings.length" class="final-winners">
          {{ observation.final_standings.filter(item => item.rank === 1).map(item => playerLabel(item.player_id)).join('、') }}
          {{ observation.final_standings.filter(item => item.rank === 1).length > 1 ? '并列获胜' : '获胜' }}
        </p>
        <div class="final-score-list">
          <div v-for="standing in observation.final_standings" :key="standing.player_id" class="final-score-row">
            <strong>{{ standing.rank === 1 ? '胜者' : `第 ${standing.rank} 名` }} · {{ playerLabel(standing.player_id) }}
              <small>顺位 {{ standing.player_id + 1 }}</small></strong>
            <span>{{ standing.culture }} 文化</span>
          </div>
        </div>
        <h3>终局事件</h3>
        <div v-for="result in observation.final_event_results" :key="result.instance_id" class="final-event-row">
          <div class="final-event-card"><MilitaryCardFace :card="result.card" /></div>
          <div>
            <strong>{{ result.card.name_zh || result.card.name_en }}</strong>
            <p>{{ result.card.effect_zh }}</p>
            <p v-for="(change, playerId) in result.culture_changes" :key="playerId">
              {{ playerLabel(playerId) }}：{{ change >= 0 ? '+' : '' }}{{ change }} 文化
            </p>
          </div>
        </div>
        <p v-if="!observation.final_event_results.length">没有待翻开的终局事件。</p>
        <p v-if="!replayPage" class="record-description">对局记录包含实际牌序、随机结果和逐步动作，可在 Python 中重放整局。</p>
        <p v-if="recordError" class="error-message">导出失败：{{ recordError }}</p>
        <div class="final-results-actions">
          <button type="button" class="primary" @click="showFinalResults = false">回到对局</button>
          <label v-if="!replayPage"><input v-model="hideRecordNames" type="checkbox" />导出时隐藏昵称</label>
          <button v-if="!replayPage" type="button" :disabled="recordBusy" @click="downloadRecord">{{ recordBusy ? '正在导出…' : '导出对局' }}</button>
          <button type="button" @click="replayPage ? closeReplayView() : returnToLobby()">{{ replayPage ? '退出回放' : '返回大厅' }}</button>
        </div>
      </div>
    </div>

    <div v-else-if="privacyCover" class="privacy-overlay">
      <div class="privacy-dialog">
        <span class="eyebrow">热座换人</span>
        <h2>请交给 {{ playerLabel(match.viewer_id) }}</h2>
        <p>确认其他玩家已经离开屏幕后，再显示当前玩家的隐藏信息。</p>
        <button type="button" class="primary" @click="acceptPrivacyCover">我是 {{ playerLabel(match.viewer_id) }}</button>
      </div>
    </div>

    <div v-if="busy" class="busy-indicator">处理中…</div>
  </main>
  <dialog ref="roomExitDialog" class="exit-game-dialog" @cancel="roomExitTarget = null">
    <h2>{{ roomExitMode === 'running' ? '退出房间并解散对局？' : '退出已结束的房间？' }}</h2>
    <p v-if="roomExitMode === 'running'">所有玩家都会返回大厅，本局无法继续。若只是暂时离开，请使用“返回大厅”，之后仍可重新进入。</p>
    <p v-else>退出后将无法再从这个房间查看终局；最后一名玩家退出时，服务端会释放整局记录。需要保存对局的话，请先导出。</p>
    <div class="exit-game-actions">
      <button type="button" @click="roomExitDialog?.close(); roomExitTarget = null">继续游戏</button>
      <button type="button" class="exit-game-confirm" :disabled="busy" @click="confirmLeavePlatformRoom">{{ roomExitMode === 'running' ? '确认解散' : '确认退出' }}</button>
    </div>
  </dialog>
</template>

<style scoped>
.replay-import-card { max-width: 520px; }
.replay-import-card input[type="file"] { width: 100%; margin-top: 0.45rem; }
.replay-toolbar { display: flex; flex-wrap: wrap; align-items: center; gap: 0.55rem 0.75rem; padding: 0.75rem 1rem; border: 1px solid var(--line); border-radius: 8px; background: #201a13; }
.replay-toolbar strong { color: #f0d69d; overflow-wrap: anywhere; }
.replay-toolbar label { display: inline-flex; align-items: center; gap: 0.35rem; }
.replay-toolbar input { width: 5.5rem; }
.replay-toolbar select { max-width: 12rem; }
.ai-turn-status { display: flex; flex-wrap: wrap; align-items: center; gap: 6px 16px; margin: 10px 0; padding: 9px 12px; border: 1px solid var(--line); border-radius: 8px; background: #201a13; color: #d8c8a9; font-size: .82rem; }
.ai-turn-status strong { color: #f0d69d; }
.event-choice-dialog { width: min(520px, calc(100vw - 32px)); max-height: 85vh; overflow-y: auto; }
.event-choice-card { width: 118px; margin: 0.75rem auto; }
.event-choice-candidate-card { flex: 0 0 112px; width: 112px; }
.event-choice-status { display: flex; flex-wrap: wrap; gap: 0.5rem 1rem; margin: 1rem 0; }
.event-choice-candidates { display: flex; flex-wrap: wrap; align-items: center; gap: 0.5rem; margin: 1rem 0; }
.event-choice-candidates > span { width: 100%; }
.event-choice-options { display: grid; gap: 0.5rem; max-height: 34vh; overflow-y: auto; text-align: left; }
.event-choice-options button { text-align: left; }

.technology-war-panel { max-width: 42rem; }
.technology-war-headings, .technology-war-row { display: grid; grid-template-columns: 1fr 1fr; gap: 0.65rem; margin: 0.45rem 0; }
.technology-war-slot { min-height: 3.1rem; padding: 0.6rem; border: 1px solid var(--line); border-radius: 0.55rem; text-align: left; }
.technology-war-slot small { display: block; opacity: 0.75; }
</style>
