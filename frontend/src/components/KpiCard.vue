<script setup lang="ts">
import { computed } from 'vue'
import { RouterLink } from 'vue-router'

type KpiIcon = 'requests' | 'pending' | 'approved' | 'upcoming'
type KpiTone = 'teal' | 'amber' | 'green' | 'slate'

const props = withDefaults(
  defineProps<{
    label: string
    value: string | number
    hint?: string
    icon?: KpiIcon
    tone?: KpiTone
    /** When set, the whole card links to the matching filtered list. */
    to?: string
  }>(),
  { hint: '', icon: 'requests', tone: 'teal', to: '' },
)

const toneTile: Record<KpiTone, string> = {
  teal: 'bg-[#F2F2F2] text-[#262626]',
  amber: 'bg-[#FFF6DD] text-[#8D620C]',
  green: 'bg-[#E9F7EF] text-[#217344]',
  slate: 'bg-[#F0F2F5] text-[#596574]',
}

const tileClass = computed(() => toneTile[props.tone])
</script>

<template>
  <component
    :is="to ? RouterLink : 'div'"
    :to="to || undefined"
    class="group relative flex flex-col rounded-[14px] border border-[#E6E6E6] bg-white p-4 text-left shadow-[0_1px_2px_rgba(0,0,0,0.03)] transition sm:p-5"
    :class="
      to
        ? 'hover:border-[#D4D4D4] hover:shadow-[0_6px_18px_rgba(0,0,0,0.07)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#262626]'
        : ''
    "
  >
    <div class="flex items-start justify-between gap-3">
      <span
        class="flex h-9 w-9 items-center justify-center rounded-[10px]"
        :class="tileClass"
      >
        <!-- Requests / documents -->
        <svg
          v-if="icon === 'requests'"
          viewBox="0 0 20 20"
          class="h-[18px] w-[18px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.6"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M5 2.8h10a1 1 0 0 1 1 1v12.4a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V3.8a1 1 0 0 1 1-1Z" />
          <path d="M7.2 7h5.6M7.2 10h5.6M7.2 13h3.4" />
        </svg>

        <!-- Pending / clock -->
        <svg
          v-else-if="icon === 'pending'"
          viewBox="0 0 20 20"
          class="h-[18px] w-[18px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.6"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <circle cx="10" cy="10" r="7.2" />
          <path d="M10 6v4l2.6 1.6" />
        </svg>

        <!-- Approved / check circle -->
        <svg
          v-else-if="icon === 'approved'"
          viewBox="0 0 20 20"
          class="h-[18px] w-[18px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.6"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <circle cx="10" cy="10" r="7.2" />
          <path d="m6.8 10.2 2.2 2.2 4.4-4.6" />
        </svg>

        <!-- Upcoming / plane -->
        <svg
          v-else
          viewBox="0 0 20 20"
          class="h-[18px] w-[18px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.6"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M17.2 2.8 9.6 10.4" />
          <path d="m17.2 2.8-4.8 14.4-2.8-6.4-6.4-2.8 14-5.2Z" />
        </svg>
      </span>

      <svg
        v-if="to"
        viewBox="0 0 20 20"
        class="mt-0.5 h-4 w-4 shrink-0 text-[#8FA0A0] opacity-0 transition group-hover:translate-x-0.5 group-hover:opacity-100"
        fill="none"
        stroke="currentColor"
        stroke-width="1.7"
        stroke-linecap="round"
        stroke-linejoin="round"
        aria-hidden="true"
      >
        <path d="M4.5 10h11M11 5.5l4.5 4.5-4.5 4.5" />
      </svg>
    </div>

    <p
      class="mt-4 text-[28px] font-semibold leading-8 tracking-[-0.02em] text-[#171717]"
    >
      {{ value }}
    </p>
    <p class="mt-1 text-[12px] font-semibold leading-[15px] text-[#171717]">
      {{ label }}
    </p>
    <p v-if="hint" class="mt-1 text-[11px] leading-[15px] text-[#737373]">
      {{ hint }}
    </p>
  </component>
</template>
