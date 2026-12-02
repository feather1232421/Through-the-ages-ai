<script setup lang="ts">
import { computed, ref } from 'vue'
import type { EventOriginCount, MilitaryHandCard } from '../types'
import MilitaryCardFace from './MilitaryCardFace.vue'
import MilitaryDeckBack from './MilitaryDeckBack.vue'

const props = defineProps<{
  latestRevealedEvent: MilitaryHandCard | null
  latestResultText?: string | null
  currentEventsByAge: Array<{ age: number; count: number }>
  originSnapshot: EventOriginCount[]
  revealedSinceShuffle: number
  playerNames?: string[]
  pastEventCount: number
  knownCurrentEvents: MilitaryHandCard[]
}>()
defineEmits<{ closed: [] }>()

const dialog = ref<HTMLDialogElement | null>(null)
const remainingBacks = computed(() => [...props.currentEventsByAge]
  .sort((left, right) => left.age - right.age)
  .flatMap(group => Array.from({ length: group.count }, () => group.age)))
const ageLabel = (age: number) => age === 0 ? 'A' : ['?', 'I', 'II', 'III'][age] ?? '?'
function sourceLabel(origin: EventOriginCount): string {
  if (origin.source === 'opening') return '开局事件'
  if (origin.source === 'unknown' || origin.player_id === null) return '来源未记录'
  return props.playerNames?.[origin.player_id] || `玩家 ${origin.player_id + 1}`
}

function open() {
  if (!dialog.value?.open) dialog.value?.showModal()
}

function closeOnBackdrop(event: MouseEvent) {
  if (event.target === dialog.value) dialog.value?.close()
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="military-catalog-dialog current-events-dialog"
    @click="closeOnBackdrop" @close="$emit('closed')">
    <div class="military-catalog-header">
      <div><span class="eyebrow">公开事件区</span><h2>当前事件牌堆</h2></div>
      <button type="button" class="catalog-close" aria-label="关闭当前事件窗口" @click="dialog?.close()">×</button>
    </div>
    <div class="current-events-content">
      <section class="current-events-latest">
        <h3>最新翻出的事件 <small>过去事件 {{ pastEventCount }} 张</small></h3>
        <div v-if="latestRevealedEvent" class="current-events-latest-body">
          <MilitaryCardFace :card="latestRevealedEvent" />
          <div>
            <strong>{{ latestRevealedEvent.name_zh || latestRevealedEvent.name_en }}</strong>
            <p>{{ latestRevealedEvent.effect_zh || '这张牌的效果说明尚未录入。' }}</p>
            <p v-if="latestResultText" class="current-events-result">{{ latestResultText }}</p>
          </div>
        </div>
        <p v-else class="current-events-empty">尚未翻出事件。</p>
      </section>
      <section class="current-events-remaining">
        <h3>剩余事件 <small>{{ remainingBacks.length }} 张</small></h3>
        <p>只显示时代和张数；同一时代的牌背不显示具体顺序。</p>
        <div class="current-events-backs">
          <div v-for="(age, index) in remainingBacks" :key="index"
            class="military-deck-pile military-card-back-frame" role="img"
            :aria-label="`${ageLabel(age)} 时代事件牌背`">
            <MilitaryDeckBack :age="age" />
          </div>
          <span v-if="!remainingBacks.length" class="current-events-empty">当前事件堆为空</span>
        </div>
      </section>
      <section v-if="originSnapshot.length">
        <h3>洗入时的放置来源 <small>此后已翻出 {{ revealedSinceShuffle }} 张</small></h3>
        <p>以下是洗牌时的公开构成；翻牌后无法据此确定各玩家还剩几张。</p>
        <div class="event-origin-summary">
          <span v-for="origin in originSnapshot"
            :key="`${origin.source}-${origin.player_id}-${origin.age}`">
            {{ sourceLabel(origin) }} · {{ ageLabel(origin.age) }} 时代 {{ origin.count }} 张
          </span>
        </div>
      </section>
      <section v-if="knownCurrentEvents.length">
        <h3>你已见过的当前堆事件 <small>{{ knownCurrentEvents.length }} 张</small></h3>
        <p>仅显示已见牌；下面的排列与当前牌堆顺序无关。</p>
        <div class="known-event-cards">
          <div v-for="card in knownCurrentEvents" :key="card.instance_id" :title="card.effect_zh || ''">
            <MilitaryCardFace :card="card" />
            <small>{{ card.name_zh || card.name_en }}</small>
          </div>
        </div>
      </section>
    </div>
  </dialog>
</template>
