<script setup lang="ts">
import symbols from '../symbols'
import { computed } from 'vue'

const props = defineProps<{
  blueBank: number
  yellowBank: number
  requiredHappiness: number
  happiness: number
  workerPool: number
  discontentWorkers: number
  ignoredDiscontentWorkers: number
  populationCost: number | null
  corruption: number
  foodConsumption: number
}>()

const blueSections = [5, 5, 6]
const corruptionLabels = [6, 4, 2]
const yellowSections = [4, 4, 4, 4, 2]
const printedBlueBankSize = blueSections.reduce((sum, size) => sum + size, 0)
const printedYellowBankSize = yellowSections.reduce((sum, size) => sum + size, 0)
const populationCosts = [7, 5, 4, 3, 2]
const consumptionLabels = [6, 4, 3, 2, 1]
const happinessScale = [8, 7, 6, 5, 4, 3, 2, 1, 0]
const unhappyAvailableWorkers = computed(() => Math.min(props.workerPool, props.discontentWorkers))
const workerGroups = computed(() => [
  { key: 'ordinary', count: props.workerPool - unhappyAvailableWorkers.value,
    label: '满意工人', unhappy: false },
  { key: 'unhappy', count: unhappyAvailableWorkers.value,
    label: '不满工人', unhappy: true },
].filter(group => group.count > 0))

function blueFilled(section: number, slot: number): boolean {
  const before = blueSections.slice(0, section).reduce((sum, size) => sum + size, 0)
  return before + slot < props.blueBank
}

function yellowFilled(section: number, slot: number): boolean {
  const before = yellowSections.slice(0, section).reduce((sum, size) => sum + size, 0)
  return before + slot < props.yellowBank
}

function yellowSlotGroups(section: number, size: number): number[][] {
  const slots = Array.from({ length: size }, (_, index) => index + 1)
  return section < 3 ? [slots.slice(0, 2), slots.slice(2)] : [slots]
}

function isIgnoredSlot(value: number): boolean {
  return value > props.happiness
    && value <= props.happiness + props.ignoredDiscontentWorkers
    && value <= props.requiredHappiness
}

function isDiscontentSlot(value: number): boolean {
  return value > props.happiness && value <= props.requiredHappiness && !isIgnoredSlot(value)
}

function hasWorkerMarker(value: number): boolean {
  if (!isDiscontentSlot(value)) return false
  // The scale runs from 8 to 0, so increasing values moves leftward.
  // Available workers cover the happiness gap from right to left.
  return value - props.happiness - props.ignoredDiscontentWorkers - 1
    < Math.min(props.workerPool, props.discontentWorkers)
}

function happinessTitle(value: number): string {
  if (isIgnoredSlot(value)) return '紫禁城忽略的不满工人，不增加幸福度'
  if (hasWorkerMarker(value)) return '缺少 1 点幸福，由一名可用工人补足'
  if (isDiscontentSlot(value)) return '缺少 1 点幸福，且没有可用工人补足'
  if (value === props.happiness) return `当前有 ${value} 点幸福`
  if (value === props.requiredHappiness) return `当前人口需要 ${value} 点幸福`
  return `${value} 点幸福`
}
</script>

