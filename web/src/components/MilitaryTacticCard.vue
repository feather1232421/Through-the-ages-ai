<script setup lang="ts">
import { computed } from 'vue'
import symbols from '../symbols'
import type { MilitaryCatalogCard, TacticUnit } from '../types'

const props = defineProps<{ card: MilitaryCatalogCard }>()

const ageLabel = (age: number) => ['?', 'I', 'II', 'III'][age] ?? '?'
const unitSymbols: Record<TacticUnit, string> = {
  infantry: symbols.infantry,
  cavalry: symbols.cavalry,
  artillery: symbols.artillery,
}
const unitNames: Record<TacticUnit, string> = {
  infantry: '步兵',
  cavalry: '骑兵',
  artillery: '炮兵',
}
const description = computed(() => {
  const face = props.card.tactic_face
  if (!face) return props.card.name_zh || props.card.name_en
  const units = face.units.map(unit => unitNames[unit]).join('、')
  const strength = face.strengths.join('／') + (face.strength_note ? `，${face.strength_note}` : '')
  return `${props.card.name_zh || props.card.name_en}：${units}；印刷军力 ${strength}`
})
</script>

<template>
  <div class="civil-card military-tactic-card" :title="description" :aria-label="description" tabindex="0">
    <span class="military-tactic-age">{{ ageLabel(card.age) }}</span>
    <span class="military-tactic-kind">阵型</span>
    <strong>{{ card.name_zh || card.name_en }}</strong>
    <div v-if="card.tactic_face" class="military-tactic-units" aria-hidden="true">
      <span v-for="(unit, index) in card.tactic_face.units" :key="index">{{ unitSymbols[unit] }}</span>
    </div>
    <div v-if="card.tactic_face" class="military-tactic-strength" aria-hidden="true">
      <span>{{ symbols.strength }}</span>
      <b>{{ card.tactic_face.strengths[0] }}</b>
      <small v-if="card.tactic_face.strengths.length > 1">{{ card.tactic_face.strengths[1] }}</small>
      <small v-if="card.tactic_face.strength_note" class="military-tactic-formula">＋较低等级</small>
    </div>
  </div>
</template>
