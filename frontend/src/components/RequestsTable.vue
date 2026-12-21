<script setup lang="ts">
import { formatDate, formatRange, toTitleCase, tripDays } from '../lib/format'
import { formatRouteChain, type TravelRequestRow } from '../lib/travel'
import StatusBadge from './StatusBadge.vue'

withDefaults(
  defineProps<{
    rows: TravelRequestRow[]
    /** Employee column (My travel requests) instead of the submitted date. */
    showEmployee?: boolean
  }>(),
  { showEmployee: false },
)

defineEmits<{ select: [row: TravelRequestRow] }>()

const headClass =
  'whitespace-nowrap px-3 py-[10px] text-[9px] font-semibold uppercase leading-[11px] tracking-[0.04em] text-[#6C7B7B] sm:px-[22px] sm:py-[14px]'
</script>

<template>
  <!-- Mobile: card list instead of a horizontally scrolling table. -->
  <div class="divide-y divide-[#E5ECEA] md:hidden">
    <div v-for="row in rows" :key="row.name" class="px-4 py-4">
      <div class="flex items-start justify-between gap-3">
        <span class="text-[12px] font-semibold leading-[15px] text-[#3B7374]">
          {{ row.name }}
        </span>
        <StatusBadge :state="row.workflow_state" />
      </div>

      <p v-if="showEmployee" class="mt-2 truncate text-[13px] font-medium leading-[16px] text-[#1D2C2C]">
        {{ toTitleCase(row.employee_name) || '—' }}
        <span class="font-normal text-[#6C7B7B]"> · {{ row.travel_type || 'Domestic' }} travel</span>
      </p>

      <p class="mt-1 truncate text-[13px] font-medium leading-[16px] text-[#1D2C2C]">
        {{ formatRouteChain(row) }}
        <span
          v-if="(row.itinerary?.length || 0) > 1"
          class="ml-1 rounded bg-[#EAF2F1] px-1.5 py-0.5 text-[10px] font-medium text-[#3B7374]"
        >
          {{ row.itinerary?.length }} legs
        </span>
      </p>

      <p class="mt-1 text-[12px] leading-[15px] text-[#6C7B7B]">
        {{ formatRange(row.departure_date, row.return_date) }}
        · {{ tripDays(row.departure_date, row.return_date) }} days
        <template v-if="!showEmployee">
          · Submitted {{ formatDate(row.creation) }}
        </template>
      </p>

      <p v-if="row.purpose_of_travel" class="mt-1 truncate text-[12px] leading-[15px] text-[#6C7B7B]">
        {{ row.purpose_of_travel }}
      </p>

      <div class="mt-2 flex flex-wrap items-center gap-x-5">
        <button
          type="button"
          class="inline-flex min-h-[44px] items-center text-[12px] font-medium leading-[15px] text-[#3B7374] hover:underline"
          @click="$emit('select', row)"
        >
          View details →
        </button>
        <RouterLink
          v-if="row.workflow_state === 'Draft'"
          :to="`/requests/${row.name}/edit`"
          class="inline-flex min-h-[44px] items-center text-[12px] font-medium leading-[15px] text-[#6C7B7B] hover:text-[#3B7374] hover:underline"
        >
          Edit draft →
        </RouterLink>
      </div>
    </div>
  </div>

  <div class="hidden overflow-x-auto touch-pan-x md:block">
    <table
      class="w-full border-collapse text-left"
      :class="showEmployee ? 'min-w-[880px]' : 'min-w-[780px]'"
    >
      <thead>
        <tr class="bg-[#F5F8F7]">
          <th :class="headClass">Request ID</th>
          <th v-if="showEmployee" :class="headClass">Employee</th>
          <th :class="headClass">From–To</th>
          <th :class="headClass">Travel date</th>
          <th :class="headClass">Purpose</th>
          <th v-if="!showEmployee" :class="headClass">Submitted</th>
          <th :class="headClass">Status</th>
          <th :class="headClass">Action</th>
        </tr>
      </thead>
      <tbody>
        <tr
          v-for="row in rows"
          :key="row.name"
          class="h-[56px] border-b border-[#E5ECEA] transition-colors last:border-b-0 hover:bg-[#F7FAF9]"
        >
          <td class="whitespace-nowrap px-3 py-2 sm:px-[22px] sm:py-3">
            <span class="text-[12px] font-medium leading-[15px] text-[#3B7374]">
              {{ row.name }}
            </span>
          </td>

          <td v-if="showEmployee" class="px-3 py-2 sm:px-[22px] sm:py-3">
            <p class="text-[12px] font-medium leading-[15px] text-[#1D2C2C]">
              {{ toTitleCase(row.employee_name) || '—' }}
            </p>
            <p class="mt-1 text-[10px] leading-[12px] text-[#6C7B7B]">
              {{ row.travel_type || 'Domestic' }} travel
            </p>
          </td>

          <td class="px-3 py-2 sm:px-[22px] sm:py-2.5">
            <div class="flex items-center gap-1.5">
              <p class="max-w-[240px] truncate text-[12px] font-medium leading-[15px] text-[#1D2C2C]">
                {{ formatRouteChain(row) }}
              </p>
              <span
                v-if="(row.itinerary?.length || 0) > 1"
                class="shrink-0 rounded bg-[#EAF2F1] px-1.5 py-0.5 text-[10px] font-medium text-[#3B7374]"
              >
                {{ row.itinerary?.length }}
              </span>
            </div>
          </td>

          <td class="px-3 py-2 sm:px-[22px] sm:py-3">
            <p class="whitespace-nowrap text-[12px] leading-[15px] text-[#1D2C2C]">
              {{ formatRange(row.departure_date, row.return_date) }}
            </p>
            <p class="mt-1 text-[10px] leading-[12px] text-[#6C7B7B]">
              {{ tripDays(row.departure_date, row.return_date) }} days
            </p>
          </td>

          <td class="px-3 py-2 sm:px-[22px] sm:py-3">
            <p
              class="max-w-[220px] truncate text-[12px] leading-[15px] text-[#1D2C2C]"
              :title="row.purpose_of_travel || '—'"
            >
              {{ row.purpose_of_travel || '—' }}
            </p>
          </td>

          <td
            v-if="!showEmployee"
            class="whitespace-nowrap px-3 py-2 sm:px-[22px] sm:py-3 text-[12px] leading-[15px] text-[#6C7B7B]"
          >
            {{ formatDate(row.creation) }}
          </td>

          <td class="px-3 py-2 sm:px-[22px] sm:py-3">
            <StatusBadge :state="row.workflow_state" />
          </td>

          <td class="px-3 py-2 sm:px-[22px] sm:py-3">
            <button
              type="button"
              class="whitespace-nowrap text-[11px] font-medium leading-[13px] text-[#3B7374] hover:underline"
              @click="$emit('select', row)"
            >
              View details →
            </button>
            <RouterLink
              v-if="row.workflow_state === 'Draft'"
              :to="`/requests/${row.name}/edit`"
              class="mt-1 block whitespace-nowrap text-[11px] font-medium leading-[13px] text-[#6C7B7B] hover:text-[#3B7374] hover:underline"
            >
              Edit draft →
            </RouterLink>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
