<script setup lang="ts">
import symbols from '../symbols'
import type { MilitaryCatalogCard } from '../types'

defineProps<{
  card: MilitaryCatalogCard
  discarded?: boolean
}>()

const ageLabel = (age: number) => ['?', 'I', 'II', 'III'][age] ?? '?'
</script>

<template>
  <div class="civil-card military-bonus-card" :class="{ discarded }" :aria-label="`${card.name_zh || card.name_en}：军力加值 ${card.bonus_strength}，殖民加值 ${card.bonus_colonization}`">
    <span class="military-bonus-brown" aria-hidden="true" />
    <svg class="military-bonus-divider" viewBox="0 0 100 100" preserveAspectRatio="none" aria-hidden="true">
      <line x1="0" y1="60" x2="100" y2="40" />
    </svg>
    <span class="military-bonus-age">{{ ageLabel(card.age) }}</span>
    <span class="military-bonus-strength"><span aria-hidden="true">{{ symbols.strength }}</span>{{ card.bonus_strength }}</span>
    <span class="military-bonus-colonization"><span aria-hidden="true">{{ symbols.colonization }}</span>{{ card.bonus_colonization }}</span>
    <span class="military-bonus-name">{{ card.name_zh || card.name_en }}</span>
  </div>
</template>
