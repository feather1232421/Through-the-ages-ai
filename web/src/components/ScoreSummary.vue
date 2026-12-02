<script setup lang="ts">
import symbols from '../symbols'
import CultureIcon from './CultureIcon.vue'
import type { PlayerView } from '../types'

defineProps<{
  players: PlayerView[]
  currentPlayer: number
  startingPlayer: number
  playerNames?: string[]
}>()
</script>

<template>
  <section class="score-summary">
    <div
      v-for="player in players"
      :key="player.player_id"
      class="score-row"
      :class="{ current: player.player_id === currentPlayer }"
    >
      <strong>
        {{ playerNames?.[player.player_id] || `玩家 ${player.player_id + 1}` }}
        <small class="player-order">顺位 {{ player.player_id + 1 }}</small>
        <span v-if="player.player_id === startingPlayer" title="起始玩家">★</span>
      </strong>
      <span title="文化"><CultureIcon class="culture-note" /> {{ player.culture }} <small>+{{ player.culture_production }}</small></span>
      <span title="科技">{{ symbols.science }} {{ player.science }} <small>+{{ player.science_production }}</small></span>
      <span title="军力">{{ symbols.strength }} {{ player.strength }}</span>
      <span title="殖民加成">{{ symbols.colonization }} {{ player.colonization_bonus }}</span>
      <span title="粮食">
        {{ symbols.food }} {{ player.food }}
        <small>+{{ player.food_production }}</small>
        <small v-if="player.food_consumption" class="loss">−{{ player.food_consumption }}</small>
      </span>
      <span title="矿石">{{ symbols.ore }} {{ player.ore }} <small>+{{ player.ore_production }}</small></span>
      <span v-if="player.corruption" class="penalty" title="腐败">腐败 −{{ player.corruption }}</span>
      <span
        class="action-points civil-points"
        :title="`内政行动 ${player.available_civil_actions}/${player.civil_actions}`"
      >
        <span class="action-name">内政</span>
        <span class="action-token-list" aria-hidden="true">
          <i
            v-for="index in Math.max(player.civil_actions, player.available_civil_actions)"
            :key="index"
            class="action-token"
            :class="{ available: index <= player.available_civil_actions }"
          />
        </span>
        <small class="action-count">{{ player.available_civil_actions }}/{{ player.civil_actions }}</small>
      </span>
      <span
        class="action-points military-points"
        :title="`军事行动 ${player.available_military_actions}/${player.military_actions}`"
      >
        <span class="action-name">军事</span>
        <span class="action-token-list" aria-hidden="true">
          <i
            v-for="index in Math.max(player.military_actions, player.available_military_actions)"
            :key="index"
            class="action-token"
            :class="{ available: index <= player.available_military_actions }"
          />
        </span>
        <small class="action-count">{{ player.available_military_actions }}/{{ player.military_actions }}</small>
      </span>
    </div>
  </section>
</template>
