<script setup lang="ts">
import { computed, ref } from 'vue'
import { getCivilCardCatalog, getReplayCivilCardCatalog } from '../api'
import type { CivilCardCatalog } from '../types'
import CivilCard from './CivilCard.vue'

const dialog = ref<HTMLDialogElement | null>(null)
const catalog = ref<CivilCardCatalog | null>(null)
const loading = ref(false)
const error = ref('')
const ageLabel = (age: number) => age === 0 ? 'A' : ['?', 'I', 'II', 'III'][age] ?? '?'
const cardGroups = [
  'action', 'brown', 'gray', 'red', 'blue', 'orange',
] as const
const ages = computed(() => [0, 1, 2, 3].map(age => ({
  age,
  groups: cardGroups.map(group => ({
    key: group,
    cards: catalog.value?.cards.filter(entry => entry.card.age === age && (
      group === 'action' ? entry.card.kind === 'action' : entry.card.color === group
    )) ?? [],
  })).filter(group => group.cards.length),
})))

async function open(matchId: string, replay?: { step: number; viewerId: number }) {
  if (!dialog.value?.open) dialog.value?.showModal()
  loading.value = true
  error.value = ''
  try {
    catalog.value = replay
      ? await getReplayCivilCardCatalog(matchId, replay.step, replay.viewerId)
      : await getCivilCardCatalog(matchId)
  } catch (caught) {
    error.value = caught instanceof Error ? caught.message : String(caught)
  } finally {
    loading.value = false
  }
}

function openCatalog(value: CivilCardCatalog) {
  catalog.value = value
  loading.value = false
  error.value = ''
  if (!dialog.value?.open) dialog.value?.showModal()
}

function closeOnBackdrop(event: MouseEvent) {
  if (event.target === dialog.value) dialog.value?.close()
}

defineExpose({ open, openCatalog })
</script>

<template>
  <dialog ref="dialog" class="military-catalog-dialog civil-catalog-dialog" @click="closeOnBackdrop">
    <div class="military-catalog-header">
      <div><span class="eyebrow">本局入选 · 固定顺序 · 只读</span><h2>内政牌目录</h2></div>
      <button type="button" class="catalog-close" aria-label="关闭内政牌目录" @click="dialog?.close()">×</button>
    </div>
    <p class="military-catalog-note">展示本局入选的牌面与原始张数，不标记当前所在位置，也不显示牌库顺序。</p>
    <p v-if="loading">加载中…</p>
    <p v-else-if="error" role="alert">{{ error }}</p>
    <div v-else-if="catalog" class="military-catalog-ages">
      <section class="military-catalog-age">
        <h3>本局领袖与奇观</h3>
        <div v-for="group in catalog.selection" :key="group.age" class="civil-catalog-selection-age">
          <h4>{{ ageLabel(group.age) }} 时代</h4>
          <div class="civil-catalog-selection-cards">
            <div v-for="card in [...group.leaders, ...group.wonders]" :key="`${group.age}-${card.card_id}`" class="military-catalog-entry">
              <CivilCard :card="card" compact />
            </div>
          </div>
        </div>
      </section>
      <section v-for="group in ages" :key="group.age" class="military-catalog-age">
        <h3>{{ ageLabel(group.age) }} 时代 <small>{{ group.groups.reduce((sum, category) => sum + category.cards.reduce((count, entry) => count + entry.count, 0), 0) }} 张</small></h3>
        <div v-for="category in group.groups" :key="category.key" class="civil-catalog-category">
          <div class="military-catalog-list">
            <template v-for="entry in category.cards" :key="`${group.age}-${entry.card.card_id}`">
              <div v-for="copyIndex in entry.count" :key="copyIndex" class="military-catalog-entry">
                <CivilCard :card="entry.card" />
              </div>
            </template>
          </div>
        </div>
      </section>
    </div>
  </dialog>
</template>
