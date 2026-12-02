<script setup lang="ts">
import symbols from '../symbols'
import CultureIcon from './CultureIcon.vue'
import type { TerritoryRewardKind, TerritoryRewardMark } from '../types'

defineProps<{ marks: TerritoryRewardMark[]; choice?: boolean }>()

const rewardSymbols: Partial<Record<TerritoryRewardKind, string>> = {
  science: symbols.science,
  ore: symbols.ore,
  food: symbols.food,
  strength: symbols.strength,
}
</script>

<template>
  <div class="territory-reward-group" :class="{ choice }" aria-hidden="true">
    <template v-for="(mark, index) in marks" :key="index">
      <span v-if="choice && index > 0" class="territory-choice-separator">/</span>
      <span v-if="mark[0] === 'military_cards'" class="territory-card-backs">
        <i v-for="cardIndex in mark[1]" :key="cardIndex" />
      </span>
      <span v-else-if="mark[0] === 'population'" class="territory-population">
        <small>工人池</small><b>↑{{ mark[1] }}</b>
      </span>
      <span v-else-if="['yellow', 'blue', 'blue_loss', 'white', 'red'].includes(mark[0])" class="territory-token-sequence">
        <b v-if="mark[0] === 'blue_loss'" class="territory-minus">−</b>
        <i v-for="tokenIndex in mark[1]" :key="tokenIndex" class="territory-reward-token" :class="mark[0]" />
      </span>
      <span v-else-if="mark[0] === 'happiness'" class="territory-happiness">{{ symbols.happiness.repeat(mark[1]) }}</span>
      <span v-else class="territory-value"><span><CultureIcon v-if="mark[0] === 'culture'" /><template v-else>{{ rewardSymbols[mark[0]] }}</template></span><b>{{ mark[1] }}</b></span>
    </template>
  </div>
</template>
