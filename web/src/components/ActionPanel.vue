<script setup lang="ts">
import symbols from '../symbols'
import { computed } from 'vue'
import type { LegalAction, Payment, PlayerView } from '../types'

const props = defineProps<{ actions: LegalAction[]; player: PlayerView }>()
defineEmits<{ choose: [action: LegalAction] }>()

const hiddenActionTypes = new Set<LegalAction['type']>([
  'recruit_with_barbarossa',
  'choose_churchill_benefit',
  'take_card',
  'use_wonder_ability',
  'exchange_wonder_tokens',
  'end_turn',
  'skip_political_action',
  'hold_olympics',
  'skip_olympics',
  'peek_fleming_hand',
  'skip_fleming_peek',
  'remove_alexander',
  'use_catherine_ability',
  'colonize_with_columbus',
  'reveal_united_nations_event',
  'skip_united_nations_event',
  'prepare_event',
  'bid_colony',
  'pass_colony',
  'send_colonists',
  'choose_colony_reward',
  'declare_aggression',
  'declare_war',
  'offer_pact',
  'respond_pact',
  'cancel_pact',
  'exchange_pact_goods',
  'defend_aggression',
  'concede_aggression',
  'submit_attack_choice',
  'submit_technology_war',
  'discard_military_card',
  'play_tactic',
  'copy_tactic',
  'develop_technology',
  'play_action_card',
  'play_build_action_card',
  'play_upgrade_action_card',
  'play_population_action_card',
  'play_stored_goods_action_card',
  'play_reserve_action_card',
  'play_technology_action_card',
  'play_wonder_action_card',
])
const militaryActionTypes = new Set<LegalAction['type']>([
  'build_military_unit',
  'upgrade_military_unit',
  'disband_military_unit',
])

const visibleActions = computed(() => props.actions.filter(
  action => !hiddenActionTypes.has(action.type)
    && (action.type !== 'upgrade' || !action.use_bach)
    && (action.type !== 'build_wonder' || action.target_player_id !== undefined),
))
const civilActions = computed(() => visibleActions.value.filter(
  action => !militaryActionTypes.has(action.type) && action.type !== 'choose_boudica_reward',
))
const leaderRewardActions = computed(() => visibleActions.value.filter(
  action => action.type === 'choose_boudica_reward',
))
const blueReturnActions = computed(() => visibleActions.value.filter(
  action => action.type === 'return_blue_tokens',
))
const militaryActions = computed(() => visibleActions.value.filter(
  action => militaryActionTypes.has(action.type),
))

function technologyName(id: string): string {
  const technology = props.player.technologies[id]
  const handCard = props.player.civil_hand.find(card => card.card_id === id)
  const boardCard = [
    props.player.unfinished_wonder,
    props.player.leader,
    ...props.player.completed_wonders,
  ].find(card => card?.card_id === id)
  return technology?.name_zh || technology?.name_en
    || handCard?.name_zh || handCard?.name
    || boardCard?.name_zh || boardCard?.name || id
}

function wonderCostLabel(id: string): string {
  return props.player.unfinished_wonder?.card_id === id
    && props.player.unfinished_wonder.wonder_cost_kind === 'food'
    ? '粮食' : '矿石'
}

function orePaymentCost(payment: Payment): number {
  return props.player.ore - payment.reduce((total, [id, count]) =>
    total + count * (props.player.technologies[id]?.ore ?? 0), 0)
}

function paymentLabel(payment: Payment): string {
  const tokens = payment
    .filter(([, count]) => count > 0)
    .map(([id, count]) => `${technologyName(id)} × ${count}`)
  return tokens.length ? tokens.join('，') : '无资源标记'
}

