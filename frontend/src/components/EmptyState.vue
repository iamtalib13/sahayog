<script setup lang="ts">
withDefaults(
  defineProps<{
    title: string
    description?: string
    /** Desktop redesign treatment. Default preserves the mobile look. */
    redesigned?: boolean
  }>(),
  { description: '', redesigned: false },
)
</script>

<template>
  <div
    v-if="redesigned"
    class="flex flex-col items-center justify-center px-6 py-10 text-center"
  >
    <div
      class="mb-3 flex h-12 w-12 items-center justify-center rounded-full bg-[#F2F2F2] text-[#262626] ring-8 ring-[#F7F7F7]"
    >
      <svg
        viewBox="0 0 24 24"
        class="h-5 w-5"
        fill="none"
        stroke="currentColor"
        stroke-width="1.7"
        stroke-linecap="round"
        stroke-linejoin="round"
      >
        <rect x="3" y="4" width="18" height="17" rx="2.5" />
        <path d="M8 2v4M16 2v4M3 10h18" />
      </svg>
    </div>
    <p class="text-[14px] font-semibold text-[#171717]">{{ title }}</p>
    <p
      v-if="description"
      class="mt-1 max-w-sm text-[12px] leading-[18px] text-[#737373]"
    >
      {{ description }}
    </p>
    <slot />
  </div>

  <div v-else class="flex flex-col items-center justify-center px-6 py-8 text-center">
    <div
      class="mb-3 flex h-11 w-11 items-center justify-center rounded-full bg-[#EAF2F1] text-[#3B7374]"
    >
      <svg
        viewBox="0 0 24 24"
        class="h-5 w-5"
        fill="none"
        stroke="currentColor"
        stroke-width="1.7"
        stroke-linecap="round"
        stroke-linejoin="round"
      >
        <rect x="3" y="4" width="18" height="17" rx="2" />
        <path d="M8 2v4M16 2v4M3 10h18" />
      </svg>
    </div>
    <p class="text-[13px] font-semibold text-[#1D2C2C]">{{ title }}</p>
    <p v-if="description" class="mt-1 max-w-sm text-[11px] leading-[16px] text-[#6C7B7B]">
      {{ description }}
    </p>
    <slot />
  </div>
</template>
