<script setup lang="ts">
import { computed, onMounted, onUnmounted, ref, watch } from 'vue'
import { useRoute } from 'vue-router'
import { Badge, Button, TabButtons, call } from 'frappe-ui'
import AppSelect from '../components/AppSelect.vue'
import EmptyState from '../components/EmptyState.vue'
import MobileRequestRow from '../components/MobileRequestRow.vue'
import RequestDetailsModal from '../components/RequestDetailsModal.vue'
import RequestsTable from '../components/RequestsTable.vue'
import { mobileRequestsFilterCount, mobileRequestsFilterOpen, mobileRequestsIsMyScope, mobileRequestsSearchOpen, mobileRequestsTeamVisible } from '../lib/requestsUi'
import { addDays, parseDate, toISODate, today } from '../lib/format'
import {
  ALL_STATES,
  countForTab,
  getAvailableTravelActions,
  loadTravel,
  matchesTab,
  PENDING_STATES,
  REQUEST_TABS,
  STATES,
  stateLabel,
  travelStore,
  upcomingRows,
  type TravelRequestRow,
} from '../lib/travel'

onMounted(async () => {
  await loadTravel()
  loadMyWorkflowActions()
  loadTeamVisibility()
})

onUnmounted(() => {
  mobileRequestsSearchOpen.value = false
  mobileRequestsFilterOpen.value = false
  mobileRequestsFilterCount.value = 0
  mobileRequestsIsMyScope.value = true
  mobileRequestsTeamVisible.value = true
})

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

// Mobile filter (compact popover) — multi-select status groups + optional date range.
type MobileStatusKey = 'draft' | 'pending' | 'approved' | 'rejected'
const MOBILE_STATUS_GROUPS: Array<{
  key: MobileStatusKey
  label: string
  states: string[]
}> = [
  { key: 'draft', label: 'Draft', states: [STATES.draft] },
  { key: 'pending', label: 'Pending', states: PENDING_STATES },
  { key: 'approved', label: 'Approved', states: [STATES.approved] },
  { key: 'rejected', label: 'Rejected', states: [STATES.rejected] },
]

const mobileStatuses = ref<MobileStatusKey[]>([])
const mobileDateFrom = ref('')
const mobileDateTo = ref('')
const draftMobileStatuses = ref<MobileStatusKey[]>([])
const draftMobileDateFrom = ref('')
const draftMobileDateTo = ref('')
const showMobileMoreFilters = ref(false)

watch(mobileRequestsFilterOpen, (open) => {
  if (open) {
    draftMobileStatuses.value = [...mobileStatuses.value]
    draftMobileDateFrom.value = mobileDateFrom.value
    draftMobileDateTo.value = mobileDateTo.value
    showMobileMoreFilters.value = !!(mobileDateFrom.value || mobileDateTo.value)
    mobileRequestsSearchOpen.value = false
  }
})

watch(mobileRequestsSearchOpen, (open) => {
  if (open) mobileRequestsFilterOpen.value = false
})

function toggleDraftMobileStatus(key: MobileStatusKey) {
  if (draftMobileStatuses.value.includes(key)) {
    draftMobileStatuses.value = draftMobileStatuses.value.filter((v) => v !== key)
  } else {
    draftMobileStatuses.value = [...draftMobileStatuses.value, key]
  }
}

function clearDraftMobileStatuses() {
  draftMobileStatuses.value = []
}

function resetMobileFilters() {
  draftMobileStatuses.value = []
  draftMobileDateFrom.value = ''
  draftMobileDateTo.value = ''
}

function applyMobileFilters() {
  mobileStatuses.value = [...draftMobileStatuses.value]
  mobileDateFrom.value = draftMobileDateFrom.value
  mobileDateTo.value = draftMobileDateTo.value
  mobileRequestsFilterOpen.value = false
}

const mobileActiveFilterCount = computed(() => {
  let count = mobileStatuses.value.length
  if (mobileDateFrom.value || mobileDateTo.value) count += 1
  return count
})

watch(
  mobileActiveFilterCount,
  (value) => {
    mobileRequestsFilterCount.value = value
  },
  { immediate: true },
)

const dateFilterOptions = [
  { label: 'All dates', value: 'all' },
  { label: 'Upcoming (30 days)', value: 'upcoming' },
  { label: 'This month', value: 'this-month' },
  { label: 'Last 30 days', value: 'last-30' },
  { label: 'This year', value: 'this-year' },
]

