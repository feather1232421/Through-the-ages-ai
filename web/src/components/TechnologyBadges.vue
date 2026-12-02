<script setup lang="ts">
import symbols from '../symbols'
import CultureIcon from './CultureIcon.vue'
import type { CardFace } from '../types'

type EffectKind = CardFace['effect_badges'][number]['kind']
type BadgeCard = Pick<CardFace, 'kind' | 'technology_kind' | 'civil_actions'
  | 'military_actions' | 'effect_badges' | 'rules_zh'>

defineProps<{
  card: BadgeCard
  detailedTooltip?: boolean
}>()

const effectSymbols: Record<EffectKind, string> = {
  ore_production: `${symbols.ore}`,
  culture: '',
  happiness: `${symbols.happiness}`,
  strength: `${symbols.strength}`,
  science: `${symbols.science}`,
  colonization: `${symbols.colonization}`,
  blue_tokens: '',
  yellow_tokens: '',
  wonder_stages: `${symbols.wonder_stages}`,
  construction_discount: `${symbols.construction_discount}`,
}

const effectNames: Record<EffectKind, string> = {
  ore_production: '每回合矿石产量',
  culture: '每回合文化增速',
  happiness: '笑脸',
  strength: '军力',
  science: '每回合科技增速',
  colonization: '殖民点数',
  blue_tokens: '额外蓝箱',
  yellow_tokens: '额外人口黄点',
  wonder_stages: '每个内政行动最多建造的奇观阶段',
  construction_discount: 'A／I／II／III 时代城市建筑资源减免',
}

function effectText(kind: EffectKind, value: number | string): string {
  if (kind === 'ore_production') return `${effectSymbols[kind]}+${value}`
  if (kind === 'happiness' && Number(value) < 0) {
    return `${symbols.unhappiness}`.repeat(-Number(value))
  }
  const symbol = effectSymbols[kind]
  if (kind === 'happiness') {
    return symbol.repeat(Number(value))
  }
  return `${symbol}${value}`
}

function effectColumn(kind: EffectKind): string {
  if (kind === 'construction_discount') return '1 / -1'
  if (kind === 'happiness') return '3'
  if (kind === 'strength' || kind === 'blue_tokens' || kind === 'wonder_stages') return '2'
  return '1'
}

const showTechnologyEffects = (card: BadgeCard) => card.effect_badges.length > 0
  && (card.kind === 'wonder' || card.kind === 'leader' || (card.kind === 'technology'
    && (card.technology_kind === 'government'
      || card.technology_kind?.endsWith('_special') === true)))
</script>

