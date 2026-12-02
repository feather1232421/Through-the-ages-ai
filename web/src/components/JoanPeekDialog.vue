<script setup lang="ts">
import { ref, watch } from 'vue'
import type { MilitaryHandCard } from '../types'
import MilitaryCardFace from './MilitaryCardFace.vue'

const props = defineProps<{ card: MilitaryHandCard | null }>()
const dialog = ref<HTMLDialogElement | null>(null)

function open() {
  if (props.card && !dialog.value?.open) dialog.value?.showModal()
}

function close() {
  if (dialog.value?.open) dialog.value.close()
}

function closeOnBackdrop(event: MouseEvent) {
  if (event.target === dialog.value) close()
}

watch(() => props.card, card => {
  if (!card) close()
})

defineExpose({ open, close })
</script>

<template>
  <dialog ref="dialog" class="military-catalog-dialog current-events-dialog joan-peek-dialog"
    @click="closeOnBackdrop">
    <div class="military-catalog-header">
      <div><span class="eyebrow">圣女贞德 · 私下查看</span><h2>当前事件堆顶</h2></div>
      <button type="button" class="catalog-close" aria-label="关闭贞德查看窗口" @click="close">×</button>
    </div>
    <div v-if="card" class="current-events-content">
      <section class="current-events-latest-body">
        <MilitaryCardFace :card="card" />
        <div>
          <strong>{{ card.name_zh || card.name_en }}</strong>
          <p>{{ card.effect_zh }}</p>
          <p>只有你可以看到这张尚未翻出的牌。</p>
        </div>
      </section>
    </div>
  </dialog>
</template>
