<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Badge, Button, TabButtons, toast } from 'frappe-ui'
import EmptyState from '../components/EmptyState.vue'
import FilterSheet from '../components/FilterSheet.vue'
import MobileRequestRow from '../components/MobileRequestRow.vue'
import RequestDetailsModal from '../components/RequestDetailsModal.vue'
import RequestsTable from '../components/RequestsTable.vue'
import { addDays, parseDate, toISODate, today } from '../lib/format'
import {
  ALL_STATES,
  applyTravelWorkflow,
  countForTab,
  errorMessage,
  getAvailableTravelActions,
  loadTravel,
  matchesTab,
  PENDING_STATES,
  refreshTravel,
  REQUEST_TABS,
  stateLabel,
  travelStore,
  upcomingRows,
  type TravelRequestRow,
} from '../lib/travel'

onMounted(() => loadTravel())

const PAGE_SIZE = 6

const route = useRoute()
const TAB_KEYS = new Set(REQUEST_TABS.map((tab) => tab.key))
const DATE_FILTERS = new Set([
  'all',
  'upcoming',
  'this-month',
  'last-30',
  'this-year',
])

function queryText(key: string): string {
  const value = route.query[key]
  return typeof value === 'string' ? value : ''
}

// Dashboard KPI cards link here with `?tab=` / `?date=` so the matching
// filter is already applied when the list opens.
const activeTab = ref(
  TAB_KEYS.has(queryText('tab')) ? queryText('tab') : 'all',
)
const search = ref('')
const dateFilter = ref(
  DATE_FILTERS.has(queryText('date')) ? queryText('date') : 'all',
)
const statusFilter = ref('all')
const customFromDate = ref('')
const customToDate = ref('')
const filterSheetOpen = ref(false)
const scopeTab = ref<'my' | 'team'>(
  queryText('scope') === 'team' ? 'team' : 'my',
)
const actingName = ref('')
const page = ref(1)

const detailsOpen = ref(false)
const selectedRequest = ref<TravelRequestRow | null>(null)

const rows = computed(() => travelStore.requests)

// Same definition as the dashboard's "Upcoming trips" KPI: future
// departures in the next 30 days, excluding rejected requests.
const upcomingNames = computed(
  () =>
    new Set(
      upcomingRows(rows.value, toISODate(today()), 30).map((row) => row.name),
    ),
)

const currentTab = computed(
  () => REQUEST_TABS.find((tab) => tab.key === activeTab.value) || REQUEST_TABS[0],
)

const tabCounts = computed(() =>
  REQUEST_TABS.reduce<Record<string, number>>((counts, tab) => {
    counts[tab.key] = countForTab(rows.value, tab)
    return counts
  }, {}),
)

function inDateRange(row: TravelRequestRow): boolean {
  if (dateFilter.value === 'all') return true
  if (dateFilter.value === 'upcoming') return upcomingNames.value.has(row.name)
  const departure = parseDate(row.departure_date)
  if (!departure) return false
  const now = today()
  if (dateFilter.value === 'this-month') {
    return (
      departure.getMonth() === now.getMonth() &&
      departure.getFullYear() === now.getFullYear()
    )
  }
  if (dateFilter.value === 'last-30') {
    const start = addDays(now, -30)
    return departure >= start && departure <= now
  }
  if (dateFilter.value === 'this-year') {
    return departure.getFullYear() === now.getFullYear()
  }
  if (dateFilter.value === 'custom') {
    const depISO = toISODate(departure)
    if (customFromDate.value && depISO < customFromDate.value) return false
    if (customToDate.value && depISO > customToDate.value) return false
    return true
  }
  return true
}

