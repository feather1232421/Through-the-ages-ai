<script setup lang="ts">
import type { MilitaryCatalogCard } from '../types'

defineProps<{ card: MilitaryCatalogCard }>()

const ageLabel = (age: number) => ['?', 'I', 'II', 'III'][age] ?? '?'
</script>

<template>
  <div
    class="civil-card military-war-card"
    :title="card.effect_zh ?? undefined"
    :aria-label="`${card.name_zh || card.name_en}：${card.red_action_count} 个军事行动点；${card.effect_zh || ''}`"
    tabindex="0"
  >
    <span class="military-war-age">{{ ageLabel(card.age) }}</span>
    <span class="military-war-actions" aria-hidden="true">
      <i v-for="actionIndex in card.red_action_count ?? 0" :key="actionIndex" />
    </span>
    <span class="military-war-kind">战争</span>
    <strong>{{ card.name_zh || card.name_en }}</strong>
  </div>
</template>
