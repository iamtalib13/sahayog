<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import AppSelect from '../components/AppSelect.vue'
import MonthView from '../components/MonthView.vue'
import RequestDetailsModal from '../components/RequestDetailsModal.vue'
import TravelDetailsPanel from '../components/TravelDetailsPanel.vue'
import {
  addDays,
  addMonths,
  formatDayPadded,
  formatMonthShort,
  formatMonthYear,
  formatRange,
  formatWeekRange,
  formatWeekdayShort,
  parseDate,
  startOfMonth,
  toISODate,
  today,
  toTitleCase,
  weekDays,
} from '../lib/format'
import {
  ALL_STATES,
  formatRouteChain,
  loadTravel,
  stateLabel,
  stateTone,
  toCalendarEvents,
  travelStore,
  type CalendarEvent,
  type StatusTone,
} from '../lib/travel'
import {
  mobileCalendarEmployeeActive,
  mobileCalendarEmployeeOpen,
  mobileCalendarStatusActive,
  mobileCalendarStatusOpen,
} from '../lib/calendarUi'

onMounted(() => loadTravel())

onUnmounted(() => {
  mobileCalendarEmployeeOpen.value = false
  mobileCalendarStatusOpen.value = false
  mobileCalendarEmployeeActive.value = false
  mobileCalendarStatusActive.value = false
})

const cursor = ref(today())
const view = ref<'month' | 'week'>('month')
const employeeFilter = ref('all')
const statusFilter = ref('all')
const selectedId = ref('')

watch(mobileCalendarEmployeeOpen, (open) => {
  if (open) mobileCalendarStatusOpen.value = false
})
watch(mobileCalendarStatusOpen, (open) => {
  if (open) mobileCalendarEmployeeOpen.value = false
})
watch(employeeFilter, (value) => {
  mobileCalendarEmployeeActive.value = value !== 'all'
}, { immediate: true })
watch(statusFilter, (value) => {
  mobileCalendarStatusActive.value = value !== 'all'
}, { immediate: true })

const allEvents = computed(() => toCalendarEvents(travelStore.requests))

const employeeOptions = computed(() => travelStore.employees)

const employeeSelectOptions = computed(() => [
  { label: 'All employees', value: 'all' },
  ...employeeOptions.value.map((employee) => ({
    label: employee.employee_name || employee.name,
    value: employee.name,
  })),
])

const statusSelectOptions = computed(() => [
  { label: 'All statuses', value: 'all' },
  ...ALL_STATES.map((state) => ({ label: stateLabel(state), value: state })),
])

const events = computed(() =>
  allEvents.value.filter((event) => {
    if (employeeFilter.value !== 'all' && event.row.employee !== employeeFilter.value) {
      return false
    }
    if (statusFilter.value !== 'all' && event.workflow_state !== statusFilter.value) {
      return false
    }
    return true
  }),
)

const selectedEvent = computed<CalendarEvent | null>(
  () => events.value.find((event) => event.id === selectedId.value) || null,
)
const mobileDetailsOpen = ref(false)

// Phone/tablet agenda: the 7-column month grid is too dense below `lg`, so we
// render the visible period as a date-grouped list instead.
const dotTone: Record<StatusTone, string> = {
  green: 'bg-[#217344]',
  amber: 'bg-[#8D620C]',
  gray: 'bg-[#758484]',
  blue: 'bg-[#3B7374]',
  red: 'bg-[#B43930]',
}

const period = computed(() => {
  if (view.value === 'week') {
    const days = weekDays(cursor.value)
    return { start: days[0], end: days[6] }
  }
  const start = startOfMonth(cursor.value)
  const end = new Date(start.getFullYear(), start.getMonth() + 1, 0)
  return { start, end }
})