<template>
  <div
    v-if="(card.kind === 'technology' || card.kind === 'wonder' || card.kind === 'leader') && (showTechnologyEffects(card) || card.civil_actions || card.military_actions)"
    class="technology-card-footer"
    :class="{
      'inline-military-effect': card.technology_kind === 'military_special'
        && card.military_actions > 0,
      'inline-civil-blue-effect': card.technology_kind === 'civil_special'
        && card.civil_actions > 0
        && card.effect_badges.some(effect => effect.kind === 'blue_tokens'),
      'wonder-effect-layout': card.kind === 'wonder' || card.kind === 'leader',
      'centered-wonder-blue-effect': card.kind === 'wonder'
        && !card.effect_badges.some(effect => effect.kind === 'yellow_tokens'),
      'centered-leader-strength': card.kind === 'leader'
        && !card.civil_actions && !card.military_actions
        && card.effect_badges.length === 1 && card.effect_badges[0]?.kind === 'strength',
      'centered-wonder-strength': card.kind === 'wonder'
        && card.effect_badges.length === 1 && card.effect_badges[0]?.kind === 'strength',
      'centered-wonder-population': card.kind === 'wonder'
        && card.effect_badges.length === 1 && card.effect_badges[0]?.kind === 'yellow_tokens',
      'negative-happiness-layout': card.effect_badges.some(effect => effect.kind === 'happiness' && Number(effect.value) < 0),
      'inline-wonder-military-effect': card.kind === 'wonder'
        && !card.civil_actions
        && card.military_actions > 0
        && card.effect_badges.some(effect => effect.kind === 'happiness'),
      'inline-wonder-dual-action-effect': card.kind === 'wonder'
        && card.civil_actions > 0 && card.military_actions > 0,
      'inline-leader-military-effect': card.kind === 'leader'
        && card.military_actions > 0,
      'inline-leader-culture-action-effect': card.kind === 'leader'
        && card.military_actions > 0 && card.effect_badges.some(effect => effect.kind === 'culture'),
      'inline-leader-civil-culture-effect': card.kind === 'leader'
        && card.civil_actions > 0 && card.effect_badges.some(effect => effect.kind === 'culture'),
      'leader-ore-blue-effect': card.kind === 'leader'
        && card.effect_badges.some(effect => effect.kind === 'ore_production')
        && card.effect_badges.some(effect => effect.kind === 'blue_tokens'),
    }"
  >
    <div
      v-if="card.civil_actions || card.military_actions"
      class="technology-action-badges"
      :class="{ 'government-action-layout': card.technology_kind === 'government' }"
    >
      <span
        v-if="card.military_actions"
        class="military-action-badge"
        :title="detailedTooltip ? card.rules_zh : `${card.military_actions} 个军事行动`"
      >
        <i v-for="point in card.military_actions" :key="point">■</i>
      </span>
      <span
        v-if="card.civil_actions"
        class="civil-action-badge"
        :title="detailedTooltip ? card.rules_zh : `${card.civil_actions} 个内政行动`"
      >
        <i v-for="point in card.civil_actions" :key="point">■</i>
      </span>
    </div>
    <div
      v-if="showTechnologyEffects(card)"
      class="technology-effect-badges"
      aria-label="科技额外效果"
    >
      <span
        v-for="effect in card.effect_badges"
        :key="effect.kind"
        :class="`effect-${effect.kind}`"
        :style="{
          gridColumn: card.kind === 'wonder' && effect.kind === 'yellow_tokens'
            && card.effect_badges.length === 1 ? '2'
            : effect.kind === 'happiness' && Number(effect.value) < 0 ? '2'
            : card.kind === 'leader' && effect.kind === 'science'
              && card.effect_badges.some(badge => badge.kind === 'strength') ? '3'
            : card.kind === 'wonder' && (effect.kind === 'science'
            || effect.kind === 'colonization' || effect.kind === 'blue_tokens') ? '3'
            : card.kind === 'leader' && effect.kind === 'blue_tokens' ? '2'
            : card.kind === 'wonder' && effect.kind === 'strength'
              ? (card.effect_badges.length === 1 || card.effect_badges.some(badge => badge.kind === 'culture') ? '2' : '1')
              : (card.kind === 'wonder' || card.kind === 'leader') && effect.kind === 'happiness'
                ? '2' : effectColumn(effect.kind),
          gridRow: effect.kind === 'construction_discount' ? '2' : '1',
        }"
        :title="detailedTooltip ? card.rules_zh : `${effectNames[effect.kind]}：${effect.value}`"
      >
        <template v-if="effect.kind === 'blue_tokens'">
          <i
            v-for="point in Number(effect.value)"
            :key="point"
            class="blue-slot filled technology-bonus-blue-token"
            aria-hidden="true"
          />
        </template>
        <template v-else-if="effect.kind === 'yellow_tokens'">
          <i
            v-for="point in Number(effect.value)"
            :key="point"
            class="yellow-slot filled technology-bonus-yellow-token"
            aria-hidden="true"
          />
        </template>
        <template v-else-if="effect.kind === 'culture'"><CultureIcon />{{ effect.value }}</template>
        <template v-else>{{ effectText(effect.kind, effect.value) }}</template>
      </span>
    </div>
  </div>
</template>
