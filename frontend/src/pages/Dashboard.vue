<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Button } from 'frappe-ui'
import KpiCard from '../components/KpiCard.vue'
import RequestDetailsModal from '../components/RequestDetailsModal.vue'
import RequestsTable from '../components/RequestsTable.vue'
import StatusBadge from '../components/StatusBadge.vue'
import {
  diffDays,
  formatDateLong,
  formatDayPadded,
  formatMonthShort,
  formatRange,
  firstName,
  parseDate,
  toISODate,
  today,
  toTitleCase,
  tripDays,
} from '../lib/format'
import {
  formatRouteChain,
  getAvailableTravelActions,
  loadTravel,
  PENDING_STATES,
  STATES,
  travelStore,
  upcomingRows,
  type TravelRequestRow,
} from '../lib/travel'

onMounted(() => loadTravel())

const rows = computed(() => travelStore.requests)
const todayDate = today()

const pendingCount = computed(
  () =>
    rows.value.filter((row) =>
      PENDING_STATES.includes(row.workflow_state || ''),
    ).length,
)
const approvedCount = computed(
  () => rows.value.filter((row) => row.workflow_state === STATES.approved).length,
)
const upcomingIn30 = computed(() =>
  upcomingRows(rows.value, toISODate(todayDate), 30),
)
const upcomingPreview = computed(() =>
  upcomingRows(rows.value, toISODate(todayDate), 365).slice(0, 5),
)
const nextTrip = computed(() => upcomingPreview.value[0] || null)
const recentRows = computed(() => rows.value.slice(0, 5))
const mobileRecentRows = computed(() => rows.value.slice(0, 3))
// Requests currently awaiting this user's action (manager/F&A/COO stage).
// Only pending-approval states; excludes own rejected requests where the only
// available action is "Resubmit".
const pendingFromYou = computed(() =>
  rows.value.filter(
    (row) =>
      PENDING_STATES.includes(row.workflow_state || '') &&
      getAvailableTravelActions(
        row,
        travelStore.user,
        travelStore.employee?.name || '',
        travelStore.roles,
      ).length > 0,
  ),
)

const greetingName = computed(() => firstName(travelStore.employee?.employee_name))
const longDate = formatDateLong(todayDate)
const totalLabel = computed(() => String(rows.value.length).padStart(2, '0'))

// --- Desktop dashboard helpers -------------------------------------------
const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
})
const displayName = computed(() =>
  travelStore.employee?.employee_name
    ? firstName(travelStore.employee.employee_name)
    : '',
)
const greetingTitle = computed(() =>
  displayName.value ? `${greeting.value}, ${displayName.value}` : greeting.value,
)
const headerSummary = computed(() => {
  const parts: string[] = []
  const approvals = pendingFromYou.value.length
  if (approvals) {
    parts.push(
      `${approvals} request${approvals === 1 ? '' : 's'} waiting for your review`,
    )
  }
  if (pendingCount.value) {
    parts.push(`${pendingCount.value} awaiting approval`)
  }
  if (upcomingIn30.value.length) {
    parts.push(
      `${upcomingIn30.value.length} trip${upcomingIn30.value.length === 1 ? '' : 's'} in the next 30 days`,
    )
  }
  return parts.length
    ? parts.join(' · ')
    : 'Here is an overview of your travel requests and upcoming trips.'
})
const upcomingTrips = computed(() => upcomingPreview.value.slice(0, 3))
const additionalUpcoming = computed(() => upcomingTrips.value.slice(1))

const quickActions = [
  {
    key: 'new',
    label: 'New request',
    description: 'Plan a business trip',
    to: '/requests/new',
  },
  {
    key: 'calendar',
    label: 'Calendar',
    description: 'View team travel',
    to: '/calendar',
  },
  {
    key: 'requests',
    label: 'My requests',
    description: 'Track every request',
    to: '/requests',
  },
  {
    key: 'profile',
    label: 'Profile',
    description: 'Employee details',
    to: '/profile',
  },
]

function initials(name?: string | null): string {
  const parts = (name || '').trim().split(/\s+/).filter(Boolean)
  if (!parts.length) return '?'
  if (parts.length === 1) return parts[0].slice(0, 2).toUpperCase()
  return (parts[0][0] + parts[parts.length - 1][0]).toUpperCase()
}

