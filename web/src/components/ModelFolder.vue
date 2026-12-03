<script setup lang="ts">
import { ref } from 'vue'
import { openModelsFolder, type ModelCatalog } from '../api'
defineProps<{ catalog: ModelCatalog | null; error: string }>()
defineEmits<{ refresh: [] }>()
const folderError = ref('')
async function openFolder() {
  folderError.value = ''
  try { await openModelsFolder() }
  catch (err) { folderError.value = err instanceof Error ? err.message : '无法打开模型目录' }
}
</script>

<template>
  <div class="model-tools">
    <button v-if="catalog?.can_open_folder && catalog.supports_models" type="button" @click="openFolder">打开模型目录 ↗</button>
    <button v-if="catalog?.supports_models || error" type="button" @click="$emit('refresh')">刷新模型</button>
    <small v-if="catalog?.supports_models">双人局可选训练模型。将 .pt 文件放入开服电脑的 models 文件夹即可。</small>
    <small v-else-if="catalog">当前环境提供随机和规则 AI。Windows 开服包支持加载 .pt 权重。</small>
    <small v-if="error || folderError" role="alert">{{ error || folderError }}</small>
  </div>
</template>
