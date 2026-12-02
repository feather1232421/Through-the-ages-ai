<script setup lang="ts">
import symbols from '../symbols'
import { computed, ref, watch } from 'vue'
import CivilCard from './CivilCard.vue'
import CultureIcon from './CultureIcon.vue'
import MilitaryCardFace from './MilitaryCardFace.vue'
import PlayerHand from './PlayerHand.vue'
import ProductionMarks from './ProductionMarks.vue'
import TechnologyBadges from './TechnologyBadges.vue'
import TokenBanks from './TokenBanks.vue'
import type { CardFace, LegalAction, PlayerView, TechnologyView } from '../types'

type WonderAction = Extract<LegalAction, { type: 'build_wonder' }>

const props = defineProps<{
  player: PlayerView
  playerName?: string
  active?: boolean
  compact?: boolean
  wonderActions?: WonderAction[]
  leaderAbilityActions?: Extract<LegalAction, { type: 'recruit_with_barbarossa' | 'upgrade' | 'choose_churchill_benefit' | 'remove_alexander' | 'use_catherine_ability' | 'colonize_with_columbus' }>[]
  joanPeekAvailable?: boolean
  flemingPeekAvailable?: boolean
  flemingPeekMarker?: boolean
  wonderAbilityActions?: Extract<LegalAction, { type: 'use_wonder_ability' | 'exchange_wonder_tokens' }>[]
  unitedNationsRevealed?: boolean
}>()

const governmentBadgeCard = computed(() => props.player.government_card_face ?? {
  kind: 'technology' as const,
  technology_kind: 'government',
  civil_actions: props.player.government_details.civil_actions,
  military_actions: props.player.government_details.military_actions,
  effect_badges: [] as CardFace['effect_badges'],
  rules_zh: '',
})

const emit = defineEmits<{ play: [action: LegalAction]; peekJoan: []; openFlemingPeek: []; openUnitedNations: [] }>()
const wonderPickerOpen = ref(false)
const selectedWonderAbility = ref<string | null>(null)
const leaderPickerOpen = ref(false)
const barbarossaActions = computed(() => props.leaderAbilityActions?.filter(
  (action): action is Extract<LegalAction, { type: 'recruit_with_barbarossa' }> =>
    action.type === 'recruit_with_barbarossa',
) ?? [])
const bachUpgradeActions = computed(() => props.leaderAbilityActions?.filter(
  (action): action is Extract<LegalAction, { type: 'upgrade' }> =>
    action.type === 'upgrade' && !!action.use_bach,
) ?? [])
const churchillActions = computed(() => props.leaderAbilityActions?.filter(
  (action): action is Extract<LegalAction, { type: 'choose_churchill_benefit' }> =>
    action.type === 'choose_churchill_benefit',
) ?? [])
const alexanderAction = computed(() => props.leaderAbilityActions?.find(
  (action): action is Extract<LegalAction, { type: 'remove_alexander' }> =>
    action.type === 'remove_alexander',
))
const catherineAction = computed(() => props.leaderAbilityActions?.find(
  (action): action is Extract<LegalAction, { type: 'use_catherine_ability' }> =>
    action.type === 'use_catherine_ability',
))
const columbusActions = computed(() => props.leaderAbilityActions?.filter(
  (action): action is Extract<LegalAction, { type: 'colonize_with_columbus' }> =>
    action.type === 'colonize_with_columbus',
) ?? [])
function columbusTerritoryName(instanceId: string): string {
  const card = props.player.military_hand?.find(item => item.instance_id === instanceId)
  return card?.name_zh || card?.name_en || instanceId
}
const temporaryOreBonuses = computed(() => [
  {
    kind: 'military',
    amount: props.player.temporary_military_resources + props.player.leader_military_resources,
    title: '临时军事矿石：仅用于征募或升级军事单位，优先使用，回合结束清空',
  },
  {
    kind: 'construction',
    amount: props.player.leader_construction_resources,
    title: '临时城市／奇观矿石：仅用于建造奇观或建造、升级城市建筑，优先使用，回合结束清空',
  },
].filter(bonus => bonus.amount > 0))
watch(() => [props.active, props.player.leader?.card_id], () => { leaderPickerOpen.value = false })
const selectedWonderAbilityActions = computed(() => (
  props.wonderAbilityActions?.filter(action => action.wonder_id === selectedWonderAbility.value) ?? []
))
const selectedWonderAbilityAction = computed(() => selectedWonderAbilityActions.value[0])
function activateCompletedWonder(cardId: string) {
  if (cardId === 'united_nations' && props.unitedNationsRevealed) {
    emit('openUnitedNations')
    return
  }
  selectedWonderAbility.value = selectedWonderAbility.value === cardId ? null : cardId
}
watch(() => [props.active, props.player.player_id,
             props.player.wonder_abilities_used_this_turn.join(',')], () => {
  selectedWonderAbility.value = null
})