function tripCountdown(row: TravelRequestRow): string {
  const start = parseDate(row.departure_date)
  if (!start) return ''
  const days = diffDays(todayDate, start)
  if (days < 0) return ''
  if (days === 0) return 'Today'
  if (days === 1) return 'Tomorrow'
  return `In ${days} days`
}

function recentDate(row: TravelRequestRow): Date | null {
  return parseDate(row.departure_date || row.creation)
}

const detailsOpen = ref(false)
const selectedRequest = ref<TravelRequestRow | null>(null)

const mobileQuickLinks = computed(() => [
  {
    key: 'all',
    title: 'My Travel Requests',
    to: '/requests',
    icon: 'list',
    count: rows.value.length,
  },
  {
    key: 'pending',
    title: 'Pending Approval',
    to: '/requests?tab=pending',
    icon: 'clock',
    count: pendingCount.value,
  },
  {
    key: 'upcoming',
    title: 'Upcoming Trips',
    to: '/requests?date=upcoming',
    icon: 'plane',
    count: upcomingIn30.value.length,
  },
])

function openDetails(row: TravelRequestRow) {
  selectedRequest.value = row
  detailsOpen.value = true
}

function departureDate(row: TravelRequestRow): Date | null {
  return parseDate(row.departure_date)
}
</script>

