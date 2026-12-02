<script setup lang="ts">
import { ref } from 'vue'
import type { LegalAction, PlayerView, TacticView } from '../types'
import MilitaryCardFace from './MilitaryCardFace.vue'

const props = defineProps<{
  commonTactics: TacticView[]
  players: PlayerView[]
  playerNames?: string[]
  copyTacticActions: Extract<LegalAction, { type: 'copy_tactic' }>[]
  busy: boolean
  canAct: boolean
}>()
const emit = defineEmits<{ copyTactic: [action: Extract<LegalAction, { type: 'copy_tactic' }>] }>()
const dialog = ref<HTMLDialogElement | null>(null)
const playerLabel = (id: number) => props.playerNames?.[id] || `玩家 ${id + 1}`

function open() {
  if (!dialog.value?.open) dialog.value?.showModal()
}

function closeOnBackdrop(event: MouseEvent) {
  if (event.target === dialog.value) dialog.value?.close()
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="military-catalog-dialog tactics-dialog" @click="closeOnBackdrop">
    <div class="military-catalog-header">
      <div><span class="eyebrow">公开信息</span><h2>阵型</h2></div>
      <button type="button" class="catalog-close" aria-label="关闭阵型" @click="dialog?.close()">×</button>
    </div>
    <div class="catalog-tactics">
      <section class="military-catalog-age">
        <h3>公共阵型</h3>
        <div class="tactic-cards">
          <div v-for="tactic in commonTactics" :key="tactic.card.instance_id" class="catalog-tactic-entry">
            <MilitaryCardFace :card="tactic.card" />
            <span v-if="tactic.sun_tzu_legacy" class="sun-tzu-legacy">孙子兵法 · 军力 +1</span>
            <span>使用者：{{ players.filter(player => player.current_tactic_instance_id === tactic.card.instance_id).map(player => playerLabel(player.player_id)).join('、') || '无' }}</span>
            <button v-for="action in copyTacticActions.filter(item => item.instance_id === tactic.card.instance_id)"
              :key="action.instance_id" type="button" :disabled="busy || !canAct"
              @click="emit('copyTactic', action)">学习阵型 · 2 红</button>
          </div>
          <span v-if="!commonTactics.length">暂无公共阵型</span>
        </div>
      </section>
      <section v-for="player in players.filter(item => item.private_tactics.length)" :key="player.player_id" class="military-catalog-age">
        <h3>{{ playerLabel(player.player_id) }} 的专有阵型 <small>暂不可学习</small></h3>
        <div class="tactic-cards">
          <div v-for="tactic in player.private_tactics" :key="tactic.card.instance_id" class="catalog-tactic-entry">
            <MilitaryCardFace :card="tactic.card" />
            <span>{{ player.current_tactic_instance_id === tactic.card.instance_id ? '当前使用' : '已替换' }}</span>
            <span v-if="tactic.sun_tzu_legacy" class="sun-tzu-legacy">孙子兵法 · 军力 +1</span>
          </div>
        </div>
      </section>
    </div>
  </dialog>
</template>