watch(() => [props.player.player_id, props.player.unfinished_wonder?.card_id], () => {
  wonderPickerOpen.value = false
})

const technologyKindOrder = [
  'air_force',
  'artillery',
  'cavalry',
  'infantry',
  'farm',
  'mine',
  'lab',
  'temple',
  'library',
  'theater',
  'arena',
  'government',
]

const militaryTechnologyKindNames: Record<string, string> = {
  air_force: `${symbols.air_force} 空军`,
  artillery: `${symbols.artillery} 炮兵`,
  cavalry: `${symbols.cavalry} 骑兵`,
  infantry: `${symbols.infantry} 步兵`,
}

const specialTechnologyKindOrder = [
  'civil_special',
  'construction_special',
  'colonization_special',
  'military_special',
] as const

type SpecialTechnologyKind = typeof specialTechnologyKindOrder[number]

const specialTechnologyKindNames: Record<SpecialTechnologyKind, string> = {
  civil_special: '法典类',
  construction_special: '建造术类',
  colonization_special: '航海类',
  military_special: '战略类',
}

const specialTechnologyKinds = new Set<string>(specialTechnologyKindOrder)
const markedTechnologyKinds = new Set([
  'farm', 'mine', 'lab', 'temple', 'library', 'theater', 'arena',
  'infantry', 'cavalry', 'artillery', 'air_force',
])

interface TechnologyEntry {
  id: string
  technology: TechnologyView
}

interface TechnologyColumn {
  kind: string
  technologies: TechnologyEntry[]
}

const technologyColumns = computed<TechnologyColumn[]>(() => {
  const grouped = new Map<string, TechnologyEntry[]>()
  for (const [id, technology] of Object.entries(props.player.technologies)) {
    if (specialTechnologyKinds.has(technology.kind)) continue
    const column = grouped.get(technology.kind) ?? []
    column.push({ id, technology })
    grouped.set(technology.kind, column)
  }

  const knownKinds = technologyKindOrder.filter(kind => grouped.has(kind))
  const otherKinds = [...grouped.keys()]
    .filter(kind => !technologyKindOrder.includes(kind))
    .sort()

  return [...knownKinds, ...otherKinds].map(kind => ({
    kind,
    technologies: grouped.get(kind)!.sort(
      (left, right) => right.technology.age - left.technology.age
        || left.id.localeCompare(right.id),
    ),
  }))
})

interface SpecialTechnologyEntry {
  kind: SpecialTechnologyKind
  label: string
  id?: string
  technology?: TechnologyView
}

const specialTechnologyEntries = computed<SpecialTechnologyEntry[]>(() => (
  specialTechnologyKindOrder.map(kind => {
    const entry = Object.entries(props.player.technologies)
      .find(([, technology]) => technology.kind === kind)
    return {
      kind,
      label: specialTechnologyKindNames[kind],
      id: entry?.[0],
      technology: entry?.[1],
    }
  })
))

function ageLabel(age: number): string {
  return age === 0 ? 'A' : ['?', 'I', 'II', 'III'][age] ?? String(age)
}

const availableWonderActions = computed(() => (
  props.wonderActions?.filter(
    action => action.wonder_id === props.player.unfinished_wonder?.card_id,
  ) ?? []
))