<template>
  <!-- Mobile: Figma Teal/Mint + Frappe HR Home layout -->
  <div class="flex flex-col gap-6 bg-white px-5 pb-6 pt-2 md:hidden">
    <!-- Greeting & primary action -->
    <section
      class="flex w-full items-center justify-between gap-3 rounded-[16px] border border-[#E5ECEA] bg-white px-4 py-4"
    >
      <div class="min-w-0">
        <h2 class="truncate text-[18px] font-semibold text-[#1D2C2C]">
          Hey, {{ greetingName || 'there' }} 👋
        </h2>
        <p class="mt-1 text-[13px] font-medium text-[#6C7B7B]">
          {{ pendingCount }} pending · {{ upcomingIn30.length }} upcoming
        </p>
      </div>

      <RouterLink
        to="/requests/new"
        class="flex h-11 shrink-0 items-center gap-1.5 rounded-[10px] bg-[#1D2C2C] px-3.5 text-[13px] font-semibold text-white transition active:scale-[0.98]"
        aria-label="New Request"
      >
        <svg
          viewBox="0 0 20 20"
          class="h-4 w-4"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
        >
          <path d="M10 4.5v11M4.5 10h11" />
        </svg>
        <span>New</span>
      </RouterLink>
    </section>

    <!-- Quick Links Grouped List -->
    <section class="flex w-full flex-col gap-2.5">
      <h2 class="text-[16px] font-semibold text-[#1D2C2C]">
        Quick Links
      </h2>
      <div class="flex flex-col divide-y divide-[#E5ECEA] overflow-hidden rounded-[16px] border border-[#E5ECEA] bg-white">
        <RouterLink
          v-for="link in mobileQuickLinks"
          :key="link.key"
          :to="link.to"
          class="flex items-center justify-between p-4 transition active:bg-surface-gray-2"
        >
          <div class="flex items-center gap-3">
            <svg
              v-if="link.icon === 'list'"
              viewBox="0 0 20 20"
              class="h-5 w-5 text-ink-gray-6"
              fill="none"
              stroke="currentColor"
              stroke-width="1.7"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M5 2.8h10a1 1 0 0 1 1 1v12.4a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V3.8a1 1 0 0 1 1-1Z" />
              <path d="M7.2 7h5.6M7.2 10h5.6M7.2 13h3.4" />
            </svg>
            <svg
              v-else-if="link.icon === 'clock'"
              viewBox="0 0 20 20"
              class="h-5 w-5 text-ink-gray-6"
              fill="none"
              stroke="currentColor"
              stroke-width="1.7"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <circle cx="10" cy="10" r="7.2" />
              <path d="M10 6v4l2.6 1.6" />
            </svg>
            <svg
              v-else-if="link.icon === 'plane'"
              viewBox="0 0 20 20"
              class="h-5 w-5 text-ink-gray-6"
              fill="none"
              stroke="currentColor"
              stroke-width="1.7"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M17.2 2.8 9.6 10.4" />
              <path d="m17.2 2.8-4.8 14.4-2.8-6.4-6.4-2.8 14-5.2Z" />
            </svg>
            <svg
              v-else
              viewBox="0 0 20 20"
              class="h-5 w-5 text-ink-gray-6"
              fill="none"
              stroke="currentColor"
              stroke-width="1.7"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <rect x="3" y="4.2" width="14" height="12.8" rx="1.6" />
              <path d="M3 8.2h14M6.8 2.5v3.2M13.2 2.5v3.2" />
            </svg>
            <span class="text-[15px] font-medium text-[#1D2C2C]">
              {{ link.title }}
            </span>
          </div>

          <div class="flex items-center gap-2">
            <span
              v-if="link.count !== null"
              class="rounded-full bg-surface-gray-2 px-2.5 py-0.5 text-[11px] font-semibold text-ink-gray-7"
            >
              {{ link.count }}
            </span>
            <svg
              viewBox="0 0 20 20"
              class="h-4 w-4 text-[#6C7B7B]"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="m7.5 5 5 5-5 5" />
            </svg>
          </div>
        </RouterLink>
      </div>
    </section>

    <!-- Pending from you (only when there are requests awaiting this user's action) -->
    <section v-if="pendingFromYou.length" class="w-full">
      <div class="flex items-baseline justify-between gap-3">
        <h2 class="text-[16px] font-semibold text-[#1D2C2C]">Pending From You</h2>
        <span
          class="shrink-0 rounded-full bg-surface-gray-2 px-2 py-0.5 text-[11px] font-semibold text-ink-gray-7"
        >
          {{ pendingFromYou.length }}
        </span>
      </div>

      <div
        class="mt-2.5 flex flex-col divide-y divide-[#E5ECEA] overflow-hidden rounded-[16px] border border-[#E5ECEA] bg-white"
      >
        <button
          v-for="row in pendingFromYou"
          :key="row.name"
          type="button"
          class="flex w-full items-center gap-3 px-4 py-3 text-left transition active:bg-surface-gray-2"
          :aria-label="`Review ${row.employee_name || row.name}`"
          @click="openDetails(row)"
        >
          <span class="min-w-0 flex-1">
            <span class="block truncate text-[14px] font-semibold leading-[18px] text-[#1D2C2C]">
              {{ toTitleCase(row.employee_name) || row.name }}
            </span>
            <span class="mt-0.5 block truncate text-[12px] leading-[16px] text-[#6C7B7B]">
              {{ formatRouteChain(row) }} · {{ formatRange(row.departure_date, row.return_date) }}
            </span>
          </span>
          <span class="flex shrink-0 items-center gap-1.5">
            <StatusBadge :state="row.workflow_state" class="shrink-0" />
            <svg
              viewBox="0 0 20 20"
              class="h-4 w-4 text-[#6C7B7B]"
              fill="none"
              stroke="currentColor"
              stroke-width="1.8"
              stroke-linecap="round"
              stroke-linejoin="round"
              aria-hidden="true"
            >
              <path d="m7.5 5 5 5-5 5" />
            </svg>
          </span>
        </button>
      </div>
    </section>

    <!-- Recent requests -->
    <section class="w-full">
      <div class="flex items-baseline justify-between gap-3">
        <h2 class="text-[16px] font-semibold text-[#1D2C2C]">Recent Requests</h2>
        <RouterLink
          v-if="mobileRecentRows.length"
          to="/requests"
          class="shrink-0 text-[13px] font-semibold text-ink-gray-7"
        >
          View all →
        </RouterLink>
      </div>

      <div
        v-if="mobileRecentRows.length"
        class="mt-2.5 flex flex-col divide-y divide-[#E5ECEA] overflow-hidden rounded-[16px] border border-[#E5ECEA] bg-white"
      >
        <button
          v-for="row in mobileRecentRows"
          :key="row.name"
          type="button"
          class="flex w-full items-center gap-3 px-4 py-3 text-left transition active:bg-surface-gray-2"
          :aria-label="`View details for ${row.name}`"
          @click="openDetails(row)"
        >
          <span class="min-w-0 flex-1">
            <span class="block truncate text-[14px] font-semibold leading-[18px] text-[#1D2C2C]">
              {{ formatRouteChain(row) }}
            </span>
            <span class="mt-0.5 block truncate text-[12px] leading-[16px] text-[#6C7B7B]">
              {{ formatRange(row.departure_date, row.return_date) }}
            </span>
          </span>
          <StatusBadge :state="row.workflow_state" class="shrink-0" />
        </button>
      </div>

      <div
        v-else
        class="mt-2.5 rounded-[16px] border border-[#E5ECEA] bg-white p-4 text-[13px] font-medium text-[#6C7B7B]"
      >
        No travel requests yet.
        <RouterLink to="/requests/new" class="font-semibold text-ink-gray-8">
          Create one →
        </RouterLink>
      </div>
    </section>
  </div>

  <!-- Desktop / Tablet: redesigned workspace dashboard -->
  <div class="mx-auto hidden w-full max-w-[1280px] px-4 pb-10 pt-6 md:block sm:px-6 lg:px-8">
    <!-- KPI overview -->
    <div class="grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
      <KpiCard
        label="Total requests"
        :value="rows.length"
        :hint="`Requests created in ${todayDate.getFullYear()}`"
        icon="requests"
        tone="teal"
        to="/requests"
      />
      <KpiCard
        label="Pending approval"
        :value="pendingCount"
        :hint="pendingCount ? 'Waiting for manager / F&A' : 'Nothing awaiting approval'"
        icon="pending"
        :tone="pendingCount ? 'amber' : 'slate'"
        to="/requests?tab=pending"
      />
      <KpiCard
        label="Approved"
        :value="approvedCount"
        hint="Ready for business travel"
        icon="approved"
        tone="green"
        to="/requests?tab=approved"
      />
      <KpiCard
        label="Upcoming trips"
        :value="upcomingIn30.length"
        hint="Departing in the next 30 days"
        icon="upcoming"
        tone="teal"
        to="/requests?date=upcoming"
      />
    </div>

    <!-- Main workspace: trips + approvals on the left/right, recent requests below -->
    <div class="mt-5 grid grid-cols-1 items-start gap-5 lg:grid-cols-3">
      <div class="flex min-w-0 flex-col gap-5 lg:col-span-2">
        <!-- Upcoming travel -->
        <section
          class="overflow-hidden rounded-[16px] border border-[#E6E6E6] bg-white shadow-[0_2px_8px_rgba(0,0,0,0.035)]"
        >
          <div class="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
            <div class="min-w-0">
              <h2 class="text-[15px] font-semibold leading-[19px] text-[#171717]">
                Upcoming travel
              </h2>
              <p class="mt-0.5 text-[11px] leading-[15px] text-[#737373]">
                Your next business trips at a glance
              </p>
            </div>
            <RouterLink
              to="/calendar"
              class="inline-flex items-center gap-1 text-[11px] font-semibold leading-[15px] text-[#262626] hover:underline"
            >
              Open calendar
              <span aria-hidden="true">→</span>
            </RouterLink>
          </div>
          <div class="h-px bg-[#E6E6E6]" />

          <div v-if="nextTrip" class="p-5">
            <!-- Next trip hero -->
            <button
              type="button"
              class="group relative block w-full overflow-hidden rounded-[14px] bg-gradient-to-br from-[#262626] via-[#333333] to-[#262626] p-5 text-left text-white shadow-[0_8px_22px_rgba(0,0,0,0.18)] transition hover:brightness-105 focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#A3A3A3] focus-visible:ring-offset-2"
              @click="openDetails(nextTrip)"
            >
              <span
                class="pointer-events-none absolute -right-10 -top-12 h-36 w-36 rounded-full bg-white/[0.06]"
                aria-hidden="true"
              />
              <span
                class="pointer-events-none absolute -bottom-16 right-16 h-32 w-32 rounded-full bg-white/[0.04]"
                aria-hidden="true"
              />

              <span class="relative flex flex-wrap items-center gap-2">
                <span
                  class="inline-flex items-center gap-1.5 rounded-full bg-white/15 px-2.5 py-1 text-[10px] font-semibold uppercase tracking-[0.06em] text-white"
                >
                  <span class="h-1.5 w-1.5 rounded-full bg-[#D4D4D4]" aria-hidden="true" />
                  Next trip
                </span>
                <span
                  v-if="tripCountdown(nextTrip)"
                  class="rounded-full bg-white/10 px-2.5 py-1 text-[10px] font-medium text-[#E5E5E5]"
                >
                  {{ tripCountdown(nextTrip) }}
                </span>
                <StatusBadge :state="nextTrip.workflow_state" class="ml-auto" pill />
              </span>

              <span class="relative mt-4 block">
                <span class="block truncate text-[21px] font-semibold leading-[27px] tracking-[-0.01em] text-white">
                  {{ formatRouteChain(nextTrip) }}
                </span>
                <span class="mt-1.5 block truncate text-[12px] leading-[17px] text-[#D4D4D4]">
                  {{ nextTrip.purpose_of_travel || 'Business travel' }} ·
                  {{ formatRange(nextTrip.departure_date, nextTrip.return_date) }} ·
                  {{ tripDays(nextTrip.departure_date, nextTrip.return_date) }}
                  {{ tripDays(nextTrip.departure_date, nextTrip.return_date) === 1 ? 'day' : 'days' }}
                </span>
              </span>

              <span class="relative mt-4 flex items-center justify-between gap-3">
                <span class="truncate text-[11px] font-medium text-[#E5E5E5]">
                  {{ toTitleCase(nextTrip.employee_name) || nextTrip.name }}
                </span>
                <span
                  class="inline-flex shrink-0 items-center gap-1 rounded-[8px] bg-white/[0.12] px-2.5 py-1.5 text-[11px] font-semibold text-white transition group-hover:bg-white/20"
                >
                  View trip details
                  <span aria-hidden="true">→</span>
                </span>
              </span>
            </button>

            <!-- More upcoming trips -->
            <ul
              v-if="additionalUpcoming.length"
              class="mt-3 divide-y divide-[#E6E6E6] overflow-hidden rounded-[12px] border border-[#E6E6E6]"
            >
              <li v-for="trip in additionalUpcoming" :key="trip.name">
                <button
                  type="button"
                  class="flex w-full items-center gap-3 px-3.5 py-3 text-left transition hover:bg-[#F5F5F5]"
                  :aria-label="`View details for ${trip.name}`"
                  @click="openDetails(trip)"
                >
                  <span
                    v-if="departureDate(trip)"
                    class="flex w-[42px] shrink-0 flex-col items-center rounded-[9px] bg-[#F2F2F2] py-1.5"
                  >
                    <span class="text-[16px] font-semibold leading-[18px] text-[#1F1F1F]">
                      {{ formatDayPadded(departureDate(trip) as Date) }}
                    </span>
                    <span class="text-[9px] font-semibold leading-[11px] tracking-[0.04em] text-[#262626]">
                      {{ formatMonthShort(departureDate(trip) as Date) }}
                    </span>
                  </span>

                  <span class="min-w-0 flex-1">
                    <span class="block truncate text-[12px] font-semibold leading-[16px] text-[#171717]">
                      {{ formatRouteChain(trip) }}
                    </span>
                    <span class="mt-0.5 block truncate text-[11px] leading-[15px] text-[#737373]">
                      {{ trip.purpose_of_travel || 'Business travel' }} ·
                      {{ formatRange(trip.departure_date, trip.return_date) }}
                    </span>
                  </span>

                  <span class="flex shrink-0 items-center gap-2">
                    <StatusBadge :state="trip.workflow_state" pill />
                    <svg
                      viewBox="0 0 20 20"
                      class="h-4 w-4 text-[#8FA0A0]"
                      fill="none"
                      stroke="currentColor"
                      stroke-width="1.8"
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      aria-hidden="true"
                    >
                      <path d="m7.5 5 5 5-5 5" />
                    </svg>
                  </span>
                </button>
              </li>
            </ul>

            <div
              v-if="upcomingPreview.length > upcomingTrips.length"
              class="mt-3 flex justify-end"
            >
              <RouterLink
                to="/requests?date=upcoming"
                class="inline-flex items-center gap-1 text-[11px] font-semibold text-[#262626] hover:underline"
              >
                View all {{ upcomingPreview.length }} upcoming trips
                <span aria-hidden="true">→</span>
              </RouterLink>
            </div>
          </div>

          <div v-else class="p-5">
            <div
              class="flex flex-wrap items-center gap-4 rounded-[14px] border border-dashed border-[#D4D4D4] bg-[#F5F5F5] px-5 py-5"
            >
              <span
                class="flex h-11 w-11 shrink-0 items-center justify-center rounded-full bg-white text-[#262626] shadow-[0_1px_3px_rgba(0,0,0,0.08)]"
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
                  <path d="M21 3 10.5 13.5" />
                  <path d="m21 3-5.5 18-4-8-8-4L21 3Z" />
                </svg>
              </span>
              <div class="min-w-0 flex-1">
                <p class="text-[13px] font-semibold leading-[18px] text-[#171717]">
                  No upcoming trips yet
                </p>
                <p class="mt-0.5 text-[11px] leading-[16px] text-[#737373]">
                  Create a request with a future departure date and it will show up here.
                </p>
              </div>
              <RouterLink
                to="/requests/new"
                class="inline-flex h-9 shrink-0 items-center rounded-[9px] border border-[#D4D4D4] bg-white px-3.5 text-[11px] font-semibold text-[#262626] transition hover:border-[#A3A3A3] hover:bg-[#F5F5F5]"
              >
                Plan a trip
              </RouterLink>
            </div>
          </div>
        </section>

        <!-- Recent travel requests -->
        <section
          class="overflow-hidden rounded-[16px] border border-[#E6E6E6] bg-white shadow-[0_2px_8px_rgba(0,0,0,0.035)]"
        >
          <div class="flex flex-wrap items-center justify-between gap-3 px-5 py-4">
            <div class="min-w-0">
              <h2 class="text-[15px] font-semibold leading-[19px] text-[#171717]">
                Recent travel requests
              </h2>
              <p class="mt-0.5 text-[11px] leading-[15px] text-[#737373]">
                Your latest requests and their current status
              </p>
            </div>
            <RouterLink
              v-if="recentRows.length"
              to="/requests"
              class="inline-flex items-center gap-1 text-[11px] font-semibold leading-[15px] text-[#262626] hover:underline"
            >
              View all requests
              <span aria-hidden="true">→</span>
            </RouterLink>
          </div>
          <div class="h-px bg-[#E6E6E6]" />

          <div v-if="recentRows.length" class="divide-y divide-[#E6E6E6]">
            <button
              v-for="row in recentRows"
              :key="row.name"
              type="button"
              class="group flex w-full items-center gap-3 px-5 py-3.5 text-left transition hover:bg-[#F5F5F5] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#262626]"
              :aria-label="`View details for ${row.name}`"
              @click="openDetails(row)"
            >
              <span
                v-if="recentDate(row)"
                class="flex w-[42px] shrink-0 flex-col items-center rounded-[9px] bg-[#F2F2F2] py-1.5"
              >
                <span class="text-[16px] font-semibold leading-[18px] text-[#1F1F1F]">
                  {{ formatDayPadded(recentDate(row) as Date) }}
                </span>
                <span class="text-[9px] font-semibold leading-[11px] tracking-[0.04em] text-[#262626]">
                  {{ formatMonthShort(recentDate(row) as Date) }}
                </span>
              </span>

              <span class="min-w-0 flex-1">
                <span class="flex items-center gap-2">
                  <span class="truncate text-[13px] font-semibold leading-[18px] text-[#171717]">
                    {{ formatRouteChain(row) }}
                  </span>
                  <span
                    v-if="(row.itinerary?.length || 0) > 1"
                    class="shrink-0 rounded bg-[#F2F2F2] px-1.5 py-0.5 text-[10px] font-medium text-[#262626]"
                  >
                    {{ row.itinerary?.length }} legs
                  </span>
                </span>
                <span class="mt-0.5 block truncate text-[11px] leading-[15px] text-[#737373]">
                  {{ row.name }} ·
                  {{ formatRange(row.departure_date, row.return_date) }} ·
                  {{ row.purpose_of_travel || 'Business travel' }}
                </span>
              </span>

              <span class="flex shrink-0 items-center gap-3">
                <StatusBadge :state="row.workflow_state" pill />
                <svg
                  viewBox="0 0 20 20"
                  class="h-4 w-4 text-[#8FA0A0] transition group-hover:translate-x-0.5 group-hover:text-[#262626]"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  aria-hidden="true"
                >
                  <path d="m7.5 5 5 5-5 5" />
                </svg>
              </span>
            </button>
          </div>

          <div v-else class="px-5 py-6">
            <div class="flex flex-wrap items-center justify-between gap-3">
              <div>
                <p class="text-[13px] font-semibold text-[#171717]">
                  No travel requests yet
                </p>
                <p class="mt-0.5 text-[11px] leading-[16px] text-[#737373]">
                  Create your first travel request to see it here.
                </p>
              </div>
              <RouterLink
                to="/requests/new"
                class="inline-flex h-9 items-center rounded-[9px] bg-[#262626] px-3.5 text-[11px] font-semibold text-white transition hover:bg-[#1F1F1F]"
              >
                Create request
              </RouterLink>
            </div>
          </div>
        </section>
      </div>

      <!-- Right rail -->
      <div class="flex min-w-0 flex-col gap-5">
        <!-- Pending from you -->
        <section
          v-if="pendingFromYou.length"
          class="overflow-hidden rounded-[16px] border border-[#E6E6E6] bg-white shadow-[0_2px_8px_rgba(0,0,0,0.035)]"
        >
          <div class="flex items-start justify-between gap-3 px-5 py-4">
            <div class="min-w-0">
              <h2 class="text-[15px] font-semibold leading-[19px] text-[#171717]">
                Pending from you
              </h2>
              <p class="mt-0.5 text-[11px] leading-[15px] text-[#737373]">
                Requests waiting for your action
              </p>
            </div>
            <span
              class="inline-flex h-6 min-w-6 shrink-0 items-center justify-center rounded-full bg-[#FFF6DD] px-2 text-[11px] font-semibold text-[#8D620C]"
            >
              {{ pendingFromYou.length }}
            </span>
          </div>
          <div class="h-px bg-[#E6E6E6]" />

          <div class="panel-scroll max-h-[340px] divide-y divide-[#E6E6E6] overflow-y-auto">
            <button
              v-for="row in pendingFromYou"
              :key="row.name"
              type="button"
              class="flex w-full items-center gap-3 px-4 py-3.5 text-left transition hover:bg-[#F5F5F5] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-inset focus-visible:ring-[#262626]"
              :aria-label="`Review ${row.employee_name || row.name}`"
              @click="openDetails(row)"
            >
              <span
                class="flex h-9 w-9 shrink-0 items-center justify-center rounded-full bg-[#F2F2F2] text-[11px] font-semibold text-[#262626]"
              >
                {{ initials(row.employee_name || row.name) }}
              </span>

              <span class="min-w-0 flex-1">
                <span class="block truncate text-[12px] font-semibold leading-[17px] text-[#171717]">
                  {{ toTitleCase(row.employee_name) || row.name }}
                </span>
                <span class="mt-0.5 block truncate text-[11px] leading-[15px] text-[#737373]">
                  {{ formatRouteChain(row) }} ·
                  {{ formatRange(row.departure_date, row.return_date) }}
                </span>
                <span class="mt-1 block">
                  <StatusBadge :state="row.workflow_state" pill />
                </span>
              </span>

              <svg
                viewBox="0 0 20 20"
                class="h-4 w-4 shrink-0 text-[#8FA0A0]"
                fill="none"
                stroke="currentColor"
                stroke-width="1.8"
                stroke-linecap="round"
                stroke-linejoin="round"
                aria-hidden="true"
              >
                <path d="m7.5 5 5 5-5 5" />
              </svg>
            </button>
          </div>
        </section>

        <!-- Quick actions -->
        <section
          class="rounded-[16px] border border-[#E6E6E6] bg-white p-5 shadow-[0_2px_8px_rgba(0,0,0,0.035)]"
        >
          <h2 class="text-[15px] font-semibold leading-[19px] text-[#171717]">
            Quick actions
          </h2>
          <div class="mt-4 grid grid-cols-2 gap-2.5">
            <RouterLink
              v-for="action in quickActions"
              :key="action.key"
              :to="action.to"
              class="group flex flex-col gap-2 rounded-[12px] border border-[#E6E6E6] bg-[#F5F5F5] p-3 transition hover:border-[#D4D4D4] hover:shadow-[0_3px_10px_rgba(0,0,0,0.05)] focus-visible:outline-none focus-visible:ring-2 focus-visible:ring-[#262626]"
            >
              <span
                class="flex h-8 w-8 items-center justify-center rounded-[9px] bg-white text-[#262626] shadow-[0_1px_2px_rgba(0,0,0,0.06)]"
              >
                <svg
                  v-if="action.key === 'new'"
                  viewBox="0 0 20 20"
                  class="h-4 w-4"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  aria-hidden="true"
                >
                  <path d="M10 4.5v11M4.5 10h11" />
                </svg>
                <svg
                  v-else-if="action.key === 'calendar'"
                  viewBox="0 0 20 20"
                  class="h-4 w-4"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.7"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  aria-hidden="true"
                >
                  <rect x="3" y="4.2" width="14" height="12.8" rx="1.6" />
                  <path d="M3 8.2h14M6.8 2.5v3.2M13.2 2.5v3.2" />
                </svg>
                <svg
                  v-else-if="action.key === 'requests'"
                  viewBox="0 0 20 20"
                  class="h-4 w-4"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.7"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  aria-hidden="true"
                >
                  <path d="M5 2.8h10a1 1 0 0 1 1 1v12.4a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V3.8a1 1 0 0 1 1-1Z" />
                  <path d="M7.2 7h5.6M7.2 10h5.6M7.2 13h3.4" />
                </svg>
                <svg
                  v-else
                  viewBox="0 0 20 20"
                  class="h-4 w-4"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.7"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  aria-hidden="true"
                >
                  <circle cx="10" cy="7" r="3.2" />
                  <path d="M4 16.5a6 6 0 0 1 12 0" />
                </svg>
              </span>
              <span class="min-w-0">
                <span class="block truncate text-[12px] font-semibold leading-[16px] text-[#171717]">
                  {{ action.label }}
                </span>
                <span class="mt-0.5 block truncate text-[10px] leading-[14px] text-[#737373]">
                  {{ action.description }}
                </span>
              </span>
            </RouterLink>
          </div>
        </section>

        <!-- Travel policy note -->
        <section
          class="rounded-[16px] border border-[#E6E6E6] bg-[#F5F5F5] p-5"
        >
          <div class="flex items-start gap-3">
            <span
              class="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-white text-[#262626] shadow-[0_1px_2px_rgba(0,0,0,0.06)]"
            >
              <svg
                viewBox="0 0 20 20"
                class="h-[18px] w-[18px]"
                fill="none"
                stroke="currentColor"
                stroke-width="1.7"
                stroke-linecap="round"
                stroke-linejoin="round"
                aria-hidden="true"
              >
                <path d="M10 2.8 4 5.2v4.3c0 3.7 2.5 6.9 6 7.7 3.5-.8 6-4 6-7.7V5.2L10 2.8Z" />
                <path d="m7.7 10 1.6 1.6 3-3.2" />
              </svg>
            </span>
            <div class="min-w-0">
              <p class="text-[12px] font-semibold leading-[16px] text-[#171717]">
                Travel with confidence
              </p>
              <p class="mt-1 text-[11px] leading-[16px] text-[#737373]">
                Review the company's travel policy before submitting a request.
              </p>
              <a
                href="/app/travel-request"
                class="mt-3 inline-flex items-center gap-1 text-[11px] font-semibold leading-[14px] text-[#262626] hover:underline"
              >
                Open in Desk
                <span aria-hidden="true">↗</span>
              </a>
            </div>
          </div>
        </section>
      </div>
    </div>

    <p class="mt-6 text-[10px] leading-[14px] text-[#737373]">
      <template v-if="recentRows.length">
        Showing the {{ recentRows.length }} most recent request{{ recentRows.length === 1 ? '' : 's' }}.
      </template>
      All dates are shown in your local time. Travel requests follow Sahayog's
      approval policy.
    </p>
  </div>

  <RequestDetailsModal v-model:open="detailsOpen" :request="selectedRequest" />
</template>
