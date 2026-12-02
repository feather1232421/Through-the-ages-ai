<script setup lang="ts">
import type { MilitaryCatalogCard } from '../types'
import MilitaryBonusCard from './MilitaryBonusCard.vue'
import MilitaryAggressionCard from './MilitaryAggressionCard.vue'
import MilitaryEventCard from './MilitaryEventCard.vue'
import MilitaryTerritoryCard from './MilitaryTerritoryCard.vue'
import MilitaryTacticCard from './MilitaryTacticCard.vue'
import MilitaryTreatyCard from './MilitaryTreatyCard.vue'
import MilitaryWarCard from './MilitaryWarCard.vue'

defineProps<{ card: MilitaryCatalogCard }>()
</script>

<template>
  <MilitaryBonusCard v-if="card.kind === 'bonus'" :card="card" />
  <MilitaryTerritoryCard v-else-if="card.kind === 'territory'" :card="card" />
  <MilitaryEventCard v-else-if="card.kind === 'event'" :card="card" />
  <MilitaryAggressionCard v-else-if="card.kind === 'aggression'" :card="card" />
  <MilitaryWarCard v-else-if="card.kind === 'war'" :card="card" />
  <MilitaryTacticCard v-else-if="card.kind === 'tactic'" :card="card" />
  <MilitaryTreatyCard v-else-if="card.kind === 'treaty'" :card="card" />
</template>
