<script setup lang="ts">
import { RouterLink } from 'vue-router'

withDefaults(
  defineProps<{
    label: string
    value: string | number
    hint?: string
    /** Optional status dot colour, e.g. amber for pending. */
    dot?: string
    /** When set, the whole card links to the matching filtered list. */
    to?: string
  }>(),
  { hint: '', dot: '', to: '' },
)
</script>

<template>
  <component
    :is="to ? RouterLink : 'div'"
    :to="to || undefined"
    class="relative block rounded-[9px] border border-[#E5ECEA] bg-white px-4 py-3 shadow-[0_2px_5px_rgba(29,44,44,0.025)] sm:px-5 sm:py-[17px]"
    :class="
      to
        ? 'transition hover:border-[#C9DCDA] hover:shadow-[0_4px_12px_rgba(29,44,44,0.08)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#3B7374]'
        : ''
    "
  >
    <span
      v-if="dot"
      class="absolute right-5 top-[21px] h-[6px] w-[6px] rounded-full"
      :style="{ backgroundColor: dot }"
    />
    <p class="text-[12px] font-medium leading-[15px] text-[#6C7B7B]">
      {{ label }}
    </p>
    <p class="mt-[7px] text-[30px] font-semibold leading-[36px] text-[#1D2C2C]">
      {{ value }}
    </p>
    <p class="mt-[13px] text-[11px] leading-[13px] text-[#6C7B7B]">
      {{ hint }}
    </p>
  </component>
</template>