function actionIdentity(action: LegalAction): string {
  switch (action.type) {
    case 'use_wonder_ability': return `${action.type}:${action.wonder_id}`
    case 'exchange_wonder_tokens': return `${action.type}:${action.wonder_id}:${action.tokens}`
    case 'return_blue_tokens': return `${action.type}:${JSON.stringify(action.blue_loss)}`
    case 'increase_population': return action.type
    case 'build': return `${action.type}:${action.technology_id}:${!!action.use_gutenberg}`
    case 'upgrade': return `${action.type}:${action.source_id}:${action.target_id}:${!!action.use_gutenberg}:${!!action.use_bach}`
    case 'play_build_action_card': return `${action.type}:${action.card_id}:${action.technology_id}`
    case 'play_upgrade_action_card': return `${action.type}:${action.card_id}:${action.source_id}:${action.target_id}`
    case 'play_population_action_card': return `${action.type}:${action.card_id}`
    case 'play_stored_goods_action_card': return `${action.type}:${action.card_id}`
    case 'play_reserve_action_card': return `${action.type}:${action.card_id}:${action.gain_kind}`
    case 'play_technology_action_card': return `${action.type}:${action.card_id}:${action.technology_id}`
    case 'play_wonder_action_card': return `${action.type}:${action.card_id}:${action.wonder_id}`
    case 'build_wonder': return `${action.type}:${action.target_player_id ?? 'self'}:${action.wonder_id}:${action.stages}`
    case 'build_military_unit': return `${action.type}:${action.technology_id}`
    case 'upgrade_military_unit': return `${action.type}:${action.source_id}:${action.target_id}`
    default: return JSON.stringify(action)
  }
}

function hasAlternativePayment(action: LegalAction): boolean {
  if (!('payment' in action) || action.payment === undefined) return false
  const identity = actionIdentity(action)
  return props.actions.filter(candidate => actionIdentity(candidate) === identity).length > 1
}

