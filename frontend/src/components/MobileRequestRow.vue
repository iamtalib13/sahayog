<script setup lang="ts">
import { computed } from 'vue'
import { formatDate, formatRange, toTitleCase, tripDays } from '../lib/format'
import type { TravelRequestRow } from '../lib/travel'
import StatusBadge from './StatusBadge.vue'

const props = withDefaults(
  defineProps<{
    row: TravelRequestRow
    showEmployee?: boolean
  }>(),
  { showEmployee: false },
)

defineEmits<{ select: [row: TravelRequestRow] }>()

const initials = computed(() => {
  const name = toTitleCase(props.row.employee_name || '')
  if (!name) return 'E'
  const parts = name.split(/\s+/).filter(Boolean)
  return parts
    .slice(0, 2)
    .map((part) => part[0]?.toUpperCase() || '')
    .join('')
})
</script>

<template>
  <button
    type="button"
    class="flex w-full flex-col justify-center gap-2 p-4 text-left transition active:bg-gray-50"
    @click="$emit('select', row)"
  >
    <div class="flex w-full items-center justify-between gap-3">
      <div class="flex min-w-0 flex-1 items-start gap-3">
        <svg
          viewBox="0 0 20 20"
          class="mt-0.5 h-5 w-5 shrink-0 text-gray-500"
          fill="none"
          stroke="currentColor"
          stroke-width="1.6"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M10 17.2s5.2-4.6 5.2-8.7a5.2 5.2 0 1 0-10.4 0c0 4.1 5.2 8.7 5.2 8.7Z" />
          <circle cx="10" cy="8.5" r="1.8" />
        </svg>

        <div class="min-w-0 flex-1">
          <p class="truncate text-[15px] font-normal leading-snug text-gray-900">
            {{ row.from_city || '—' }} → {{ row.to_city || '—' }}
          </p>
          <p class="mt-1 truncate text-xs font-normal text-gray-500">
            <span>{{ formatRange(row.departure_date, row.return_date) }}</span>
            <span class="whitespace-pre"> &middot; </span>
            <span class="whitespace-nowrap">
              {{ tripDays(row.departure_date, row.return_date) }}d
            </span>
            <template v-if="row.purpose_of_travel">
              <span class="whitespace-pre"> &middot; </span>
              <span>{{ row.purpose_of_travel }}</span>
            </template>
            <template v-else-if="row.creation">
              <span class="whitespace-pre"> &middot; </span>
              <span>{{ formatDate(row.creation) }}</span>
            </template>
          </p>
        </div>
      </div>

      <div class="flex shrink-0 items-center gap-1.5">
        <StatusBadge :state="row.workflow_state" />
        <svg
          viewBox="0 0 20 20"
          class="h-4 w-4 text-gray-400"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="m7.5 5 5 5-5 5" />
        </svg>
      </div>
    </div>

    <div v-if="showEmployee" class="flex items-center gap-2 pl-8">
      <span
        class="inline-flex h-5 w-5 shrink-0 items-center justify-center rounded-full bg-gray-200 text-[10px] font-semibold text-gray-700"
      >
        {{ initials }}
      </span>
      <span class="truncate text-xs text-gray-600">
        {{ toTitleCase(row.employee_name) || row.employee || '—' }}
      </span>
    </div>
  </button>
</template>
