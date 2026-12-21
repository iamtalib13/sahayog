<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Button } from 'frappe-ui'
import EmptyState from '../components/EmptyState.vue'
import KpiCard from '../components/KpiCard.vue'
import RequestDetailsModal from '../components/RequestDetailsModal.vue'
import RequestsTable from '../components/RequestsTable.vue'
import StatusBadge from '../components/StatusBadge.vue'
import {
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

  <!-- Desktop / Tablet: existing wide dashboard (compact low-scroll rhythm) -->
  <div class="mx-auto hidden w-full max-w-[1220px] px-4 pb-6 pt-5 md:block sm:px-6 lg:px-8">
    <div class="flex flex-wrap items-center justify-between gap-4">
      <div class="min-w-0">
        <p class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.06em] text-[#6C7B7B]">
          {{ longDate }}
        </p>
        <h1 class="mt-1 text-[22px] font-semibold leading-7 text-[#1D2C2C]">
          Welcome back, {{ greetingName }}
        </h1>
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

    <div class="mt-5 grid grid-cols-2 gap-3 sm:gap-4 xl:grid-cols-4">
      <KpiCard
        label="Total requests"
        :value="totalLabel"
        :hint="`Your requests in ${todayDate.getFullYear()}`"
        to="/requests"
      />
      <KpiCard
        label="Pending approval"
        :value="String(pendingCount).padStart(2, '0')"
        hint="Awaiting manager review"
        dot="#C58A1C"
        to="/requests?tab=pending"
      />
      <KpiCard
        label="Approved"
        :value="String(approvedCount).padStart(2, '0')"
        hint="Ready for business travel"
        to="/requests?tab=approved"
      />
      <KpiCard
        label="Upcoming trips"
        :value="String(upcomingIn30.length).padStart(2, '0')"
        hint="In the next 30 days"
        to="/requests?date=upcoming"
      />
    </div>

    <section
      class="mt-5 rounded-[9px] border border-[#E5ECEA] bg-white shadow-[0_2px_5px_rgba(29,44,44,0.025)]"
    >
      <div class="flex flex-wrap items-center justify-between gap-3 px-[22px] py-3.5">
        <div class="flex items-baseline gap-2.5">
          <h2 class="text-[15px] font-semibold leading-[19px] text-[#1D2C2C]">
            Upcoming travel
          </h2>
          <p class="text-[11px] text-[#6C7B7B]">
            Next business trips at a glance
          </p>
        </div>
        <RouterLink
          to="/calendar"
          class="inline-flex items-center text-[12px] font-medium leading-[15px] text-ink-gray-7 hover:underline"
        >
          View calendar →
        </RouterLink>
      </div>

      <div class="h-px bg-[#E5ECEA]" />

      <div v-if="upcomingPreview.length" class="grid sm:grid-cols-3">
        <div
          v-for="(trip, index) in upcomingPreview"
          :key="trip.name"
          class="border-[#E5ECEA] px-[22px] py-3.5"
          :class="{
            'border-t': index > 0,
            'sm:border-t-0': index > 0 && index < 3,
            'sm:border-l': index % 3 !== 0,
          }"
        >
          <div class="flex items-start gap-3">
            <div
              v-if="departureDate(trip)"
              class="w-[44px] shrink-0 rounded-[7px] bg-surface-gray-2 py-1 text-center"
            >
              <p class="text-[18px] font-semibold leading-[22px] text-[#1D2C2C]">
                {{ formatDayPadded(departureDate(trip) as Date) }}
              </p>
              <p class="text-[9px] font-semibold leading-[11px] text-[#6C7B7B]">
                {{ formatMonthShort(departureDate(trip) as Date) }}
              </p>
            </div>
            <div class="min-w-0 flex-1">
              <p class="truncate text-[13px] font-semibold leading-[17px] text-[#1D2C2C]">
                {{ toTitleCase(trip.employee_name) || '—' }}
              </p>
              <p class="mt-0.5 truncate text-[11px] leading-[14px] text-[#1D2C2C]">
                {{ formatRouteChain(trip) }}
              </p>
              <p class="mt-0.5 truncate text-[11px] leading-[13px] text-[#6C7B7B]">
                {{ trip.purpose_of_travel || 'Business travel' }} ·
                {{ formatRange(trip.departure_date, trip.return_date) }}
              </p>
            </div>
          </div>

          <div class="mt-2.5 flex items-center justify-between gap-2">
            <StatusBadge :state="trip.workflow_state" />
            <button
              type="button"
              class="text-[11px] font-medium text-ink-gray-7 hover:underline"
              @click="openDetails(trip)"
            >
              View details
            </button>
          </div>
        </div>
      </div>

      <EmptyState
        v-else
        title="No upcoming trips"
        description="Trips you create with a future departure date will appear here."
      />
    </section>

    <section
      v-if="pendingFromYou.length"
      class="mt-6 rounded-[9px] border border-[#E5ECEA] bg-white shadow-[0_2px_5px_rgba(29,44,44,0.025)]"
    >
      <div class="flex flex-wrap items-center justify-between gap-3 px-[22px] py-3.5">
        <h2 class="text-[15px] font-semibold leading-[19px] text-[#1D2C2C]">
          Pending From You
        </h2>
        <span
          class="rounded-full bg-surface-gray-2 px-2 py-0.5 text-[11px] font-semibold text-ink-gray-7"
        >
          {{ pendingFromYou.length }}
        </span>
      </div>
      <div class="h-px bg-[#E5ECEA]" />
      <RequestsTable :rows="pendingFromYou" @select="openDetails" />
    </section>

    <section
      class="mt-6 rounded-[9px] border border-[#E5ECEA] bg-white shadow-[0_2px_5px_rgba(29,44,44,0.025)]"
    >
      <div class="flex flex-wrap items-center justify-between gap-3 px-[22px] py-3.5">
        <h2 class="text-[15px] font-semibold leading-[19px] text-[#1D2C2C]">
          Recent travel requests
        </h2>
        <RouterLink
          to="/requests"
          class="inline-flex items-center text-[12px] font-medium leading-[15px] text-ink-gray-7 hover:underline"
        >
          View all requests →
        </RouterLink>
      </div>

      <div class="h-px bg-[#E5ECEA]" />

      <RequestsTable
        v-if="recentRows.length"
        :rows="recentRows"
        @select="openDetails"
      />
      <EmptyState
        v-else
        title="No travel requests yet"
        description="Create your first travel request to see it here."
      />
    </section>

    <p class="mt-6 text-[10px] leading-[12px] text-[#6C7B7B]">
      <template v-if="recentRows.length">
        Showing the {{ recentRows.length }} most recent request{{ recentRows.length === 1 ? '' : 's' }}.
      </template>
      All dates are shown in your local time. Travel requests follow Sahayog's
      approval policy.
    </p>

  </div>

  <RequestDetailsModal v-model:open="detailsOpen" :request="selectedRequest" />
</template>
