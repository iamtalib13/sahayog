<script setup lang="ts">
import { computed } from 'vue'
import {
  stateLabel,
  stateTone,
  type StatusTone,
} from '../lib/travel'

const props = withDefaults(
  defineProps<{
    state?: string | null
    /** Show the full workflow state instead of the short badge label. */
    full?: boolean
  }>(),
  { state: '', full: false },
)

const toneClasses: Record<StatusTone, string> = {
  green: 'bg-[#E9F7EF] text-[#217344]',
  amber: 'bg-[#FFF6DD] text-[#8D620C]',
  gray: 'bg-[#F0F2F5] text-[#596574]',
  blue: 'bg-surface-gray-2 text-ink-gray-7',
  red: 'bg-[#FDECEC] text-[#B43930]',
}

const label = computed(() =>
  props.full ? props.state || 'Draft' : stateLabel(props.state),
)
const classes = computed(() => toneClasses[stateTone(props.state)])
</script>

<template>
  <span
    :title="state || 'Draft'"
    class="inline-flex items-center whitespace-nowrap rounded-[5px] px-[10px] py-[6px] text-[11px] font-medium leading-[13px]"
    :class="classes"
  >
    {{ label }}
  </span>
</template>