const statusFilterOptions = [
  { label: 'All statuses', value: 'all' },
  ...ALL_STATES.map((state) => ({ label: stateLabel(state), value: state })),
]
const scopeTab = ref<'my' | 'team'>(
  queryText('scope') === 'team' ? 'team' : 'my',
)

watch(
  scopeTab,
  (value) => {
    mobileRequestsIsMyScope.value = value === 'my'
  },
  { immediate: true },
)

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

// Users with no team-approval role/relation have no use for the Team tab,
// so it is hidden entirely for them (only My Request remains).
const scopeOptions = computed(() =>
  mobileRequestsTeamVisible.value
    ? [
        { value: 'my', label: 'My Request' },
        { value: 'team', label: 'Team Request' },
      ]
    : [{ value: 'my', label: 'My Request' }],
)

watch(mobileRequestsTeamVisible, (visible) => {
  if (!visible && scopeTab.value === 'team') scopeTab.value = 'my'
})

function isOwnRow(row: TravelRequestRow): boolean {
  const empId = travelStore.employee?.name
  const userId = travelStore.user
  return empId ? row.employee === empId : row.owner === userId
}

// Requests I have already actioned (approved/rejected at my stage), from
// completed Workflow Action records. These stay visible in Team Request as
// history even after the request moves to the next approver.
const actionedByMe = ref<Set<string>>(new Set())

async function loadMyWorkflowActions() {
  if (!travelStore.user) return
  // Backend helper: a direct get_list on Workflow Action hides Completed
  // records from non-admin users, so history must come from the server.
  const names = await call<string[]>(
    'sahayog.travel.travel_request.get_my_actioned_travel_requests',
  ).catch(() => [])
  actionedByMe.value = new Set(names || [])
}

async function loadTeamVisibility() {
  const visible = await call<boolean>(
    'sahayog.travel.travel_request.has_team_request_access',
  ).catch(() => true)
  mobileRequestsTeamVisible.value = visible !== false
}

// Pending-with-me means the current workflow stage matches my role/relation:
// reporting manager (or HR fallback) at manager stage, Accounts Manager at
// F&A stage, Travel Policy Approver at COO stage. Reuses the same action
// logic as the review screen, so list visibility matches what I can act on.
function isPendingWithMe(row: TravelRequestRow): boolean {
  return (
    getAvailableTravelActions(
      row,
      travelStore.user,
      travelStore.employee?.name || '',
      travelStore.roles,
    ).length > 0
  )
}

function matchesTeamScope(row: TravelRequestRow): boolean {
  if (isOwnRow(row)) return false
  return isPendingWithMe(row) || actionedByMe.value.has(row.name)
}

function matchesMobileDateRange(row: TravelRequestRow): boolean {
  if (!mobileDateFrom.value && !mobileDateTo.value) return true
  const departure = parseDate(row.departure_date)
  if (!departure) return false
  const depISO = toISODate(departure)
  if (mobileDateFrom.value && depISO < mobileDateFrom.value) return false
  if (mobileDateTo.value && depISO > mobileDateTo.value) return false
  return true
}

function matchesMobileSearch(row: TravelRequestRow): boolean {
  const query = search.value.trim().toLowerCase()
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
}

const mobileBaseRows = computed(() =>
  rows.value
    .filter((row) =>
      scopeTab.value === 'my' ? isOwnRow(row) : matchesTeamScope(row),
    )
    .filter(matchesMobileSearch)
    .filter(matchesMobileDateRange),
)

const mobileStatusCounts = computed(() => {
  const counts: Record<string, number> = { all: mobileBaseRows.value.length }
  for (const group of MOBILE_STATUS_GROUPS) {
    counts[group.key] = mobileBaseRows.value.filter((row) =>
      group.states.includes(row.workflow_state || ''),
    ).length
  }
  return counts
})

const mobileFilteredRows = computed(() => {
  if (!mobileStatuses.value.length) return mobileBaseRows.value
  const allowed = new Set(
    MOBILE_STATUS_GROUPS.filter((g) => mobileStatuses.value.includes(g.key)).flatMap(
      (g) => g.states,
    ),
  )
  return mobileBaseRows.value.filter((row) => allowed.has(row.workflow_state || ''))
})

