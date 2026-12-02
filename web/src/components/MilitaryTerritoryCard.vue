<script setup lang="ts">
import type { MilitaryCatalogCard } from '../types'
import TerritoryRewardGroup from './TerritoryRewardGroup.vue'

defineProps<{ card: MilitaryCatalogCard }>()

const ageLabel = (age: number) => ['?', 'I', 'II', 'III'][age] ?? '?'
</script>

<template>
  <div
    class="civil-card military-event-card military-territory-card"
    :title="card.effect_zh ?? undefined"
    :aria-label="`${card.name_zh || card.name_en}：${card.effect_zh || ''}`"
    tabindex="0"
  >
    <span class="military-event-age">{{ ageLabel(card.age) }}</span>
    <span class="military-event-kind">事件·地区</span>
    <strong>{{ card.name_zh || card.name_en }}</strong>
    <div v-if="card.territory_rewards" class="territory-reward-panel">
      <TerritoryRewardGroup class="territory-center" :marks="card.territory_rewards.center" :choice="card.territory_rewards.center.length > 1" />
      <TerritoryRewardGroup v-if="card.territory_rewards.lower" class="territory-lower" :marks="card.territory_rewards.lower" />
      <TerritoryRewardGroup v-if="card.territory_rewards.left" class="territory-left" :marks="card.territory_rewards.left" />
      <TerritoryRewardGroup v-if="card.territory_rewards.right" class="territory-right" :marks="card.territory_rewards.right" />
    </div>
  </div>
</template>
