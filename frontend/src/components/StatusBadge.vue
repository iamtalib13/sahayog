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
    /** Desktop redesign pill with status dot. Default preserves mobile look. */
    pill?: boolean
  }>(),
  { state: '', full: false, pill: false },
)

const legacyToneClasses: Record<StatusTone, string> = {
  green: 'bg-[#E9F7EF] text-[#217344]',
  amber: 'bg-[#FFF6DD] text-[#8D620C]',
  gray: 'bg-[#F0F2F5] text-[#596574]',
  blue: 'bg-surface-gray-2 text-ink-gray-7',
  red: 'bg-[#FDECEC] text-[#B43930]',
}

const pillToneClasses: Record<StatusTone, string> = {
  green: 'bg-[#E9F7EF] text-[#1B7A4B] ring-[#C4E6D2]',
  amber: 'bg-[#FEF4E2] text-[#9A6700] ring-[#F1DBAF]',
  gray: 'bg-[#F3F3F3] text-[#666666] ring-[#E5E5E5]',
  blue: 'bg-[#F2F2F2] text-[#262626] ring-[#DCDCDC]',
  red: 'bg-[#FDECEA] text-[#B42318] ring-[#F3C7C3]',
}

const dotClasses: Record<StatusTone, string> = {
  green: 'bg-[#1B7A4B]',
  amber: 'bg-[#9A6700]',
  gray: 'bg-[#737373]',
  blue: 'bg-[#262626]',
  red: 'bg-[#B42318]',
}

const label = computed(() =>
  props.full ? props.state || 'Draft' : stateLabel(props.state),
)
const tone = computed(() => stateTone(props.state))
const legacyClasses = computed(() => legacyToneClasses[tone.value])
const pillClasses = computed(() => pillToneClasses[tone.value])
const dot = computed(() => dotClasses[tone.value])
</script>

<template>
  <span
    v-if="pill"
    :title="state || 'Draft'"
    class="inline-flex items-center gap-1.5 whitespace-nowrap rounded-full px-2.5 py-[5px] text-[11px] font-semibold leading-[13px] ring-1 ring-inset"
    :class="pillClasses"
  >
    <span class="h-1.5 w-1.5 rounded-full" :class="dot" aria-hidden="true" />
    {{ label }}
  </span>
  <span
    v-else
    :title="state || 'Draft'"
    class="inline-flex items-center whitespace-nowrap rounded-[5px] px-[10px] py-[6px] text-[11px] font-medium leading-[13px]"
    :class="legacyClasses"
  >
    {{ label }}
  </span>
</template>