const agendaGroups = computed(() => {
  const { start, end } = period.value
  const groups = new Map<
    string,
    { key: string; date: Date; events: CalendarEvent[] }
  >()

  const visible = events.value
    .filter((event) => {
      const eventStart = parseDate(event.start)
      const eventEnd = parseDate(event.end)
      if (!eventStart || !eventEnd) return false
      return eventStart <= end && eventEnd >= start
    })
    .sort((a, b) => a.start.localeCompare(b.start))

  for (const event of visible) {
    const date = parseDate(event.start)
    if (!date) continue
    const key = toISODate(date)
    const group = groups.get(key)
    if (group) group.events.push(event)
    else groups.set(key, { key, date, events: [event] })
  }

  return [...groups.values()].sort(
    (a, b) => a.date.getTime() - b.date.getTime(),
  )
})

const title = computed(() =>
  view.value === 'month'
    ? formatMonthYear(cursor.value)
    : `Week of ${formatWeekRange(weekDays(cursor.value))}`,
)

watch(events, () => {
  if (selectedId.value && !selectedEvent.value) selectedId.value = ''
})

function previous() {
  cursor.value =
    view.value === 'month'
      ? addMonths(startOfMonth(cursor.value), -1)
      : addDays(cursor.value, -7)
}

function next() {
  cursor.value =
    view.value === 'month'
      ? addMonths(startOfMonth(cursor.value), 1)
      : addDays(cursor.value, 7)
}

function goToday() {
  cursor.value = today()
}

function selectEvent(event: CalendarEvent) {
  selectedId.value = event.id
  if (typeof window !== 'undefined' && window.innerWidth < 768) {
    mobileDetailsOpen.value = true
  }
}
</script>

