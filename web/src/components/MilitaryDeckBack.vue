<script setup lang="ts">
defineProps<{ age: number }>()
const ageLabel = (age: number) => age === 0 ? 'A' : ['?', 'I', 'II', 'III'][age] ?? '?'
</script>

<template>
  <span class="deck-back" aria-hidden="true">{{ ageLabel(age) }}</span>
</template>
