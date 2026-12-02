<script setup lang="ts">
import symbols from '../symbols'
import type { CardFace } from '../types'
import ProductionMarks from './ProductionMarks.vue'
import TechnologyBadges from './TechnologyBadges.vue'

defineProps<{
  card: CardFace | null
  interactive?: boolean
  selected?: boolean
  compact?: boolean
  effectiveResearchCost?: number
  wonderProgress?: number
  completedWonder?: boolean
}>()

defineEmits<{ activate: [] }>()

const ageLabel = (age: number) => age === 0 ? 'A' : ['?', 'I', 'II', 'III'][age]

const kindNames = {
  leader: '领袖',
  wonder: '奇观',
  action: '行动',
  technology: '科技',
}

const statusNames = {
  implemented: '已接入',
  partially_implemented: '部分效果待实现',
  playable_no_effect: '能力待实现',
  not_implemented: '效果待实现',
}

function showTechnologyEffects(card: CardFace): boolean {
  return card.effect_badges.length > 0
    && (card.kind === 'wonder' || card.kind === 'leader' || (card.kind === 'technology'
      && (card.technology_kind === 'government'
        || card.technology_kind?.endsWith('_special') === true)))
}

function cardTitle(card: CardFace | null, effectiveResearchCost?: number): string | undefined {
  if (!card) return undefined
  const actualCost = effectiveResearchCost !== undefined
    && effectiveResearchCost !== card.research_cost
    ? `当前研发费用：${effectiveResearchCost} 科技点` : ''
  return [card.name_zh, card.rules_zh, actualCost, statusNames[card.implementation_status]]
    .filter(Boolean)
    .join('\n')
}

function visualClass(card: CardFace | null): string {
  return card ? `color-${card.color}` : 'empty'
}
</script>

<template>
  <button
    class="civil-card"
    :class="[
      visualClass(card),
      { interactive, selected, compact, 'wonder-ruins': card?.destroyed,
        'has-technology-footer': card !== null && (card.kind === 'technology' || card.kind === 'wonder' || card.kind === 'leader')
          && (showTechnologyEffects(card) || !!(card.civil_actions || card.military_actions)),
        'has-technology-effects': card !== null && showTechnologyEffects(card),
        'has-technology-production': card !== null && card.production !== null },
    ]"
    :aria-disabled="!interactive"
    :tabindex="interactive ? 0 : -1"
    type="button"
    :title="cardTitle(card, effectiveResearchCost)"
    @click="interactive && $emit('activate')"
  >
    <template v-if="card">
      <span class="age">{{ ageLabel(card.age) }}</span>
      <span
        v-if="card.kind === 'technology' && card.research_cost !== null"
        class="research-cost"
        :class="{ dual: card.revolution_cost !== null }"
      >
        <b title="和平研发科技点费用">{{ symbols.science }} {{ card.research_cost }}</b>
        <b
          v-if="card.revolution_cost !== null"
          title="革命科技点费用"
        >＋ {{ card.revolution_cost }}</b>
      </span>
      <span class="kind">{{ card.destroyed ? '废墟' : kindNames[card.kind] }}</span>
      <strong>{{ card.name_zh || card.name }}</strong>
      <div v-if="card.kind === 'wonder' && !card.destroyed && !completedWonder && (card.wonder_costs.length || card.wonder_cost_kind === 'food')" class="wonder-stage-track">
        <span
          v-for="(cost, index) in card.wonder_costs"
          :key="index"
          class="wonder-stage"
        >
          <b>{{ cost }}</b>
          <i :class="{ built: index < (wonderProgress ?? 0) }" />
        </span>
        <em :title="card.wonder_cost_kind === 'food' ? '粮食' : '矿石'">{{ card.wonder_cost_kind === 'food' ? symbols.food : symbols.ore }}</em>
      </div>
      <div v-if="completedWonder && card.card_id === 'louvre_museum' && !card.destroyed && card.retained_wonder_tokens > 0" class="wonder-stage-track" aria-label="卢浮宫保留的蓝箱">
        <span v-for="(_, index) in card.wonder_costs" :key="index" class="wonder-stage">
          <i :class="{ built: index < card.retained_wonder_tokens }" />
        </span>
      </div>
      <ProductionMarks
        v-if="card.production && card.technology_kind"
        class="civil-card-production"
        :kind="card.technology_kind"
        :production="card.production"
      />
      <TechnologyBadges v-if="card.kind === 'technology' || card.kind === 'wonder' || card.kind === 'leader'" :card="card" />
      <span
        v-if="card.technology_kind === 'government' && card.urban_building_limit !== null"
        class="government-urban-limit"
        :title="`每类城市建筑最多 ${card.urban_building_limit} 名工人`"
      >{{ card.urban_building_limit }}</span>
    </template>
    <span v-else class="empty-label">空位</span>
  </button>
</template>
