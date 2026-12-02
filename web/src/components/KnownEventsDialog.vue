<script setup lang="ts">
import { computed, ref } from 'vue'
import type { EventOriginCount, KnownEvent, MilitaryHandCard } from '../types'
import MilitaryCardFace from './MilitaryCardFace.vue'

const props = defineProps<{
  seenEvents: KnownEvent[]
  futureEventCount: number
  futureEventOriginsByAge: EventOriginCount[]
  playerNames?: string[]
}>()
const emit = defineEmits<{ closed: [] }>()
const dialog = ref<HTMLDialogElement | null>(null)
const featured = ref<MilitaryHandCard | null>(null)
const knownFuture = computed(() => props.seenEvents.filter(event => event.pile === 'future'))
const knownCurrent = computed(() => props.seenEvents.filter(event => event.pile === 'current'))
const ageLabel = (age: number) => age === 0 ? 'A' : ['?', 'I', 'II', 'III'][age] ?? '?'
function sourceLabel(origin: EventOriginCount): string {
  if (origin.source === 'opening') return '开局事件'
  if (origin.source === 'unknown' || origin.player_id === null) return '来源未记录'
  return props.playerNames?.[origin.player_id] || `玩家 ${origin.player_id + 1}`
}

function open(card: MilitaryHandCard | null = null) {
  featured.value = card
  if (!dialog.value?.open) dialog.value?.showModal()
}

function close() {
  if (dialog.value?.open) dialog.value.close()
}

function closeOnBackdrop(event: MouseEvent) {
  if (event.target === dialog.value) close()
}

function onClose() {
  featured.value = null
  emit('closed')
}

defineExpose({ open, close })
</script>

<template>
  <dialog ref="dialog" class="military-catalog-dialog current-events-dialog known-events-dialog"
    @click="closeOnBackdrop" @close="onClose">
    <div class="military-catalog-header">
      <div><span class="eyebrow">公开来源 · 私有已见牌</span><h2>未来事件牌堆</h2></div>
      <button type="button" class="catalog-close" aria-label="关闭未来事件窗口" @click="close">×</button>
    </div>
    <div class="current-events-content">
      <section>
        <h3>放置来源 <small>共 {{ futureEventCount }} 张</small></h3>
        <p>放置者和牌背时代是公开信息；这里不显示每张牌的身份或堆内顺序。</p>
        <div class="event-origin-summary">
          <span v-for="origin in futureEventOriginsByAge"
            :key="`${origin.source}-${origin.player_id}-${origin.age}`">
            {{ sourceLabel(origin) }} · {{ ageLabel(origin.age) }} 时代 {{ origin.count }} 张
          </span>
          <span v-if="!futureEventOriginsByAge.length" class="current-events-empty">未来事件堆为空</span>
        </div>
      </section>
      <section v-if="featured">
        <h3>刚刚看到对手放置的事件</h3>
        <div class="current-events-latest-body">
          <MilitaryCardFace :card="featured" />
          <div>
            <strong>{{ featured.name_zh || featured.name_en }}</strong>
            <p>{{ featured.effect_zh }}</p>
          </div>
        </div>
      </section>
      <section>
        <h3>未来堆中已见过的牌 <small>{{ knownFuture.length }}／{{ futureEventCount }} 张</small></h3>
        <p>只显示你见过的牌，不显示未见牌或堆内顺序。</p>
        <div v-if="knownFuture.length" class="known-event-cards">
          <div v-for="event in knownFuture" :key="event.card.instance_id" :title="event.card.effect_zh || ''">
            <MilitaryCardFace :card="event.card" />
            <small>{{ event.card.name_zh || event.card.name_en }}</small>
          </div>
        </div>
        <p v-else class="current-events-empty">当前没有留在未来堆的已见牌。</p>
      </section>
      <section v-if="knownCurrent.length">
        <h3>已洗入当前堆的牌 <small>{{ knownCurrent.length }} 张</small></h3>
        <p>仅保留牌的身份知识；下列顺序与牌堆顺序无关。</p>
        <div class="known-event-cards">
          <div v-for="event in knownCurrent" :key="event.card.instance_id" :title="event.card.effect_zh || ''">
            <MilitaryCardFace :card="event.card" />
            <small>{{ event.card.name_zh || event.card.name_en }}</small>
          </div>
        </div>
      </section>
    </div>
  </dialog>
</template>