const filtered = computed(() => {
  const query = search.value.trim().toLowerCase()
  return rows.value
    .filter((row) => matchesTab(row, currentTab.value))
    .filter((row) =>
      statusFilter.value === 'all'
        ? true
        : row.workflow_state === statusFilter.value,
    )
    .filter(inDateRange)
    .filter((row) => {
      if (!query) return true
      const legCities = (row.itinerary || []).flatMap((leg) => [
        leg.travel_from,
        leg.travel_to,
        leg.preferred_area_for_lodging,
      ])
      const haystack = [
        row.name,
        row.employee_name,
        row.from_city,
        row.to_city,
        row.purpose_of_travel,
        ...legCities,
      ]
        .filter(Boolean)
        .join(' ')
        .toLowerCase()
      return haystack.includes(query)
    })
})

const pageCount = computed(() =>
  Math.max(1, Math.ceil(filtered.value.length / PAGE_SIZE)),
)

const pageRows = computed(() => {
  const start = (page.value - 1) * PAGE_SIZE
  return filtered.value.slice(start, start + PAGE_SIZE)
})

const rangeStart = computed(() =>
  filtered.value.length ? (page.value - 1) * PAGE_SIZE + 1 : 0,
)
const rangeEnd = computed(() =>
  Math.min(filtered.value.length, page.value * PAGE_SIZE),
)

const pageNumbers = computed(() => {
  const total = pageCount.value
  const current = page.value
  if (total <= 7) return Array.from({ length: total }, (_, i) => i + 1)
  const start = Math.min(Math.max(current - 2, 1), total - 4)
  return Array.from({ length: 5 }, (_, i) => start + i)
})

watch([activeTab, search, dateFilter, statusFilter], () => {
  page.value = 1
})

// Keep the list in sync when a dashboard card (or any link) changes the query.
watch(
  () => route.query.tab,
  (value) => {
    if (typeof value === 'string' && TAB_KEYS.has(value)) activeTab.value = value
  },
)

watch(
  () => route.query.date,
  (value) => {
    if (typeof value === 'string' && DATE_FILTERS.has(value)) {
      dateFilter.value = value
    }
  },
)

watch(
  () => route.query.scope,
  (value) => {
    scopeTab.value = value === 'team' ? 'team' : 'my'
  },
)

watch(pageCount, () => {
  if (page.value > pageCount.value) page.value = pageCount.value
})

function openDetails(row: TravelRequestRow) {
  selectedRequest.value = row
  detailsOpen.value = true
}

const scopeOptions = [
  { value: 'my', label: 'My Request' },
  { value: 'team', label: 'Team Request' },
]

function isOwnRow(row: TravelRequestRow): boolean {
  const empId = travelStore.employee?.name
  const userId = travelStore.user
  return empId ? row.employee === empId : row.owner === userId
}

const mobileFilteredRows = computed(() =>
  filtered.value.filter((row) =>
    scopeTab.value === 'my' ? isOwnRow(row) : !isOwnRow(row),
  ),
)

const teamPendingCount = computed(
  () =>
    rows.value.filter(
      (row) => !isOwnRow(row) && PENDING_STATES.includes(row.workflow_state || ''),
    ).length,
)

const activeFilterLabel = computed(() =>
  statusFilter.value === 'all' ? 'All statuses' : stateLabel(statusFilter.value),
)

function applySheetFilters(payload: {
  statusFilter: string
  dateFilter: string
  fromDate: string
  toDate: string
}) {
  statusFilter.value = payload.statusFilter
  dateFilter.value = payload.dateFilter
  customFromDate.value = payload.fromDate
  customToDate.value = payload.toDate
}

function rowActions(row: TravelRequestRow) {
  return getAvailableTravelActions(
    row,
    travelStore.user,
    travelStore.employee?.name || '',
    travelStore.roles,
  )
}

function approveActionFor(row: TravelRequestRow) {
  return rowActions(row).find((item) => !item.action.toLowerCase().includes('reject'))
}

function rejectActionFor(row: TravelRequestRow) {
  return rowActions(row).find((item) => item.action.toLowerCase().includes('reject'))
}

