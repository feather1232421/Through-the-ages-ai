<script setup lang="ts">
import type { ModelCatalog } from '../api'
defineProps<{ label: string; human?: boolean; count: number; catalog: ModelCatalog | null }>()
const selected = defineModel<string>({ required: true })
</script>

<template>
  <fieldset class="seat-buttons">
    <legend>{{ label }}</legend>
    <button v-if="human" type="button" :aria-pressed="selected === 'human'" @click="selected = 'human'">真人</button>
    <button type="button" :aria-pressed="selected === 'random'" @click="selected = 'random'">随机 AI</button>
    <button type="button" :aria-pressed="selected === 'rule'" @click="selected = 'rule'">规则 AI</button>
    <template v-if="count === 2">
      <button v-for="model in catalog?.models" :key="model.id" type="button"
        :aria-pressed="selected === model.id" @click="selected = model.id">{{ model.title }}</button>
    </template>
  </fieldset>
</template>