const teamPendingCount = computed(
  () =>
    rows.value.filter((row) => !isOwnRow(row) && isPendingWithMe(row)).length,
)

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
    <div class="scope-tabs px-5 pt-1">
      <TabButtons v-model="scopeTab" fluid size="md" :options="scopeOptions" />
    </div>

    <!-- Search (toggled from header icon) -->
    <div v-if="mobileRequestsSearchOpen" class="px-5 pt-3">
      <div class="relative">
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
          class="h-10 w-full rounded-4 bg-surface-gray-2 pl-9 pr-9 text-base text-ink-gray-8 placeholder:text-ink-gray-4 focus:bg-surface-base focus:outline-none focus:ring-2 focus:ring-outline-gray-3"
        />
        <button
          v-if="search"
          type="button"
          class="absolute right-2 top-1/2 flex h-7 w-7 -translate-y-1/2 items-center justify-center rounded text-ink-gray-5 active:bg-surface-gray-3"
          aria-label="Clear search"
          @click="search = ''"
        >
          <svg viewBox="0 0 20 20" class="size-4" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round">
            <path d="m5 5 10 10M15 5 5 15" />
          </svg>
        </button>
      </div>
    </div>

    <!-- Filter popover (toggled from header icon) -->
    <div v-if="mobileRequestsFilterOpen" class="px-5 pt-3">
      <div
        class="rounded-xl border border-[#E5E7EB] bg-white p-4 shadow-sm"
        style="font-family: Inter, ui-sans-serif, system-ui, -apple-system, sans-serif;"
      >
        <div class="flex items-center justify-between gap-3">
          <div>
            <p class="text-[13px] font-semibold text-[#111827]">Filters</p>
            <p class="mt-0.5 text-[11px] text-[#6B7280]">Refine your request list</p>
          </div>
          <button
            type="button"
            class="text-[12px] font-medium text-[#6B7280] active:text-[#111827]"
            @click="resetMobileFilters"
          >
            Reset
          </button>
        </div>

        <div class="mt-4">
          <p class="text-[11px] font-semibold uppercase tracking-[0.04em] text-[#6B7280]">
            Status
          </p>
          <div class="mt-2 flex flex-wrap gap-2">
            <button
              type="button"
              class="inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-[12px] font-medium transition"
              :class="
                draftMobileStatuses.length === 0
                  ? 'border-[#1D4ED8] bg-[#EFF6FF] text-[#1D4ED8]'
                  : 'border-[#E5E7EB] bg-[#F3F4F6] text-[#374151]'
              "
              @click="clearDraftMobileStatuses"
            >
              <span>All</span>
              <span
                class="rounded-full px-1.5 py-0.5 text-[10px] leading-none"
                :class="
                  draftMobileStatuses.length === 0
                    ? 'bg-[#DBEAFE] text-[#1D4ED8]'
                    : 'bg-white text-[#6B7280]'
                "
              >
                {{ mobileStatusCounts.all ?? 0 }}
              </span>
            </button>

            <button
              v-for="group in MOBILE_STATUS_GROUPS"
              :key="group.key"
              type="button"
              class="inline-flex items-center gap-1.5 rounded-full border px-3 py-1.5 text-[12px] font-medium transition"
              :class="
                draftMobileStatuses.includes(group.key)
                  ? 'border-[#1D4ED8] bg-[#EFF6FF] text-[#1D4ED8]'
                  : 'border-[#E5E7EB] bg-[#F3F4F6] text-[#374151]'
              "
              @click="toggleDraftMobileStatus(group.key)"
            >
              <span>{{ group.label }}</span>
              <span
                class="rounded-full px-1.5 py-0.5 text-[10px] leading-none"
                :class="
                  draftMobileStatuses.includes(group.key)
                    ? 'bg-[#DBEAFE] text-[#1D4ED8]'
                    : 'bg-white text-[#6B7280]'
                "
              >
                {{ mobileStatusCounts[group.key] ?? 0 }}
              </span>
            </button>
          </div>
        </div>

        <div class="mt-4 border-t border-[#E5E7EB] pt-3">
          <button
            type="button"
            class="flex w-full items-center justify-between gap-2 text-left"
            @click="showMobileMoreFilters = !showMobileMoreFilters"
          >
            <span class="text-[12px] font-medium text-[#374151]">More filters</span>
            <span class="flex items-center gap-2">
              <span
                v-if="draftMobileDateFrom || draftMobileDateTo"
                class="rounded-full bg-[#EFF6FF] px-2 py-0.5 text-[10px] font-medium text-[#1D4ED8]"
              >
                Date range
              </span>
              <svg
                viewBox="0 0 16 16"
                class="h-4 w-4 text-[#6B7280] transition-transform"
                :class="showMobileMoreFilters ? 'rotate-180' : ''"
                fill="none"
                stroke="currentColor"
                stroke-width="1.6"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path d="m4 6 4 4 4-4" />
              </svg>
            </span>
          </button>

          <div v-if="showMobileMoreFilters" class="mt-3 grid grid-cols-2 gap-3">
            <label class="block">
              <span class="text-[11px] font-medium text-[#6B7280]">From</span>
              <input
                v-model="draftMobileDateFrom"
                type="date"
                class="mt-1 h-10 w-full rounded-lg border border-[#E5E7EB] bg-[#F3F4F6] px-3 text-[12px] text-[#111827] outline-none focus:border-[#1D4ED8] focus:bg-white"
              />
            </label>
            <label class="block">
              <span class="text-[11px] font-medium text-[#6B7280]">To</span>
              <input
                v-model="draftMobileDateTo"
                type="date"
                :min="draftMobileDateFrom || undefined"
                class="mt-1 h-10 w-full rounded-lg border border-[#E5E7EB] bg-[#F3F4F6] px-3 text-[12px] text-[#111827] outline-none focus:border-[#1D4ED8] focus:bg-white"
              />
            </label>
          </div>
        </div>

        <div class="mt-4 flex items-center gap-2">
          <button
            type="button"
            class="inline-flex h-10 flex-1 items-center justify-center rounded-lg border border-[#E5E7EB] bg-white px-4 text-[13px] font-medium text-[#374151] active:bg-[#F3F4F6]"
            @click="mobileRequestsFilterOpen = false"
          >
            Cancel
          </button>
          <button
            type="button"
            class="inline-flex h-10 flex-1 items-center justify-center rounded-lg bg-[#1D4ED8] px-4 text-[13px] font-semibold text-white active:bg-[#1E40AF]"
            @click="applyMobileFilters"
          >
            Apply
          </button>
        </div>
      </div>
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
      </div>
    </div>

    <!-- Request rows -->
    <div v-if="mobileFilteredRows.length" class="mt-1">
      <MobileRequestRow
        v-for="row in mobileFilteredRows"
        :key="row.name"
        :row="row"
        :show-employee="scopeTab === 'team'"
        @select="openDetails"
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
  </div>

  <!-- Desktop / Tablet: redesigned requests workspace -->
  <div class="mx-auto hidden w-full max-w-[1280px] px-4 pb-10 pt-6 md:block sm:px-6 lg:px-8">
    <section
      class="overflow-hidden rounded-[16px] border border-[#E6E6E6] bg-white shadow-[0_2px_8px_rgba(0,0,0,0.035)]"
    >
      <!-- Status tabs -->
      <div class="scrollbar-hide overflow-x-auto border-b border-[#E6E6E6]">
        <div class="flex min-w-max items-center gap-7 px-6">
          <button
            v-for="tab in REQUEST_TABS"
            :key="tab.key"
            type="button"
            class="relative flex items-center gap-2 pb-3.5 pt-4 text-[13px] leading-[17px] transition-colors"
            :class="
              activeTab === tab.key
                ? 'font-semibold text-[#171717]'
                : 'font-medium text-[#737373] hover:text-[#171717]'
            "
            @click="activeTab = tab.key"
          >
            {{ tab.label }}
            <span
              class="inline-flex h-[20px] min-w-[24px] items-center justify-center rounded-full px-1.5 text-[10.5px] font-semibold leading-none"
              :class="
                activeTab === tab.key
                  ? 'bg-[#F2F2F2] text-[#262626]'
                  : 'bg-[#F3F3F3] text-[#737373]'
              "
            >
              {{ tabCounts[tab.key] || 0 }}
            </span>
            <span
              v-if="activeTab === tab.key"
              class="absolute inset-x-0 -bottom-px h-[3px] rounded-t-full bg-[#262626]"
            />
          </button>
        </div>
      </div>

      <!-- Search and filters -->
      <div class="flex flex-wrap items-center gap-2.5 border-b border-[#E6E6E6] bg-[#FBFBFB] px-6 py-4">
        <div class="relative w-full sm:w-[360px]">
          <svg
            viewBox="0 0 18 18"
            class="pointer-events-none absolute left-3 top-1/2 h-[17px] w-[17px] -translate-y-1/2 text-[#9A9A9A]"
            fill="none"
            stroke="currentColor"
            stroke-width="1.5"
            stroke-linecap="round"
            aria-hidden="true"
          >
            <circle cx="8" cy="8" r="5.2" />
            <path d="m12 12 3.4 3.4" />
          </svg>
          <input
            v-model="search"
            type="search"
            placeholder="Search by request ID, employee or route"
            class="h-10 w-full rounded-[10px] border border-[#E6E6E6] bg-white pl-9 pr-3 text-[12px] leading-[16px] text-[#171717] placeholder:text-[#9A9A9A] transition focus:border-[#A3A3A3] focus:outline-none focus:ring-[3px] focus:ring-[#262626]/12"
          />
        </div>

        <div class="w-[calc(50%-6px)] sm:ml-auto sm:w-[168px]">
          <AppSelect
            v-model="dateFilter"
            :options="dateFilterOptions"
            placeholder="All dates"
          />
        </div>

        <div class="w-[calc(50%-6px)] sm:w-[168px]">
          <AppSelect
            v-model="statusFilter"
            :options="statusFilterOptions"
            placeholder="All statuses"
          />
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
        redesigned
        title="No requests found"
        description="Try a different tab, search term or filter. New requests you create will appear here."
      />

      <div
        v-if="pageRows.length"
        class="flex flex-wrap items-center gap-3 border-t border-[#E6E6E6] bg-[#FBFBFB] px-6 py-3.5"
      >
        <p class="text-[11.5px] leading-[15px] text-[#737373]">
          Showing <span class="font-semibold text-[#171717]">{{ rangeStart }}–{{ rangeEnd }}</span>
          of {{ filtered.length }} requests
        </p>

        <div class="ml-auto flex items-center gap-1.5">
          <button
            type="button"
            class="inline-flex h-9 items-center rounded-[9px] border border-[#E6E6E6] bg-white px-3 text-[10.5px] font-semibold text-[#171717] transition hover:bg-[#FAFAFA] disabled:cursor-not-allowed disabled:opacity-40"
            :disabled="page === 1"
            @click="previousPage"
          >
            ‹ Previous
          </button>

          <button
            v-for="number in pageNumbers"
            :key="number"
            type="button"
            class="h-9 min-w-9 rounded-[9px] px-2 text-[11.5px] transition"
            :class="
              number === page
                ? 'bg-[#262626] font-semibold text-white'
                : 'border border-[#E6E6E6] bg-white font-medium text-[#404040] hover:bg-[#FAFAFA]'
            "
            @click="page = number"
          >
            {{ number }}
          </button>

          <button
            type="button"
            class="inline-flex h-9 items-center rounded-[9px] border border-[#E6E6E6] bg-white px-3 text-[10.5px] font-semibold text-[#171717] transition hover:bg-[#FAFAFA] disabled:cursor-not-allowed disabled:opacity-40"
            :disabled="page === pageCount"
            @click="nextPage"
          >
            Next ›
          </button>
        </div>
      </div>
    </section>

    <div
      class="mt-5 flex items-start gap-3 rounded-[14px] border border-[#E6E6E6] bg-[#F7F7F7] px-4 py-3.5"
    >
      <span
        class="mt-0.5 flex h-7 w-7 shrink-0 items-center justify-center rounded-[8px] bg-white text-[#262626]"
      >
        <svg
          viewBox="0 0 20 20"
          class="h-4 w-4"
          fill="none"
          stroke="currentColor"
          stroke-width="1.6"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
        >
          <circle cx="10" cy="10" r="7.2" />
          <path d="M10 6.2v4.2M10 13.5v.2" />
        </svg>
      </span>
      <div class="min-w-0">
        <p class="text-[12px] font-semibold leading-[16px] text-[#171717]">
          Need to update a request?
        </p>
        <p class="mt-0.5 text-[11px] leading-[16px] text-[#737373]">
          You can edit drafts before submitting. For an approved trip, contact your
          travel coordinator.
        </p>
      </div>
    </div>
  </div>

  <RequestDetailsModal v-model:open="detailsOpen" :request="selectedRequest" />
</template>