async function handleQuickApprove(row: TravelRequestRow) {
  const actionObj = approveActionFor(row)
  if (!actionObj || actingName.value) return
  actingName.value = row.name
  try {
    await applyTravelWorkflow(row.name, actionObj.action)
    await refreshTravel()
    toast.success('Request approved', { description: row.name })
  } catch (exception) {
    toast.error('Could not approve request', {
      description: errorMessage(exception),
    })
  } finally {
    actingName.value = ''
  }
}

function handleQuickReject(row: TravelRequestRow) {
  // Open details sheet so approver enters mandatory rejection remarks.
  openDetails(row)
}

function nextPage() {
  if (page.value < pageCount.value) page.value += 1
}

function previousPage() {
  if (page.value > 1) page.value -= 1
}
</script>

<template>
  <!-- Mobile: flat frappe-ui list -->
  <div class="flex flex-col bg-white pb-24 md:hidden">
    <!-- Scope Tabs (My Request | Team Request) -->
    <div class="px-5 pt-1">
      <TabButtons v-model="scopeTab" fluid :options="scopeOptions" />
    </div>

    <!-- Search + Filter Row -->
    <div class="mt-3 flex items-center gap-2 px-5">
      <div class="relative flex-1">
        <svg
          viewBox="0 0 20 20"
          class="pointer-events-none absolute left-3 top-1/2 size-4 -translate-y-1/2 text-ink-gray-5"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
        >
          <circle cx="8.5" cy="8.5" r="5.5" />
          <path d="m13 13 4 4" />
        </svg>
        <input
          v-model="search"
          type="search"
          :placeholder="scopeTab === 'team' ? 'Search team requests' : 'Search requests'"
          class="h-10 w-full rounded-4 bg-surface-gray-2 pl-9 pr-3 text-base text-ink-gray-8 placeholder:text-ink-gray-4 focus:bg-surface-base focus:outline-none focus:ring-2 focus:ring-outline-gray-3"
        />
      </div>

      <button
        type="button"
        class="inline-flex h-10 shrink-0 items-center gap-1.5 rounded-4 bg-surface-gray-2 px-3 text-sm font-medium text-ink-gray-7 active:bg-surface-gray-3"
        @click="filterSheetOpen = true"
      >
        <svg
          viewBox="0 0 24 24"
          class="size-4 shrink-0 text-ink-gray-5"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <line x1="21" y1="4" x2="14" y2="4" />
          <line x1="10" y1="4" x2="3" y2="4" />
          <line x1="21" y1="12" x2="12" y2="12" />
          <line x1="8" y1="12" x2="3" y2="12" />
          <line x1="21" y1="20" x2="16" y2="20" />
          <line x1="12" y1="20" x2="3" y2="20" />
          <line x1="14" y1="2" x2="14" y2="6" />
          <line x1="8" y1="10" x2="8" y2="14" />
          <line x1="16" y1="18" x2="16" y2="22" />
        </svg>
        <span class="max-w-[84px] truncate">{{ activeFilterLabel }}</span>
        <svg
          viewBox="0 0 16 16"
          class="size-4 shrink-0 text-ink-gray-5"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="m4 6 4 4 4-4" />
        </svg>
      </button>
    </div>

    <!-- List summary + primary action -->
    <div class="mt-4 flex items-center justify-between gap-2 px-5">
      <p class="text-sm text-ink-gray-5">
        {{ mobileFilteredRows.length }}
        {{ mobileFilteredRows.length === 1 ? 'request' : 'requests' }}
      </p>

      <div class="flex items-center gap-2">
        <Badge
          v-if="scopeTab === 'team' && teamPendingCount"
          variant="subtle"
          theme="amber"
          :label="`${teamPendingCount} pending`"
        />
        <Button
          v-if="scopeTab === 'my'"
          variant="ghost"
          size="sm"
          icon-left="lucide-plus"
          label="New"
          route="/requests/new"
        />
      </div>
    </div>

    <!-- Request rows -->
    <div v-if="mobileFilteredRows.length" class="mt-1">
      <MobileRequestRow
        v-for="row in mobileFilteredRows"
        :key="row.name"
        :row="row"
        :show-employee="scopeTab === 'team'"
        :can-approve="scopeTab === 'team' && !!approveActionFor(row)"
        :can-reject="scopeTab === 'team' && !!rejectActionFor(row)"
        :acting="actingName === row.name"
        @select="openDetails"
        @approve="handleQuickApprove"
        @reject="handleQuickReject"
      />
    </div>

    <p v-else class="px-5 py-10 text-center text-md text-ink-gray-5">
      {{
        search
          ? 'No requests match your search.'
          : scopeTab === 'team'
            ? 'No team requests to review.'
            : 'No travel requests yet.'
      }}
    </p>

    <FilterSheet
      v-model:open="filterSheetOpen"
      :status-filter="statusFilter"
      :date-filter="dateFilter"
      :from-date="customFromDate"
      :to-date="customToDate"
      @apply="applySheetFilters"
    />
  </div>

  <!-- Desktop / Tablet: existing requests view (compact low-scroll spacing) -->
  <div class="mx-auto hidden w-full max-w-[1220px] px-4 pb-6 pt-5 md:block sm:px-6 lg:px-8">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div class="min-w-0">
        <h1 class="text-[22px] font-semibold leading-7 text-[#172B4D]">
          My travel requests
        </h1>
        <p class="mt-0.5 text-[12px] leading-4 text-[#68778D]">
          Manage and track all your travel requests in one place.
        </p>
      </div>

      <Button
        theme="blue"
        variant="solid"
        size="md"
        icon-left="lucide-plus"
        label="Create travel request"
        route="/requests/new"
      />
    </div>

    <section
      class="mt-5 rounded-[9px] border border-[#E5EAF1] bg-white shadow-[0_2px_5px_rgba(23,41,71,0.025)]"
    >
      <div class="scrollbar-hide relative overflow-x-auto border-b border-[#E5EAF1]">
        <div class="flex min-w-max items-center gap-7 px-[22px]">
          <button
            v-for="tab in REQUEST_TABS"
            :key="tab.key"
            type="button"
            class="relative flex items-center gap-2 pb-3 pt-5 text-[12px] leading-[15px]"
            :class="
              activeTab === tab.key
                ? 'font-semibold text-[#2563EB]'
                : 'font-medium text-[#68778D] hover:text-[#172B4D]'
            "
            @click="activeTab = tab.key"
          >
            {{ tab.label }}
            <span
              class="inline-flex h-[23px] min-w-[27px] items-center justify-center rounded-[5px] px-1.5 text-[10px] font-medium leading-[12px]"
              :class="
                activeTab === tab.key
                  ? 'bg-[#EFF5FF] text-[#2563EB]'
                  : 'bg-[#F1F4F8] text-[#68778D]'
              "
            >
              {{ String(tabCounts[tab.key] || 0).padStart(2, '0') }}
            </span>
            <span
              v-if="activeTab === tab.key"
              class="absolute inset-x-0 -bottom-px h-[3px] rounded-[1px] bg-[#2563EB]"
            />
          </button>
        </div>
        <div
          class="pointer-events-none absolute right-0 top-0 h-full w-10 bg-gradient-to-l from-white to-transparent sm:hidden"
        />
      </div>
      <p class="px-[22px] pb-2 pt-1 text-[10px] leading-[12px] text-[#68778D] sm:hidden">
        Swipe horizontally to see all tabs.
      </p>

      <div class="flex flex-wrap items-center gap-3 px-[22px] py-5">
        <div class="relative w-full sm:w-[422px]">
          <svg
            viewBox="0 0 18 18"
            class="pointer-events-none absolute left-3 top-1/2 h-[18px] w-[18px] -translate-y-1/2 text-[#68778D]"
            fill="none"
            stroke="currentColor"
            stroke-width="1.4"
            stroke-linecap="round"
          >
            <circle cx="8" cy="8" r="5.2" />
            <path d="m12 12 3.4 3.4" />
          </svg>
          <input
            v-model="search"
            type="search"
            placeholder="Search by request ID, employee or route"
            class="h-11 w-full rounded-[6px] border border-[#E5EAF1] bg-white pl-9 pr-3 text-[11px] leading-[13px] text-[#172B4D] placeholder:text-[#68778D] focus:border-[#2563EB] focus:outline-none sm:h-[38px]"
          />
        </div>

        <div class="relative w-full sm:w-auto sm:ml-auto">
          <select
            v-model="dateFilter"
            class="h-11 w-full appearance-none rounded-[6px] border border-[#E5EAF1] bg-white pl-3 pr-8 text-[12px] font-medium text-[#172B4D] focus:outline-none focus:ring-1 focus:ring-[#2563EB] sm:h-[38px]"
            aria-label="Filter by date"
          >
            <option value="all">All dates</option>
            <option value="upcoming">Upcoming (30 days)</option>
            <option value="this-month">This month</option>
            <option value="last-30">Last 30 days</option>
            <option value="this-year">This year</option>
          </select>
          <span class="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[11px] text-[#68778D]">
            ⌄
          </span>
        </div>

        <div class="relative w-full sm:w-auto">
          <select
            v-model="statusFilter"
            class="h-11 w-full appearance-none rounded-[6px] border border-[#E5EAF1] bg-white pl-3 pr-8 text-[12px] font-medium text-[#172B4D] focus:outline-none focus:ring-1 focus:ring-[#2563EB] sm:h-[38px]"
            aria-label="Filter by status"
          >
            <option value="all">All statuses</option>
            <option v-for="state in ALL_STATES" :key="state" :value="state">
              {{ stateLabel(state) }}
            </option>
          </select>
          <span class="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[11px] text-[#68778D]">
            ⌄
          </span>
        </div>
      </div>

      <RequestsTable
        v-if="pageRows.length"
        :rows="pageRows"
        show-employee
        @select="openDetails"
      />
      <EmptyState
        v-else
        title="No requests found"
        description="Try a different tab, search term or filter. New requests you create will appear here."
      />

      <div
        v-if="pageRows.length"
        class="flex flex-wrap items-center gap-3 border-t border-[#E5EAF1] px-[22px] py-4"
      >
        <p class="text-[11px] leading-[13px] text-[#68778D]">
          Showing {{ rangeStart }}–{{ rangeEnd }} of {{ filtered.length }} requests
        </p>

        <div class="ml-auto flex items-center gap-2">
          <button
            type="button"
            class="h-10 rounded-[6px] border border-[#E5EAF1] bg-white px-3 text-[12px] font-medium text-[#172B4D] disabled:cursor-not-allowed disabled:opacity-50"
            :disabled="page === 1"
            @click="previousPage"
          >
            ‹ Previous
          </button>

          <button
            v-for="number in pageNumbers"
            :key="number"
            type="button"
            class="h-10 w-10 rounded-[6px] text-[12px]"
            :class="
              number === page
                ? 'bg-[#EFF5FF] font-semibold text-[#2563EB]'
                : 'border border-[#E5EAF1] bg-white font-medium text-[#172B4D] hover:bg-[#F8FAFC]'
            "
            @click="page = number"
          >
            {{ number }}
          </button>

          <button
            type="button"
            class="h-10 rounded-[6px] border border-[#E5EAF1] bg-white px-3 text-[12px] font-medium text-[#172B4D] disabled:cursor-not-allowed disabled:opacity-50"
            :disabled="page === pageCount"
            @click="nextPage"
          >
            Next ›
          </button>
        </div>
      </div>
    </section>

    <div class="mt-6 rounded-[7px] bg-[#F0F5FC] px-[17px] py-3.5">
      <p class="text-[12px] font-medium leading-[15px] text-[#172B4D]">
        Need to update a request?
      </p>
      <p class="mt-1.5 text-[11px] leading-[13px] text-[#68778D]">
        You can edit drafts before submitting. For an approved trip, contact your
        travel coordinator.
      </p>
    </div>

  </div>

  <RequestDetailsModal v-model:open="detailsOpen" :request="selectedRequest" />
</template>
