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
  'whitespace-nowrap px-4 py-[11px] text-[10px] font-semibold uppercase leading-[12px] tracking-[0.06em] text-[#737373] first:pl-5 last:pr-5 sm:px-5'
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
      :class="showEmployee ? 'min-w-[920px]' : 'min-w-[800px]'"
    >
      <thead>
        <tr class="bg-[#FAFAFA]">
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
          class="border-b border-[#E6E6E6] transition-colors last:border-b-0 hover:bg-[#F7F7F7]"
        >
          <td class="whitespace-nowrap px-4 py-3.5 first:pl-5 sm:px-5">
            <span class="text-[11.5px] font-semibold leading-[15px] text-[#262626]">
              {{ row.name }}
            </span>
          </td>

          <td v-if="showEmployee" class="px-4 py-3.5 sm:px-5">
            <p class="text-[12.5px] font-semibold leading-[17px] text-[#171717]">
              {{ toTitleCase(row.employee_name) || '—' }}
            </p>
            <p class="mt-0.5 text-[10.5px] leading-[13px] text-[#737373]">
              {{ row.travel_type || 'Domestic' }} travel
            </p>
          </td>

          <td class="px-4 py-3.5 sm:px-5">
            <div class="flex items-center gap-2">
              <p class="max-w-[230px] truncate text-[12.5px] font-semibold leading-[17px] text-[#171717]">
                {{ formatRouteChain(row) }}
              </p>
              <span
                v-if="(row.itinerary?.length || 0) > 1"
                class="shrink-0 rounded-md bg-[#F2F2F2] px-1.5 py-0.5 text-[10px] font-semibold text-[#262626]"
              >
                {{ row.itinerary?.length }} legs
              </span>
            </div>
            <p class="mt-0.5 text-[10.5px] leading-[13px] text-[#737373]">
              {{ row.mode_of_travel || 'Travel' }}
            </p>
          </td>

          <td class="px-4 py-3.5 sm:px-5">
            <p class="whitespace-nowrap text-[12px] font-medium leading-[16px] text-[#171717]">
              {{ formatRange(row.departure_date, row.return_date) }}
            </p>
            <p class="mt-0.5 text-[10.5px] leading-[13px] text-[#737373]">
              {{ tripDays(row.departure_date, row.return_date) }} days
            </p>
          </td>

          <td class="px-4 py-3.5 sm:px-5">
            <p
              class="max-w-[190px] truncate text-[12px] leading-[17px] text-[#404040]"
              :title="row.purpose_of_travel || '—'"
            >
              {{ row.purpose_of_travel || '—' }}
            </p>
          </td>

          <td
            v-if="!showEmployee"
            class="whitespace-nowrap px-4 py-3.5 sm:px-5 text-[12px] leading-[16px] text-[#737373]"
          >
            {{ formatDate(row.creation) }}
          </td>

          <td class="px-4 py-3.5 sm:px-5">
            <StatusBadge :state="row.workflow_state" pill />
          </td>

          <td class="px-4 py-3.5 last:pr-5 sm:px-5">
            <div class="flex flex-col items-start gap-1">
              <button
                type="button"
                class="inline-flex items-center gap-1 whitespace-nowrap rounded-full border border-[#E0E0E0] bg-white px-2.5 py-1 text-[11px] font-semibold leading-[14px] text-[#262626] transition hover:border-[#BDBDBD] hover:bg-[#F5F5F5]"
                @click="$emit('select', row)"
              >
                View
                <span aria-hidden="true">→</span>
              </button>
              <RouterLink
                v-if="row.workflow_state === 'Draft'"
                :to="`/requests/${row.name}/edit`"
                class="whitespace-nowrap px-1 text-[10.5px] font-semibold leading-[13px] text-[#737373] hover:text-[#262626] hover:underline"
              >
                Edit draft
              </RouterLink>
            </div>
          </td>
        </tr>
      </tbody>
    </table>
  </div>
</template>