function hasAlternativeWonderPayment(action: WonderAction): boolean {
  return availableWonderActions.value.filter(candidate => candidate.stages === action.stages).length > 1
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

function orePaymentCost(payment: Array<[string, number]>): number {
  return props.player.ore - payment.reduce((remaining, [id, count]) =>
    remaining + count * (props.player.technologies[id]?.ore ?? 0), 0)
}

function hasAlternativeBachPayment(action: Extract<LegalAction, { type: 'upgrade' }>): boolean {
  return bachUpgradeActions.value.filter(candidate =>
    candidate.source_id === action.source_id && candidate.target_id === action.target_id,
  ).length > 1
}

function wonderCostLabel(wonderId: string): string {
  return props.player.unfinished_wonder?.card_id === wonderId
    && props.player.unfinished_wonder.wonder_cost_kind === 'food'
    ? '粮食' : '矿石'
}

function wonderTokenLocation(wonderId: string): string {
  return wonderCostLabel(wonderId) === '粮食' ? '农场' : '矿山'
}

</script>

<template>
  <section class="player-panel" :class="{ active, compact }">
    <header class="player-heading">
      <div>
        <span class="eyebrow">{{ active ? '当前文明' : '文明' }}</span>
        <h2>{{ playerName || `玩家 ${player.player_id + 1}` }} <small class="player-order">顺位 {{ player.player_id + 1 }}</small></h2>
        <button v-if="flemingPeekMarker" type="button" class="fleming-peek-marker"
          title="弗莱明上次查看过这名玩家的军事手牌；点击看当时快照"
          @click="$emit('openFlemingPeek')">👁 弗莱明已查看</button>
      </div>
    </header>

    <div class="board-banks quick-counters">
      <div class="bank food">
        <b>
          {{ symbols.food }} {{ player.food }}
          <small>+{{ player.food_production }}</small>
          <small v-if="player.food_consumption" class="loss">−{{ player.food_consumption }}</small>
        </b>
        <span>粮食</span>
      </div>
      <div class="bank ore">
        <b>{{ symbols.ore }} {{ player.ore }} <small :title="`每回合矿石产量：${player.ore_production}`">+{{ player.ore_production }}</small></b>
        <span class="ore-label">
          矿石
          <small v-for="bonus in temporaryOreBonuses" :key="bonus.kind"
            class="temporary-ore" :class="`temporary-ore-${bonus.kind}`"
            :title="bonus.title" :aria-label="`${bonus.title}：${bonus.amount}`">+{{ bonus.amount }}</small>
        </span>
      </div>
      <div class="bank science"><b>{{ symbols.science }} {{ player.science }} <small>+{{ player.science_production }}</small></b><span>科技 <small v-if="player.temporary_military_science" class="temporary-science" title="临时科技点：仅用于研发军事单位科技，优先使用，回合结束清空">+{{ player.temporary_military_science }}</small></span></div>
      <div class="bank culture"><b><CultureIcon class="culture-note" /> {{ player.culture }} <small>+{{ player.culture_production }}</small></b><span>文化</span></div>
      <div class="bank action-bank civil-action-bank" :title="`当前白点 ${player.available_civil_actions}；常驻上限 ${player.civil_actions}。临时行动点可能使当前数超过常驻上限`">
        <b>{{ player.available_civil_actions }} <small>/ {{ player.civil_actions }}</small></b>
        <span>白点 · 当前 / 上限</span>
      </div>
      <div class="bank action-bank military-action-bank" :title="`当前红点 ${player.available_military_actions}；常驻上限 ${player.military_actions}。临时行动点可能使当前数超过常驻上限`">
        <b>{{ player.available_military_actions }} <small>/ {{ player.military_actions }}</small></b>
        <span>红点 · 当前 / 上限</span>
      </div>
      <div v-if="player.corruption" class="bank corruption"><b>−{{ player.corruption }}</b><span>腐败</span></div>
      <div class="bank warning" v-if="player.faces_uprising"><b>!</b><span>起义</span></div>
    </div>

    <div class="technology-grid">
      <div
        v-for="column in technologyColumns"
        :key="column.kind"
        class="technology-column"
        :class="`column-${column.kind}`"
      >
        <span v-if="militaryTechnologyKindNames[column.kind]" class="military-technology-kind-label">
          {{ militaryTechnologyKindNames[column.kind] }}
        </span>
        <article
          v-for="{ id, technology } in column.technologies"
          :key="id"
          class="technology-card"
          :class="[`tech-${technology.kind}`, `color-${technology.color}`]"
          :title="technology.card_face?.rules_zh || undefined"
        >
          <span class="tech-age">{{ ageLabel(technology.age) }}</span>
          <strong>{{ technology.name_zh }}</strong>
          <div class="technology-card-bottom">
            <div class="technology-token-row" :title="`${technology.workers} 名工人`" :aria-label="`${technology.workers} 名工人`">
              <template v-if="technology.workers <= 8">
                <span v-for="point in technology.workers" :key="point" class="yellow-slot filled technology-token" aria-hidden="true" />
              </template>
              <span v-else class="technology-token-count">
                <span class="yellow-slot filled technology-token" aria-hidden="true" />× {{ technology.workers }}
              </span>
            </div>
            <div
              v-if="technology.kind === 'farm' || technology.kind === 'mine'"
              class="technology-token-row"
              :title="`${technology.blue_tokens} 个蓝箱`"
              :aria-label="`${technology.blue_tokens} 个蓝箱`"
            >
              <template v-if="technology.blue_tokens <= 8">
                <span v-for="point in technology.blue_tokens" :key="point" class="blue-slot filled technology-token" aria-hidden="true" />
              </template>
              <span v-else class="technology-token-count">
                <span class="blue-slot filled technology-token" aria-hidden="true" />× {{ technology.blue_tokens }}
              </span>
            </div>
            <div v-if="technology.build_cost !== null" class="technology-card-cost-row">
              <span
                class="technology-build-cost"
                :title="technology.effective_build_cost !== technology.build_cost
                  ? `印刷建造费用：${technology.build_cost} 矿石；当前实际费用：${technology.effective_build_cost} 矿石`
                  : `建造／征募费用：${technology.build_cost} 矿石`"
              ><b>{{ technology.build_cost }}</b><span aria-hidden="true">{{ symbols.ore }}</span></span>
            </div>
            <div class="technology-card-output">
              <ProductionMarks
                v-if="markedTechnologyKinds.has(technology.kind)"
                :kind="technology.kind"
                :production="technology"
              />
            </div>
          </div>
        </article>
      </div>
    </div>

    <div class="board-card-row">
      <div class="board-wonder-leader-group">
    <div v-if="player.unfinished_wonder" class="wonder-zone">
      <span class="zone-label">在建奇观</span>
      <CivilCard
        :card="player.unfinished_wonder"
        :wonder-progress="player.unfinished_wonder_progress"
        :interactive="active && availableWonderActions.length > 0"
        :selected="wonderPickerOpen && active"
        compact
        @activate="wonderPickerOpen = !wonderPickerOpen"
      />
      <div v-if="active && wonderPickerOpen && availableWonderActions.length" class="card-action-picker wonder-action-picker">
        <strong>选择建造阶段与支付方式</strong>
        <button
          v-for="action in availableWonderActions"
          :key="JSON.stringify(action)"
          type="button"
          @click="$emit('play', action)"
        >
          建造 {{ action.stages }} 个阶段 · {{ action.resource_cost }} {{ wonderCostLabel(action.wonder_id) }} · 1 白点
          <small v-if="hasAlternativeWonderPayment(action)">支付后{{ wonderTokenLocation(action.wonder_id) }}蓝箱：{{ tokenLayoutLabel(action.payment) }}</small>
          <small v-if="action.food_gain">完工后粮食蓝箱：{{ tokenLayoutLabel(action.food_gain) }}</small>
        </button>
      </div>
    </div>

    <div v-if="player.completed_wonders.length" class="completed-wonders-zone">
      <span class="zone-label">已完成奇观</span>
      <div class="completed-wonders">
        <div
          v-for="card in player.completed_wonders"
          :key="card.card_id"
          class="completed-wonder-entry"
        >
          <CivilCard
            :card="card" completed-wonder compact
            :interactive="(active && !!wonderAbilityActions?.some(action => action.wonder_id === card.card_id)) || (card.card_id === 'united_nations' && unitedNationsRevealed)"
            :selected="selectedWonderAbility === card.card_id && !!selectedWonderAbilityAction"
            @activate="activateCompletedWonder(card.card_id)"
          />
          <small v-if="card.card_id === 'united_nations' && unitedNationsRevealed">已展示事件 · 点击查看</small>
          <small v-if="active && ['ocean_liner_service', 'harvard_college'].includes(card.card_id)">
            {{ player.wonder_abilities_used_this_turn.includes(card.card_id) ? '本回合已使用' : '本回合未使用' }}
          </small>
          <small v-if="card.attached_leader_name" class="homer-legacy-card" title="荷马留下的永久笑脸；即使奇观被摧毁也保留">{{ card.attached_leader_name }} · {{ symbols.happiness }}</small>
        </div>
      </div>
      <div v-if="active && selectedWonderAbilityAction" class="card-action-picker">
        <button v-for="action in selectedWonderAbilityActions" :key="JSON.stringify(action)"
                type="button" @click="emit('play', action)">
          <template v-if="action.type === 'exchange_wonder_tokens'">
            归还 {{ action.tokens }} 个蓝箱 · 获得 {{ symbols.ore }}{{ action.tokens * 2 }} · 不消耗行动点
            <small>入库后矿山蓝箱：{{ tokenLayoutLabel(action.resource_gain) }}</small>
          </template>
          <template v-else>免费增加 1 人口 · 不消耗行动点和粮食</template>
        </button>
      </div>
    </div>

    <div v-if="player.colonies.length" class="completed-wonders-zone">
      <span class="zone-label">殖民地</span>
      <div class="completed-wonders">
        <div v-for="colony in player.colonies" :key="colony.instance_id" class="completed-colony-entry">
          <MilitaryCardFace :card="colony" />
        </div>
      </div>
    </div>

    <div v-if="player.leader" class="leader-zone" :class="{ 'ability-expanded': active && leaderPickerOpen && (!!leaderAbilityActions?.length || joanPeekAvailable || flemingPeekAvailable) }">
      <span class="zone-label">在任领袖</span>
      <CivilCard :card="player.leader" compact
        :interactive="active && (!!leaderAbilityActions?.length || joanPeekAvailable || flemingPeekAvailable)"
        :selected="leaderPickerOpen && (!!leaderAbilityActions?.length || joanPeekAvailable || flemingPeekAvailable)"
        @activate="leaderPickerOpen = !leaderPickerOpen" />
      <div v-if="active && leaderPickerOpen && (leaderAbilityActions?.length || joanPeekAvailable || flemingPeekAvailable)" class="card-action-picker">
        <button v-if="joanPeekAvailable" type="button" @click="$emit('peekJoan')">
          查看当前事件堆顶
        </button>
        <button v-if="flemingPeekAvailable" type="button" @click="$emit('openFlemingPeek')">
          查看上次窥探的军事手牌快照
        </button>
        <button v-if="alexanderAction" type="button" @click="$emit('play', alexanderAction)">
          发动技能 · 移除亚历山大 · 黄色银行 +1 人口
        </button>
        <button v-if="catherineAction" type="button" @click="$emit('play', catherineAction)">
          发动技能 · 军力较低的对手各从黄银行最多失去 1 黄
        </button>
        <span v-if="player.leader.card_id === 'catherine_the_great' && player.catherine_used_this_game">政治技能本局已使用</span>
        <strong v-if="columbusActions.length">哥伦布：选择手牌中的地区直接殖民，随后移除领袖</strong>
        <button v-for="action in columbusActions" :key="action.instance_id" type="button" @click="$emit('play', action)">
          殖民 · {{ columbusTerritoryName(action.instance_id) }}
        </button>
        <strong v-if="bachUpgradeActions.length">巴赫：选择要改造的城市建筑与剧院</strong>
        <strong v-if="churchillActions.length">丘吉尔：本回合选择一项</strong>
        <button v-for="action in churchillActions" :key="action.benefit" type="button" @click="$emit('play', action)">
          {{ action.benefit === 'culture' ? '获得 3 文化' : `获得 3${symbols.science} 临时科技与 3${symbols.ore} 临时军事资源` }}
        </button>
        <button v-for="action in barbarossaActions" :key="JSON.stringify(action)" type="button" @click="$emit('play', action)">
          增加人口并征募 {{ player.technologies[action.technology_id]?.name_zh }}
          · {{ symbols.food }}{{ player.leader_ability_costs[action.technology_id]?.food }}
          · {{ symbols.ore }}{{ player.leader_ability_costs[action.technology_id]?.ore }} · 1军事行动
        </button>
        <button v-for="action in bachUpgradeActions" :key="JSON.stringify(action)" type="button" @click="$emit('play', action)">
          {{ technologyName(action.source_id) }} → {{ technologyName(action.target_id) }}
          · 从矿山支付 {{ orePaymentCost(action.payment) }} {{ symbols.ore }} · 1白点
          <small v-if="hasAlternativeBachPayment(action)">支付后矿山蓝箱：{{ tokenLayoutLabel(action.payment) }}</small>
        </button>
      </div>
      <small v-if="active && player.leader.card_id === 'hammurabi'">
        {{ player.hammurabi_used_this_turn ? '本回合已使用' : '本回合未使用' }}
      </small>
      <small v-if="active && player.leader.card_id === 'johannes_gutenberg'">
        {{ player.gutenberg_used_this_turn ? '本回合已使用' : '本回合未使用' }}
      </small>
      <small v-if="active && player.leader.card_id === 'johann_sebastian_bach'">
        {{ player.bach_used_this_turn ? '本回合已使用' : '本回合未使用' }}
      </small>
      <small v-if="active && player.leader.card_id === 'winston_churchill'">
        {{ player.churchill_used_this_turn ? '本回合已使用' : '本回合未使用' }}
      </small>
      <small v-if="player.leader.card_id === 'saladin'">
        当前效果：{{ player.saladin_bonus === 'strength' ? '军力 +2' : player.saladin_bonus === 'civil_actions' ? '内政行动点 +1' : '尚未选择' }}
      </small>
    </div>
      </div>
      <div class="special-technology-row">
        <div
          v-for="entry in specialTechnologyEntries"
          :key="entry.kind"
          class="special-technology-slot"
        >
          <span v-if="entry.technology" class="special-technology-label">{{ entry.label }}</span>
          <article
            v-if="entry.technology"
            class="technology-card special-technology-card"
            :class="[`tech-${entry.technology.kind}`, `color-${entry.technology.color}`]"
            :title="entry.technology.card_face?.rules_zh || undefined"
          >
            <span class="tech-age">{{ ageLabel(entry.technology.age) }}</span>
            <strong>{{ entry.technology.name_zh }}</strong>
            <TechnologyBadges
              v-if="entry.technology.card_face"
              :card="entry.technology.card_face"
              detailed-tooltip
            />
          </article>
        </div>
      </div>
    </div>

    <p v-if="player.hybrid_war_happiness_penalty" class="aggression-outcome">
      混合战争期间：幸福 −{{ player.hybrid_war_happiness_penalty }}
    </p>
    <TokenBanks
      :blue-bank="player.blue_bank"
      :yellow-bank="player.yellow_bank"
      :required-happiness="player.required_happiness"
      :happiness="player.happiness"
      :worker-pool="player.worker_pool"
      :discontent-workers="player.discontent_workers"
      :ignored-discontent-workers="player.ignored_discontent_workers"
      :population-cost="player.population_cost"
      :corruption="player.corruption"
      :food-consumption="player.food_consumption"
    >
      <template #government>
      <div class="government">
        <small
          v-if="player.future_yellow_tokens"
          class="future-yellow-tokens"
          :title="`未来黄色标记：${player.future_yellow_tokens} 个；每次时代末扣黄点后，1个进入黄色银行`"
        >未来黄点 <i v-for="token in player.future_yellow_tokens" :key="token" class="yellow-slot filled" /></small>
        <span class="government-age">{{ ageLabel(player.government_details.age) }}</span>
        <strong>{{ player.government_details.name_zh }}</strong>
        <span v-if="player.government_card_face" class="government-costs">
          和平 {{ symbols.science }}{{ player.government_card_face.research_cost }} · 革命 {{ symbols.science }}{{ player.government_card_face.revolution_cost }}
        </span>
        <TechnologyBadges :card="governmentBadgeCard" :detailed-tooltip="!!player.government_card_face" />
        <span
          v-if="player.government_details.urban_building_limit !== null"
          class="government-urban-limit"
          :title="`每类城市建筑最多 ${player.government_details.urban_building_limit} 名工人`"
        >{{ player.government_details.urban_building_limit }}</span>
      </div>
      </template>
    </TokenBanks>

    <PlayerHand :player="player" />
  </section>
</template>
