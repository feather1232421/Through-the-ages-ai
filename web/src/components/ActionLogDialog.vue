<script setup lang="ts">
import { ref } from 'vue'
import type { Observation } from '../types'

const props = defineProps<{ entries: Observation['action_log']; playerNames?: string[] }>()
const dialog = ref<HTMLDialogElement | null>(null)

function open() {
  dialog.value?.showModal()
}

defineExpose({ open })
</script>

<template>
  <dialog ref="dialog" class="action-log-dialog" @click.self="dialog?.close()">
    <div class="dialog-heading">
      <h2>行动日志</h2>
      <button type="button" @click="dialog?.close()">关闭</button>
    </div>
    <p v-if="!props.entries.length" class="empty-log">暂时还没有行动记录。</p>
    <ol v-else class="action-log-list">
      <li v-for="entry in [...props.entries].reverse()" :key="entry.sequence">
        <span class="action-log-sequence">#{{ entry.sequence }}</span>
        <strong>{{ playerNames?.[entry.player_id] || `玩家 ${entry.player_id + 1}` }}</strong>
        <span>{{ entry.label }}</span>
      </li>
    </ol>
  </dialog>
</template>