<template>
  <div class="mx-auto w-full max-w-[1280px] px-4 pb-10 pt-5 sm:px-6 md:pt-6 lg:px-8">
    <!-- Mobile header toolbar (unchanged) -->
    <div class="md:hidden">
      <div class="flex flex-wrap items-center gap-2.5">
        <h2 class="mr-2 text-[18px] font-semibold leading-[22px] text-[#1D2C2C]">
          {{ title }}
        </h2>

        <div class="flex items-center gap-1.5">
          <button
            type="button"
            class="flex h-10 w-10 items-center justify-center rounded-[6px] border border-[#E5ECEA] bg-white text-[#1D2C2C] hover:bg-[#F5F8F7] sm:h-[38px] sm:w-8"
            aria-label="Previous period"
            @click="previous"
          >
            ‹
          </button>
          <button
            type="button"
            class="flex h-10 w-10 items-center justify-center rounded-[6px] border border-[#E5ECEA] bg-white text-[#1D2C2C] hover:bg-[#F5F8F7] sm:h-[38px] sm:w-8"
            aria-label="Next period"
            @click="next"
          >
            ›
          </button>
        </div>

        <div class="hidden w-full md:block md:w-auto">
          <AppSelect
            v-model="employeeFilter"
            :options="employeeSelectOptions"
            placeholder="All employees"
          />
        </div>

        <div class="hidden w-full md:block md:w-auto">
          <AppSelect
            v-model="statusFilter"
            :options="statusSelectOptions"
            placeholder="All statuses"
          />
        </div>

        <div class="ml-auto hidden h-[38px] items-center rounded-[7px] bg-[#EDF2F1] p-[3px] md:flex">
          <button
            type="button"
            class="flex h-[32px] w-[84px] items-center justify-center rounded-[5px] text-[12px] leading-[15px]"
            :class="
              view === 'month'
                ? 'bg-white font-semibold text-[#1D2C2C] shadow-sm'
                : 'font-medium text-[#6C7B7B]'
            "
            @click="view = 'month'"
          >
            Month
          </button>
          <button
            type="button"
            class="flex h-[32px] w-[84px] items-center justify-center rounded-[5px] text-[12px] leading-[15px]"
            :class="
              view === 'week'
                ? 'bg-white font-semibold text-[#1D2C2C] shadow-sm'
                : 'font-medium text-[#6C7B7B]'
            "
            @click="view = 'week'"
          >
            Week
          </button>
        </div>
      </div>
    </div>

    <!-- Calendar toolbar -->
    <div
      class="hidden flex-wrap items-center gap-2.5 rounded-[14px] border border-[#E6E6E6] bg-white px-3.5 py-3 shadow-[0_2px_8px_rgba(0,0,0,0.035)] md:flex md:mt-5"
    >
      <div class="flex items-center gap-1">
        <button
          type="button"
          class="flex h-9 w-9 items-center justify-center rounded-[9px] border border-[#E6E6E6] bg-white text-[16px] text-[#171717] transition hover:bg-[#FAFAFA]"
          aria-label="Previous period"
          @click="previous"
        >
          ‹
        </button>
        <button
          type="button"
          class="flex h-9 w-9 items-center justify-center rounded-[9px] border border-[#E6E6E6] bg-white text-[16px] text-[#171717] transition hover:bg-[#FAFAFA]"
          aria-label="Next period"
          @click="next"
        >
          ›
        </button>
      </div>

      <button
        type="button"
        class="inline-flex h-9 items-center rounded-[9px] border border-[#E6E6E6] bg-white px-3 text-[11px] font-semibold text-[#404040] transition hover:bg-[#FAFAFA]"
        @click="goToday"
      >
        Today
      </button>

      <h2 class="ml-1 mr-1 text-[16px] font-semibold leading-[20px] text-[#171717] md:text-[18px] md:leading-[22px]">
        {{ title }}
      </h2>

      <div class="hidden w-[170px] md:block">
        <AppSelect
          v-model="employeeFilter"
          :options="employeeSelectOptions"
          placeholder="All employees"
        />
      </div>

      <div class="hidden w-[158px] md:block">
        <AppSelect
          v-model="statusFilter"
          :options="statusSelectOptions"
          placeholder="All statuses"
        />
      </div>

      <div class="ml-auto hidden h-9 items-center rounded-[10px] bg-[#F3F3F3] p-[3px] md:flex">
        <button
          type="button"
          class="flex h-[30px] w-[76px] items-center justify-center rounded-[8px] text-[11.5px] leading-[15px] transition"
          :class="
            view === 'month'
              ? 'bg-white font-semibold text-[#171717] shadow-[0_1px_2px_rgba(0,0,0,0.08)]'
              : 'font-medium text-[#737373]'
          "
          @click="view = 'month'"
        >
          Month
        </button>
        <button
          type="button"
          class="flex h-[30px] w-[76px] items-center justify-center rounded-[8px] text-[11.5px] leading-[15px] transition"
          :class="
            view === 'week'
              ? 'bg-white font-semibold text-[#171717] shadow-[0_1px_2px_rgba(0,0,0,0.08)]'
              : 'font-medium text-[#737373]'
          "
          @click="view = 'week'"
        >
          Week
        </button>
      </div>
    </div>

    <!-- Mobile calendar filters (toggled from header icons) -->
    <div v-if="mobileCalendarEmployeeOpen" class="mt-3 md:hidden">
      <div class="rounded-xl border border-[#E5E7EB] bg-white p-4 shadow-sm" style="font-family: Inter, ui-sans-serif, system-ui, -apple-system, sans-serif;">
        <div class="flex items-center justify-between gap-3">
          <p class="text-[13px] font-semibold text-[#111827]">Employee</p>
          <button
            v-if="employeeFilter !== 'all'"
            type="button"
            class="text-[12px] font-medium text-[#6B7280]"
            @click="employeeFilter = 'all'; mobileCalendarEmployeeOpen = false"
          >
            Clear
          </button>
        </div>
        <div class="mt-3 max-h-56 space-y-1 overflow-y-auto">
          <button
            v-for="option in employeeSelectOptions"
            :key="option.value"
            type="button"
            class="flex w-full items-center justify-between rounded-lg px-3 py-2 text-left text-[13px]"
            :class="employeeFilter === option.value ? 'bg-[#EFF6FF] font-medium text-[#1D4ED8]' : 'text-[#374151] active:bg-[#F3F4F6]'"
            @click="employeeFilter = option.value; mobileCalendarEmployeeOpen = false"
          >
            <span class="truncate">{{ option.label }}</span>
            <span v-if="employeeFilter === option.value" class="text-[#1D4ED8]">✓</span>
          </button>
        </div>
      </div>
    </div>

    <div v-if="mobileCalendarStatusOpen" class="mt-3 md:hidden">
      <div class="rounded-xl border border-[#E5E7EB] bg-white p-4 shadow-sm" style="font-family: Inter, ui-sans-serif, system-ui, -apple-system, sans-serif;">
        <div class="flex items-center justify-between gap-3">
          <p class="text-[13px] font-semibold text-[#111827]">Status</p>
          <button
            v-if="statusFilter !== 'all'"
            type="button"
            class="text-[12px] font-medium text-[#6B7280]"
            @click="statusFilter = 'all'; mobileCalendarStatusOpen = false"
          >
            Clear
          </button>
        </div>
        <div class="mt-3 flex flex-wrap gap-2">
          <button
            v-for="option in statusSelectOptions"
            :key="option.value"
            type="button"
            class="rounded-full border px-3 py-1.5 text-[12px] font-medium transition"
            :class="
              statusFilter === option.value
                ? 'border-[#1D4ED8] bg-[#EFF6FF] text-[#1D4ED8]'
                : 'border-[#E5E7EB] bg-[#F3F4F6] text-[#374151]'
            "
            @click="statusFilter = option.value; mobileCalendarStatusOpen = false"
          >
            {{ option.label }}
          </button>
        </div>
      </div>
    </div>

    <div class="mt-4 grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_340px]">
      <div class="min-w-0">
        <MonthView
          :cursor="cursor"
          :events="events"
          :selected="selectedId"
          :mode="view"
          @select="selectEvent"
        />

        <!-- Phone agenda list below the compact calendar. -->
        <div class="mt-4 md:hidden">
          <div
            v-if="!agendaGroups.length"
            class="rounded-lg border border-[#E5ECEA] bg-white px-4 py-8 text-center"
          >
            <p class="text-[13px] font-medium leading-[16px] text-[#1D2C2C]">
              No travel scheduled
            </p>
            <p class="mt-1 text-[12px] leading-[16px] text-[#6C7B7B]">
              Nothing planned for {{ title.toLowerCase() }}.
            </p>
          </div>

          <div v-else class="space-y-5">
            <div v-for="group in agendaGroups" :key="group.key">
              <p
                class="mb-2 flex items-center gap-2 px-1 text-[11px] font-semibold uppercase leading-[13px] tracking-[0.06em] text-[#6C7B7B]"
              >
                <span
                  class="flex h-[26px] w-[26px] items-center justify-center rounded-[6px] bg-[#EAF2F1] text-[11px] font-semibold text-[#1D2C2C]"
                >
                  {{ formatDayPadded(group.date) }}
                </span>
                {{ formatWeekdayShort(group.date) }} ·
                {{ formatMonthShort(group.date) }}
              </p>

              <div class="divide-y divide-gray-100 overflow-hidden rounded-lg bg-white">
                <button
                  v-for="event in group.events"
                  :key="event.id"
                  type="button"
                  class="w-full px-4 py-3.5 text-left transition active:bg-gray-50"
                  :class="
                    selectedId === event.id ? 'bg-gray-50' : ''
                  "
                  @click="selectEvent(event)"
                >
                  <div class="flex items-start justify-between gap-3">
                    <p
                      class="min-w-0 truncate text-[14px] font-medium leading-snug text-gray-900"
                    >
                      {{ formatRouteChain(event.row) }}
                    </p>
                    <span
                      class="inline-flex shrink-0 items-center gap-1.5 text-[11px] font-medium leading-[12px] text-gray-600"
                    >
                      <span
                        class="h-[6px] w-[6px] rounded-full"
                        :class="dotTone[stateTone(event.workflow_state)]"
                      />
                      {{ stateLabel(event.workflow_state) }}
                    </span>
                  </div>
                  <p class="mt-1 truncate text-xs text-gray-600">
                    {{ toTitleCase(event.employee_name) || '—' }}
                  </p>
                  <p class="mt-0.5 text-[11px] text-gray-500">
                    {{ formatRange(event.start, event.end) }}
                  </p>
                </button>
              </div>
            </div>
          </div>
        </div>

        <div class="mt-4 flex flex-wrap items-center gap-5 md:hidden text-[11px] leading-[13px] text-[#6C7B7B]">
          <span class="inline-flex items-center gap-2">
            <span class="h-[7px] w-[7px] rounded-full bg-[#217344]" /> Approved
          </span>
          <span class="inline-flex items-center gap-2">
            <span class="h-[7px] w-[7px] rounded-full bg-[#8D620C]" /> Pending approval
          </span>
          <span class="inline-flex items-center gap-2">
            <span class="h-[7px] w-[7px] rounded-full bg-[#758484]" /> Draft
          </span>
          <span class="inline-flex items-center gap-2">
            <span class="h-[7px] w-[7px] rounded-full bg-[#B43930]" /> Rejected
          </span>
        </div>

        <div class="mt-4 hidden flex-wrap items-center gap-2 md:flex text-[11px] leading-[13px] text-[#737373]">
          <span class="inline-flex items-center gap-2 rounded-full border border-[#E6E6E6] bg-white px-2.5 py-1.5">
            <span class="h-[7px] w-[7px] rounded-full bg-[#1B7A4B]" /> Approved
          </span>
          <span class="inline-flex items-center gap-2 rounded-full border border-[#E6E6E6] bg-white px-2.5 py-1.5">
            <span class="h-[7px] w-[7px] rounded-full bg-[#9A6700]" /> Pending approval
          </span>
          <span class="inline-flex items-center gap-2 rounded-full border border-[#E6E6E6] bg-white px-2.5 py-1.5">
            <span class="h-[7px] w-[7px] rounded-full bg-[#737373]" /> Draft
          </span>
          <span class="inline-flex items-center gap-2 rounded-full border border-[#E6E6E6] bg-white px-2.5 py-1.5">
            <span class="h-[7px] w-[7px] rounded-full bg-[#B42318]" /> Rejected
          </span>
        </div>
      </div>

      <aside class="hidden lg:sticky lg:top-[88px] lg:block">
        <TravelDetailsPanel
          v-if="selectedEvent"
          :request="selectedEvent.row"
          closable
          @close="selectedId = ''"
        />
        <div
          v-else
          class="rounded-[16px] border border-[#E6E6E6] bg-white px-5 py-7 text-center shadow-[0_2px_8px_rgba(0,0,0,0.035)]"
        >
          <span
            class="mx-auto flex h-11 w-11 items-center justify-center rounded-full bg-[#F2F2F2] text-[#262626]"
          >
            <svg
              viewBox="0 0 24 24"
              class="h-5 w-5"
              fill="none"
              stroke="currentColor"
              stroke-width="1.7"
              stroke-linecap="round"
              stroke-linejoin="round"
              aria-hidden="true"
            >
              <rect x="3" y="4" width="18" height="17" rx="2.5" />
              <path d="M8 2v4M16 2v4M3 10h18" />
            </svg>
          </span>
          <p class="mt-3 text-[13px] font-semibold text-[#171717]">
            Select a trip
          </p>
          <p class="mt-1.5 text-[11.5px] leading-[17px] text-[#737373]">
            Choose a travel request on the calendar to see the employee, dates,
            purpose and approval status.
          </p>
        </div>
      </aside>
    </div>

    <div v-if="selectedEvent" class="mt-5 hidden md:block lg:hidden">
      <TravelDetailsPanel
        :request="selectedEvent.row"
        closable
        @close="selectedId = ''"
      />
    </div>

    <div class="md:hidden">
      <RequestDetailsModal
        v-model:open="mobileDetailsOpen"
        :request="selectedEvent?.row || null"
      />
    </div>
  </div>
</template>
