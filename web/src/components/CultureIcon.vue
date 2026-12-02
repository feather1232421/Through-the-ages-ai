<script setup lang="ts">
import { useId } from 'vue'

const gradientId = useId()
</script>

<template>
  <svg class="culture-icon" viewBox="0 0 32 32" role="img" aria-label="文化">
    <defs>
      <linearGradient :id="gradientId" x1="0" y1="0" x2="1" y2="1">
        <stop stop-color="#ffe29a" />
        <stop offset=".48" stop-color="#d99538" />
        <stop offset="1" stop-color="#a95b25" />
      </linearGradient>
    </defs>
    <path d="M8.5 8.5C11 4.3 18 2.7 25.4 4.3l1.2 3.1C19.2 5.5 13.4 7.1 10.7 11Z"
      :fill="`url(#${gradientId})`" stroke="#75401f" stroke-width="1.3" />
    <path d="M9 8.5 4.7 25.8 9.6 27.2 12.1 9.5Z" :fill="`url(#${gradientId})`"
      stroke="#75401f" stroke-width="1.3" />
    <path d="M24.1 5.8h3.5v20.5h-3.5Z" :fill="`url(#${gradientId})`"
      stroke="#75401f" stroke-width="1.3" />
    <path d="M4 25.2c7.2-1.5 16.7-1.5 24 0v3H4Z" fill="#be722b"
      stroke="#75401f" stroke-width="1.3" />
    <path d="M12.7 8.4v15.1m2.5-16.2v16.1m2.5-16.6v16.5m2.5-16.6v16.6m2.5-16.4v16.6"
      fill="none" stroke="#bde9f3" stroke-width="1.1" stroke-linecap="round" />
    <path d="M12.6 7.7v15.6m5.1-16.6v16.5m5-16.4v16.5" fill="none"
      stroke="#fff9e9" stroke-width=".45" stroke-linecap="round" />
    <path d="M13 6.7v2m4.5-3v2m4.5-2v2" stroke="#75401f" stroke-width="1.8"
      stroke-linecap="round" />
    <path d="M6.7 24.9 10.4 10" stroke="#ffe2a0" stroke-width=".8" stroke-linecap="round" />
  </svg>
</template>
