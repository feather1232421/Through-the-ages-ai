<script setup lang="ts">
import type { MilitaryCatalogCard } from '../types'

defineProps<{ card: MilitaryCatalogCard }>()

const ageLabel = (age: number) => age === 0 ? 'A' : ['?', 'I', 'II', 'III'][age] ?? '?'
</script>

<template>
  <div
    class="civil-card military-event-card"
    :title="card.effect_zh ?? undefined"
    :aria-label="`${card.name_zh || card.name_en}：${card.effect_zh || ''}`"
    tabindex="0"
  >
    <span class="military-event-age">{{ ageLabel(card.age) }}</span>
    <span class="military-event-kind">事件</span>
    <strong>{{ card.name_zh || card.name_en }}</strong>
  </div>
</template>
