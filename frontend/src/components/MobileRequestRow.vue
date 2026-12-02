<script setup lang="ts">
import { computed } from 'vue'
import { formatRange, toTitleCase } from '../lib/format'
import { formatRouteChain, type TravelRequestRow } from '../lib/travel'
import StatusBadge from './StatusBadge.vue'

const props = withDefaults(
  defineProps<{
    row: TravelRequestRow
    showEmployee?: boolean
    canApprove?: boolean
    canReject?: boolean
    acting?: boolean
  }>(),
  {
    showEmployee: false,
    canApprove: false,
    canReject: false,
    acting: false,
  },
)

defineEmits<{
  select: [row: TravelRequestRow]
  approve: [row: TravelRequestRow]
  reject: [row: TravelRequestRow]
}>()

const legCount = computed(() => Math.max(1, props.row.itinerary?.length || 0))
</script>

<template>
  <div class="w-full rounded-[16px] bg-[#F5F8F7] p-4">
    <!-- Top row: Request ID + Status Pill -->
    <div class="flex items-center justify-between gap-2">
      <span class="text-[11px] font-medium leading-[13px] text-[#6C7B7B]">
        {{ row.name }}
      </span>
      <StatusBadge :state="row.workflow_state" />
    </div>

    <!-- Team Request Layout (Screen 2) vs My Request Layout (Screen 1) -->
    <button
      type="button"
      class="mt-2.5 block w-full text-left"
      @click="$emit('select', row)"
    >
      <template v-if="showEmployee">
        <div class="flex items-baseline justify-between gap-2">
          <p class="truncate text-[15px] font-semibold leading-[18px] text-[#1D2C2C]">
            {{ toTitleCase(row.employee_name) || '—' }}
          </p>
          <span v-if="row.employee" class="shrink-0 text-[11px] text-[#6C7B7B]">
            {{ row.employee }}
          </span>
        </div>
        <p class="mt-1 truncate text-[13px] font-medium leading-[16px] text-[#1D2C2C]">
          {{ row.purpose_of_travel || 'Business travel' }}
        </p>
      </template>

      <template v-else>
        <p class="truncate text-[16px] font-semibold leading-[19px] text-[#1D2C2C]">
          {{ row.purpose_of_travel || 'Business travel' }}
        </p>
        <p class="mt-1 truncate text-[13px] leading-[16px] text-[#6C7B7B]">
          {{ toTitleCase(row.employee_name) || row.employee || '—' }}
        </p>
      </template>

      <!-- Route Row -->
      <p class="mt-2 truncate text-[14px] font-medium leading-[17px] text-[#1D2C2C]">
        {{ formatRouteChain(row) }}
      </p>

      <!-- Bottom Meta Row: Date + Journeys count -->
      <div class="mt-3 flex items-center justify-between gap-2 text-[13px] leading-[16px] text-[#6C7B7B]">
        <span class="inline-flex items-center gap-1.5 truncate">
          <svg
            viewBox="0 0 20 20"
            class="h-[15px] w-[15px] shrink-0"
            fill="none"
            stroke="currentColor"
            stroke-width="1.6"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <rect x="3" y="4.2" width="14" height="12.8" rx="1.6" />
            <path d="M3 8.2h14M6.8 2.5v3.2M13.2 2.5v3.2" />
          </svg>
          <span>{{ formatRange(row.departure_date, row.return_date) }}</span>
        </span>

        <span class="inline-flex shrink-0 items-center gap-1.5">
          <svg
            viewBox="0 0 20 20"
            class="h-[15px] w-[15px] shrink-0"
            fill="none"
            stroke="currentColor"
            stroke-width="1.6"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <circle cx="5" cy="10" r="2" />
            <circle cx="15" cy="10" r="2" />
            <path d="M7 10h6" />
          </svg>
          <span>{{ legCount }} {{ legCount === 1 ? 'journey' : 'journeys' }}</span>
        </span>
      </div>
    </button>

    <!-- Inline Approval Actions for Team Requests (Screen 2) -->
    <div
      v-if="showEmployee && (canApprove || canReject)"
      class="mt-3.5 flex items-center gap-2"
    >
      <button
        type="button"
        class="h-[44px] rounded-[10px] border border-[#E5ECEA] bg-white px-3.5 text-[13px] font-semibold text-[#1D2C2C] active:bg-[#F5F8F7]"
        @click="$emit('select', row)"
      >
        View
      </button>

      <button
        v-if="canReject"
        type="button"
        :disabled="acting"
        class="flex h-[44px] flex-1 items-center justify-center gap-1.5 rounded-[10px] text-[13px] font-semibold text-[#6C7B7B] active:bg-[#FDECEC] disabled:opacity-50"
        @click="$emit('reject', row)"
      >
        <svg
          viewBox="0 0 20 20"
          class="h-4 w-4 text-[#B43930]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
        >
          <path d="m5 5 10 10M15 5 5 10" />
        </svg>
        <span>Reject</span>
      </button>

      <button
        v-if="canApprove"
        type="button"
        :disabled="acting"
        class="flex h-[44px] flex-1 items-center justify-center gap-1.5 rounded-[10px] bg-[#3B7374] text-[13px] font-semibold text-white active:opacity-90 disabled:opacity-50"
        @click="$emit('approve', row)"
      >
        <svg
          viewBox="0 0 20 20"
          class="h-4 w-4"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="m4.5 10.5 3.5 3.5 7.5-8" />
        </svg>
        <span>Approve</span>
      </button>
    </div>
  </div>
</template>
