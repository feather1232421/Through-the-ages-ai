<script setup lang="ts">
import type { MilitaryCatalogCard } from '../types'

defineProps<{ card: MilitaryCatalogCard }>()

const ageLabel = (age: number) => ['?', 'I', 'II', 'III'][age] ?? '?'
</script>

<template>
  <div
    class="civil-card military-treaty-card"
    :title="card.effect_zh ?? undefined"
    :aria-label="`${card.name_zh || card.name_en}：${card.effect_zh || ''}`"
    tabindex="0"
  >
    <span class="military-treaty-age">{{ ageLabel(card.age) }}</span>
    <span class="military-treaty-kind">条约</span>
    <strong>{{ card.name_zh || card.name_en }}</strong>
  </div>
</template>
