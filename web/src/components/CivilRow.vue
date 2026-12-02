<script setup lang="ts">
import CivilCard from './CivilCard.vue'
import MilitaryDeckBack from './MilitaryDeckBack.vue'
import type { CardFace } from '../types'

defineProps<{
  cards: Array<CardFace | null>
  costs: number[]
  legalSlots: Set<number>
  currentAge: number
  civilDeckCount: number
  militaryDeckCount: number | null
  currentEventCount: number
  currentEventsByAge: Array<{ age: number; count: number }>
  futureEventCount: number
  futureEventsByAge: Array<{ age: number; count: number }>
  commonTacticCount: number
}>()

defineEmits<{ take: [slot: number]; openMilitaryCatalog: []; openCivilCatalog: []; openCurrentEvents: []; openFutureEvents: []; openTactics: [] }>()

const ageLabel = (age: number) => age === 0 ? 'A' : ['?', 'I', 'II', 'III'][age] ?? '结束'
</script>

<template>
  <section class="table-section civil-row-section">
    <div class="section-title">
      <div>
        <span class="eyebrow">公开牌列</span>
        <h2>内政牌列</h2>
      </div>
      <div class="civil-deck-info">
        <button type="button" class="deck-pile deck-pile-button tactic-deck-pile" title="查看公共阵型与已公开的专有阵型" aria-label="查看阵型" @click="$emit('openTactics')">
          <span class="deck-back" aria-hidden="true">阵型</span>
          <div class="deck-count"><b>公共阵型</b><strong>{{ commonTacticCount }} <small>张</small></strong></div>
        </button>
        <button type="button" class="deck-pile deck-pile-button civil-deck-pile" title="查看本局内政牌目录；张数只计当前时代未抽出的牌" aria-label="查看本局内政牌目录" @click="$emit('openCivilCatalog')">
          <span class="deck-back" aria-hidden="true">{{ ageLabel(Math.min(currentAge, 3)) }}</span>
          <div class="deck-count"><b>内政牌堆</b><strong>{{ civilDeckCount }} <small>张</small></strong></div>
        </button>
        <button type="button" class="deck-pile deck-pile-button military-deck-pile" title="查看军事牌目录；张数为当前时代摸牌堆剩余牌数" aria-label="查看军事牌目录" @click="$emit('openMilitaryCatalog')">
          <MilitaryDeckBack :age="Math.min(currentAge, 3)" />
          <div class="deck-count"><b>军事牌堆</b><strong>{{ militaryDeckCount === null ? '无摸牌堆' : `${militaryDeckCount} 张` }}</strong></div>
        </button>
        <button type="button" class="deck-pile deck-pile-button event-deck-pile" title="查看当前事件堆：最新翻出的事件与剩余牌背" aria-label="查看当前事件牌堆" @click="$emit('openCurrentEvents')">
          <span class="deck-back" aria-hidden="true">事件</span>
          <div class="deck-count">
            <b>当前事件堆</b><strong>{{ currentEventCount }} <small>张</small></strong>
            <span class="event-age-counts" aria-label="当前事件堆时代分布">
              <span v-for="group in currentEventsByAge" :key="group.age">{{ ageLabel(group.age) }} 时代 {{ group.count }} 张</span>
              <span v-if="!currentEventsByAge.length">空</span>
            </span>
          </div>
        </button>
        <button type="button" class="deck-pile deck-pile-button event-deck-pile future-event-deck-pile" title="查看未来事件堆的公开张数与自己已见过的牌" aria-label="查看未来事件牌堆" @click="$emit('openFutureEvents')">
          <span class="deck-back" aria-hidden="true">未来</span>
          <div class="deck-count">
            <b>未来事件堆</b><strong>{{ futureEventCount }} <small>张</small></strong>
            <span class="event-age-counts" aria-label="未来事件堆时代分布">
              <span v-for="group in futureEventsByAge" :key="group.age">{{ ageLabel(group.age) }} 时代 {{ group.count }} 张</span>
              <span v-if="!futureEventsByAge.length">空</span>
            </span>
          </div>
        </button>
        <p>亮起的卡牌可以拿取</p>
      </div>
    </div>
    <div class="civil-row">
      <div
        v-for="(card, slot) in cards"
        :key="slot"
        class="row-slot"
        :class="`cost-${costs[slot]}`"
      >
        <span class="slot-cost" :title="`${costs[slot]} 个内政行动`" :aria-label="`${costs[slot]} 个内政行动`">
          <i v-for="point in costs[slot]" :key="point" class="action-token available" aria-hidden="true" />
          <span v-if="costs[slot] === 0">免费</span>
        </span>
        <CivilCard
          :card="card"
          :interactive="legalSlots.has(slot)"
          @activate="$emit('take', slot)"
        />
      </div>
    </div>
  </section>
</template>