function label(action: LegalAction): string {
  switch (action.type) {
    case 'use_wonder_ability': return '远洋邮轮 · 免费增加 1 人口'
    case 'recruit_with_barbarossa': return '腓特烈 · 增加人口并征募军事单位'
    case 'exchange_wonder_tokens': return `卢浮宫 · 归还 ${action.tokens} 蓝箱换取矿石`
    case 'develop_technology': {
      const cost = props.player.technologies[action.technology_id]?.research_cost
      return `研发 ${technologyName(action.technology_id)}${cost == null ? '' : ` · ${cost} 科技`}`
    }
    case 'change_government':
      return action.revolution && props.player.leader?.card_id === 'maximilien_robespierre'
        ? `发动革命 · ${technologyName(action.technology_id)} · 花光永久红点 · 获得3文化`
        : `${action.revolution ? '发动革命' : '和平演变'} · ${technologyName(action.technology_id)}`
    case 'play_leader':
      return `领袖上任 · ${technologyName(action.leader_id)} · ${action.use_hammurabi || props.player.available_civil_actions === 0 ? '1 红点（汉谟拉比）' : '1 白点'}${props.player.leader_replacement_refund > 1
        && props.player.leader ? ` · 最多返还${props.player.leader_replacement_refund}白` : ''}`
    case 'play_action_card':
      return `打出行动牌 · ${technologyName(action.card_id)} · 1 白点`
    case 'play_build_action_card':
      return `用${technologyName(action.card_id)}建造 ${technologyName(action.technology_id)} · ${action.resource_cost} 矿石 · 共 1 白点`
    case 'play_upgrade_action_card':
      return `用${technologyName(action.card_id)}升级 ${technologyName(action.source_id)} → ${technologyName(action.target_id)} · ${action.resource_cost} 矿石 · 共 1 白点`
    case 'play_population_action_card':
      return `用${technologyName(action.card_id)}增加人口 · ${action.food_cost} 粮食 · 共 1 白点`
    case 'play_stored_goods_action_card':
      return `打出${technologyName(action.card_id)} · 共 1 白点`
    case 'play_reserve_action_card':
      return `打出${technologyName(action.card_id)} · 获得 ${action.amount} ${action.gain_kind === 'food' ? '粮食' : '矿石'} · 共 1 白点`
    case 'play_technology_action_card':
      return `用${technologyName(action.card_id)}研发 ${technologyName(action.technology_id)} · ${action.science_cost} 科技点后返还 ${action.science_gain} · 共 1 白点`
    case 'play_wonder_action_card':
      return `用${technologyName(action.card_id)}建造 ${technologyName(action.wonder_id)}一阶段 · ${action.resource_cost} ${wonderCostLabel(action.wonder_id)} · 共 1 白点`
    case 'build_wonder':
      return action.target_player_id === undefined
        ? `建造奇观 ${technologyName(action.wonder_id)} · ${action.stages} 个阶段 · ${action.resource_cost} ${wonderCostLabel(action.wonder_id)}`
        : `援建玩家 ${action.target_player_id + 1} 的国际红十字会 · 1 个阶段 · ${action.resource_cost} 粮食`
    case 'increase_population':
      return `增加人口 · ${props.player.population_cost ?? '?'} 粮食`
    case 'build': {
      return `${action.use_gutenberg ? '古登堡 · ' : ''}建造 ${technologyName(action.technology_id)} · ${orePaymentCost(action.payment)} 矿石${action.use_gutenberg ? ' · 不花白点 · 获得2文化' : ''}`
    }
    case 'upgrade': {
      const cost = orePaymentCost(action.payment)
      return `${action.use_gutenberg ? '古登堡 · ' : action.use_bach ? '巴赫 · ' : ''}升级 ${technologyName(action.source_id)} → ${technologyName(action.target_id)} · ${cost} 矿石${action.use_gutenberg ? ' · 不花白点 · 获得2文化' : action.use_bach ? ' · 花费1白点 · 本回合限一次' : ''}`
    }
    case 'destroy': return `拆除 ${technologyName(action.technology_id)}`
    case 'build_military_unit': {
      return `征兵 ${technologyName(action.technology_id)} · ${orePaymentCost(action.payment)} 矿石`
    }
    case 'upgrade_military_unit': {
      const cost = orePaymentCost(action.payment)
      return `军事升级 ${technologyName(action.source_id)} → ${technologyName(action.target_id)} · ${cost} 矿石`
    }
    case 'disband_military_unit':
      return `撤兵 ${technologyName(action.technology_id)}`
    case 'take_card': return `拿取牌列第 ${action.slot + 1} 格`
    case 'end_turn': return '结束回合'
    case 'offer_pact': return '提出条约'
    case 'respond_pact': return action.accept ? '同意条约' : '拒绝条约'
    case 'cancel_pact': return '解除条约'
    case 'exchange_pact_goods': return '贸易通路：兑换 1 粮食／矿石'
    case 'declare_war': return '宣战'
    case 'declare_aggression': return '发起侵略'
    case 'defend_aggression': return '防御侵略'
    case 'concede_aggression': return '放弃防御'
    case 'choose_himeji_unit': return action.technology_id
      ? `姬路城 · 牺牲 ${technologyName(action.technology_id)}` : '姬路城 · 不牺牲单位'
    case 'prepare_event': return '放置事件'
    case 'bid_colony': return `殖民报价 ${action.amount}`
    case 'pass_colony': return '放弃殖民竞拍'
    case 'send_colonists': return '派出殖民军队'
    case 'choose_colony_reward': return `选择殖民奖励：${action.kind}`
    case 'submit_event_choice': return '提交事件选择'
    case 'submit_attack_choice': return '提交侵略结算选择'
    case 'submit_technology_war': return '确定科技战争战利品'
    case 'skip_political_action': return '跳过政治行动'
    case 'remove_alexander': return '亚历山大 · 移除领袖并获得 1 人口'
    case 'use_catherine_ability': return '叶卡捷琳娜 · 发动政治技能'
    case 'hold_olympics': return '顾拜旦 · 举办奥运会'
    case 'skip_olympics': return '顾拜旦 · 本回合暂不举办'
    case 'peek_fleming_hand': return `弗莱明 · 查看玩家 ${action.target_player_id + 1} 的军事手牌`
    case 'skip_fleming_peek': return '弗莱明 · 本回合不查看'
    case 'colonize_with_columbus': return '哥伦布 · 殖民手牌中的地区'
    case 'colonize_with_suez': return `苏伊士运河 · 殖民${props.player.military_hand?.find(card => card.instance_id === action.instance_id)?.name_zh || '手牌中的地区'}`
    case 'skip_suez_colonization': return '苏伊士运河 · 不殖民'
    case 'reveal_united_nations_event': return '联合国 · 展示III时代事件'
    case 'skip_united_nations_event': return '联合国 · 不展示事件'
    case 'discard_military_card': return '弃置军事牌'
    case 'play_tactic': return '打出阵型'
    case 'copy_tactic': return '学习阵型'
    case 'choose_boudica_reward':
      return `获得${{ food: `${symbols.food}1`, resources: `${symbols.ore}1`, science: `${symbols.science}1` }[action.reward]}`
    case 'choose_saladin_bonus':
      return action.bonus === 'strength' ? '萨拉丁 · 军力 +2' : '萨拉丁 · 内政行动点 +1'
    case 'choose_churchill_benefit':
      return action.benefit === 'culture' ? '丘吉尔 · 获得3文化' : '丘吉尔 · 获得临时军事科技／资源'
    case 'return_blue_tokens':
      return `蓝银行 ${action.blue_loss.from_bank} 箱${action.blue_loss.from_technologies.length
        ? `；${action.blue_loss.from_technologies.map(([id, count]) => `${technologyName(id)} ${count} 箱`).join('，')}` : ''}`
  }
}

