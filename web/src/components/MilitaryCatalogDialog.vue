<script setup lang="ts">
import { computed, ref } from 'vue'
import { getMilitaryCatalog } from '../api'
import type { MilitaryCatalog } from '../types'
import MilitaryCardFace from './MilitaryCardFace.vue'

const dialog = ref<HTMLDialogElement | null>(null)
const catalog = ref<MilitaryCatalog | null>(null)
const discardedCounts = ref<Record<string, number>>({})
const loading = ref(false)
const error = ref('')
const ageLabel = (age: number) => age === 0 ? 'A' : ['?', 'I', 'II', 'III'][age] ?? '?'
const ages = computed(() => [0, 1, 2, 3].map(age => ({
  age,
  cards: catalog.value?.cards.filter(card => card.age === age) ?? [],
})))

async function open(playerCount: number, discarded: Record<string, number>) {
  if (!dialog.value?.open) dialog.value?.showModal()
  discardedCounts.value = discarded
  loading.value = true
  error.value = ''
  try {
    catalog.value = await getMilitaryCatalog(playerCount)
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : String(caught)
  } finally {
    loading.value = false
  }
}

function closeOnBackdrop(event: MouseEvent) {
  if (event.target === dialog.value) dialog.value?.close()
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="military-catalog-dialog" @click="closeOnBackdrop">
    <div class="military-catalog-header">
      <div><span class="eyebrow">固定顺序 · 只读</span><h2>军事牌目录</h2></div>
      <button type="button" class="catalog-close" aria-label="关闭军事牌目录" @click="dialog?.close()">×</button>
    </div>
    <p class="military-catalog-note">显示 {{ catalog?.player_count ?? '—' }} 人局可用的实体牌；灰色表示公开弃置或移出场上的牌；盖面弃置的军事牌不会暴露身份。这是固定目录，不显示洗牌顺序。A 时代仅列候选事件。悬浮卡牌可查看已录入的牌面说明。</p>
    <p v-if="loading">加载中…</p>
    <p v-else-if="error" role="alert">{{ error }}</p>
    <div v-else class="military-catalog-ages">
      <section v-for="group in ages" :key="group.age" class="military-catalog-age">
        <h3>{{ ageLabel(group.age) }} 时代 <small>{{ group.cards.reduce((sum, card) => sum + card.count, 0) }} 张</small></h3>
        <div class="military-catalog-list">
          <template v-for="card in group.cards" :key="`${card.age}-${card.id}`">
            <div v-for="copy in card.count" :key="copy" class="military-catalog-entry"
              :class="{ 'military-aggression-entry': card.kind === 'aggression',
                'discarded-military-entry': copy <= (discardedCounts[`${card.age}:${card.id}`] ?? 0) }">
              <MilitaryCardFace :card="card" />
            </div>
          </template>
        </div>
      </section>
    </div>
  </dialog>
</template>
