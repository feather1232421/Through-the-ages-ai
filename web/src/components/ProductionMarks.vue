<script setup lang="ts">
import symbols from '../symbols'
import CultureIcon from './CultureIcon.vue'
import type { ProductionStats } from '../types'

defineProps<{
  kind: string
  production: ProductionStats
}>()
</script>

<template>
  <div class="production-marks" :class="`production-${kind}`" aria-label="单名工人产出">
    <span v-if="production.food" class="production-resource production-food" :title="`每个蓝箱代表 ${production.food} 粮食`">
      <span aria-hidden="true">{{ symbols.food }}</span><b>{{ production.food }}</b>
    </span>
    <span v-if="production.ore" class="production-resource production-ore" :title="`每个蓝箱代表 ${production.ore} 矿石`">
      <span aria-hidden="true">{{ symbols.ore }}</span><b>{{ production.ore }}</b>
    </span>
    <span v-if="production.culture_production" class="production-culture" :title="`每名工人提供 ${production.culture_production} 文化增速`"><CultureIcon />{{ production.culture_production }}</span>
    <span v-if="production.science_production" class="production-science" :title="`每名工人提供 ${production.science_production} 科技增速`">{{ symbols.science }}{{ production.science_production }}</span>
    <span v-if="production.strength" class="production-strength" :title="`${['infantry', 'cavalry', 'artillery', 'air_force'].includes(kind) ? '每个单位' : '每名工人'}提供 ${production.strength} 军力`">{{ symbols.strength }}{{ production.strength }}</span>
    <span v-if="production.happiness" class="production-happiness" :title="`每名工人提供 ${production.happiness} 笑脸`">{{ symbols.happiness.repeat(production.happiness) }}</span>
  </div>
</template>