function paymentHint(action: LegalAction): string | null {
  if (!('payment' in action) || action.payment === undefined || !hasAlternativePayment(action)) return null
  return `支付后：${paymentLabel(action.payment)}`
}
</script>

<template>
  <aside class="action-panel">
    <span class="eyebrow">合法行动</span>
    <h2>其他可执行操作</h2>
    <div class="action-groups">
      <section v-if="blueReturnActions.length" class="action-group civil-action-group">
        <header><strong>归还蓝箱</strong><small>选择从哪里退回，不消耗行动</small></header>
        <div class="action-list">
          <button v-for="(action, index) in blueReturnActions" :key="index" type="button" @click="$emit('choose', action)">
            <span>{{ label(action) }}</span>
          </button>
        </div>
      </section>
      <section v-if="leaderRewardActions.length" class="action-group civil-action-group">
        <header><strong>布狄卡：选择收益</strong><small>三选一，不消耗行动</small></header>
        <div class="action-list">
          <button v-for="(action, index) in leaderRewardActions" :key="index" type="button" @click="$emit('choose', action)">
            <span>{{ label(action) }}</span>
          </button>
        </div>
      </section>
      <section v-else-if="!blueReturnActions.length" class="action-group civil-action-group">
        <header><strong>内政行动</strong><small>普通动作消耗白点，古登堡例外</small></header>
        <div class="action-list">
          <button
            v-for="(action, index) in civilActions"
            :key="index"
            type="button"
            @click="$emit('choose', action)"
          >
            <span>{{ label(action) }}</span>
            <small v-if="paymentHint(action)">{{ paymentHint(action) }}</small>
          </button>
          <p v-if="!civilActions.length">当前没有基础内政行动</p>
        </div>
      </section>
      <section v-if="!leaderRewardActions.length && !blueReturnActions.length" class="action-group military-action-group">
        <header><strong>军事行动</strong><small>消耗红点</small></header>
        <div class="action-list">
          <button
            v-for="(action, index) in militaryActions"
            :key="index"
            type="button"
            @click="$emit('choose', action)"
          >
            <span>{{ label(action) }}</span>
            <small v-if="paymentHint(action)">{{ paymentHint(action) }}</small>
          </button>
          <p v-if="!militaryActions.length">当前没有军事单位行动</p>
        </div>
      </section>
    </div>
    <p v-if="!blueReturnActions.length" class="action-card-hint">黄色行动牌请直接点击手牌。</p>
  </aside>
</template>