<template>
  <div class="token-banks">
    <section class="physical-bank blue-supply">
      <header>
        <div><span class="eyebrow">资源标记</span><b>蓝色银行</b></div>
        <strong>{{ blueBank }} 个</strong>
      </header>
      <div class="bank-supply-layout">
        <div class="blue-sections bank-supply-board">
          <div v-for="(size, section) in blueSections" :key="section" class="blue-section">
            <span
              v-for="slot in 2"
              :key="`top-${slot}`"
              class="blue-slot top-slot"
              :style="{ gridColumn: slot + 1 }"
              :class="{ filled: blueFilled(section, slot) }"
            />
            <span
              class="blue-slot penalty-slot"
              :class="{ filled: blueFilled(section, 0), active: corruption === corruptionLabels[section] }"
            >−{{ corruptionLabels[section] }}</span>
            <span
              v-for="slot in size - 3"
              :key="`bottom-${slot}`"
              class="blue-slot bottom-slot"
              :style="{ gridColumn: slot + 1 }"
              :class="{ filled: blueFilled(section, slot + 2) }"
            />
            <span
              v-if="section === blueSections.length - 1 && blueBank > printedBlueBankSize"
              class="blue-section-extra-slots"
              title="特殊科技增加的蓝色标记"
            >
              <i
                v-for="extra in blueBank - printedBlueBankSize"
                :key="extra"
                class="blue-slot filled"
              />
            </span>
          </div>
        </div>
      </div>
    </section>

    <section class="physical-bank worker-supply">
      <header>
        <div><span class="eyebrow">待分配人口</span><b>可用工人区</b></div>
        <strong>{{ workerPool }} 人</strong>
      </header>
      <div class="worker-pool-tokens" :aria-label="`${workerPool} 名可用工人，其中 ${unhappyAvailableWorkers} 名不满工人`">
        <div
          v-for="group in workerGroups"
          :key="group.key"
          class="worker-pool-group"
          :title="`${group.label}：${group.count}人`"
        >
          <span
            v-for="worker in workerPool <= 10 ? group.count : 1"
            :key="worker"
            class="yellow-slot filled"
            :class="{ 'unhappy-worker': group.unhappy }"
            aria-hidden="true"
          />
          <b v-if="workerPool > 10">× {{ group.count }}</b>
        </div>
        <span v-if="workerPool === 0" class="worker-pool-empty">暂无可用工人</span>
      </div>
    </section>

    <div v-if="$slots.government" class="bank-government"><slot name="government" /></div>

    <section class="physical-bank yellow-supply">
      <header>
        <div><span class="eyebrow">人口标记</span><b>人口储备</b></div>
        <strong>{{ yellowBank }} / {{ printedYellowBankSize }}</strong>
      </header>
      <div class="yellow-bank-board">
        <div class="happiness-track">
          <span
            v-for="value in happinessScale"
            :key="value"
            :class="{
              required: value === requiredHappiness,
              satisfied: value < happiness,
              discontent: isDiscontentSlot(value),
              uncovered: isDiscontentSlot(value) && !hasWorkerMarker(value),
            }"
            :title="happinessTitle(value)"
          >
            <i :class="{ current: value === happiness }">{{ value === happiness ? symbols.happiness : symbols.happiness_track }}</i>
            <b v-if="isIgnoredSlot(value)" class="happiness-worker ignored-worker" aria-label="紫禁城忽略的不满工人" />
            <b v-else-if="hasWorkerMarker(value)" class="happiness-worker" aria-label="可用工人" />
            {{ value }}
          </span>
        </div>
        <div class="yellow-bank-row">
          <div v-for="(size, section) in yellowSections" :key="section" class="yellow-section">
            <div class="yellow-slots">
              <div
                v-for="(slots, group) in yellowSlotGroups(section, size)"
                :key="group"
                class="yellow-slot-group"
              >
                <span
                  v-for="slot in slots"
                  :key="slot"
                  class="yellow-slot"
                  :class="{
                    filled: yellowFilled(section, slot - 1),
                    'consumption-slot': slot === 1,
                    active: slot === 1 && foodConsumption === consumptionLabels[section],
                  }"
                  :title="slot === 1 ? `粮食消耗 −${consumptionLabels[section]}` : undefined"
                >{{ slot === 1 ? `−${consumptionLabels[section]}` : '' }}</span>
              </div>
            </div>
          </div>
          <div class="yellow-bank-reserve" title="额外黄色标记放在这里">
            <div v-if="yellowBank > printedYellowBankSize" class="bank-overflow yellow-overflow">
              <span class="yellow-slot filled" />
              <b>× {{ yellowBank - printedYellowBankSize }}</b>
            </div>
          </div>
          <div
            v-for="(cost, section) in populationCosts"
            :key="cost"
            class="population-label"
            :class="{ active: populationCost === cost }"
            :style="{
              gridColumn: section === populationCosts.length - 1 ? '5 / span 2' : `${section + 1}`,
              gridRow: '2',
            }"
          >
            {{ symbols.food }} {{ cost }}
          </div>
        </div>
      </div>
    </section>
  </div>
</template>
