<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { Button } from 'frappe-ui'
import EmptyState from '../components/EmptyState.vue'
import KpiCard from '../components/KpiCard.vue'
import MobileRequestRow from '../components/MobileRequestRow.vue'
import RequestDetailsModal from '../components/RequestDetailsModal.vue'
import RequestsTable from '../components/RequestsTable.vue'
import SegmentedTabs from '../components/SegmentedTabs.vue'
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
const recentRows = computed(() => rows.value.slice(0, 5))

const greetingName = computed(() => firstName(travelStore.employee?.employee_name))
const longDate = formatDateLong(todayDate)
const totalLabel = computed(() => String(rows.value.length).padStart(2, '0'))

const detailsOpen = ref(false)
const selectedRequest = ref<TravelRequestRow | null>(null)
const mobileFeedTab = ref<'my' | 'team'>('my')

const myFeedRows = computed(() => {
  const empId = travelStore.employee?.name
  const userId = travelStore.user
  const list = rows.value.filter((row) =>
    empId ? row.employee === empId : row.owner === userId,
  )
  return list.slice(0, 10)
})

const teamFeedRows = computed(() => {
  const empId = travelStore.employee?.name
  const userId = travelStore.user
  const list = rows.value.filter((row) =>
    empId ? row.employee !== empId : row.owner !== userId,
  )
  return list.slice(0, 10)
})

const mobileTabOptions = computed(() => [
  { key: 'my', label: 'My Requests', count: myFeedRows.value.length },
  { key: 'team', label: 'Team Requests', count: teamFeedRows.value.length },
])

const mobileQuickLinks = computed(() => [
  {
    key: 'new',
    title: 'Request Travel',
    to: '/requests/new',
    icon: 'plus',
    count: null as number | null,
  },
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
    title: 'Upcoming Trips (30d)',
    to: '/requests?date=upcoming',
    icon: 'plane',
    count: upcomingIn30.value.length,
  },
  {
    key: 'calendar',
    title: 'Travel Calendar',
    to: '/calendar',
    icon: 'calendar',
    count: null as number | null,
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
  <!-- Mobile: Frappe HR /hrms/home style view -->
  <div class="flex flex-col gap-7 px-4 py-6 md:hidden">
    <!-- Greeting & Primary Action Card (mirrors CheckInPanel) -->
    <section class="w-full rounded-lg bg-white px-4 py-6">
      <h2 class="text-lg font-bold text-gray-900">
        Hey, {{ greetingName || 'there' }} 👋
      </h2>
      <p class="mt-1.5 text-sm font-medium text-gray-500">
        <span>{{ pendingCount }} pending · {{ upcomingIn30.length }} upcoming</span>
        <span class="whitespace-pre"> &middot; </span>
        <RouterLink to="/requests" class="underline">
          View List
        </RouterLink>
      </p>

      <RouterLink
        to="/requests/new"
        class="mt-4 flex w-full items-center justify-center gap-2 rounded-lg bg-gray-900 px-4 py-3 text-base font-medium text-white shadow-sm transition active:scale-[0.99]"
      >
        <svg
          viewBox="0 0 20 20"
          class="h-4 w-4"
          fill="none"
          stroke="currentColor"
          stroke-width="1.9"
          stroke-linecap="round"
        >
          <path d="M10 4.5v11M4.5 10h11" />
        </svg>
        <span>Request Travel</span>
      </RouterLink>
    </section>

    <!-- Quick Links Grouped List (mirrors QuickLinks.vue) -->
    <section class="flex w-full flex-col gap-3">
      <h2 class="text-lg font-medium text-gray-900">
        Quick Links
      </h2>
      <div class="flex flex-col divide-y divide-gray-100 rounded-lg bg-white">
        <RouterLink
          v-for="link in mobileQuickLinks"
          :key="link.key"
          :to="link.to"
          class="flex items-center justify-between p-4 transition active:bg-gray-50"
        >
          <div class="flex items-center gap-3">
            <svg
              v-if="link.icon === 'plus'"
              viewBox="0 0 20 20"
              class="h-5 w-5 text-gray-500"
              fill="none"
              stroke="currentColor"
              stroke-width="1.6"
              stroke-linecap="round"
            >
              <circle cx="10" cy="10" r="7.2" />
              <path d="M10 6.8v6.4M6.8 10h6.4" />
            </svg>
            <svg
              v-else-if="link.icon === 'list'"
              viewBox="0 0 20 20"
              class="h-5 w-5 text-gray-500"
              fill="none"
              stroke="currentColor"
              stroke-width="1.6"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M5 2.8h10a1 1 0 0 1 1 1v12.4a1 1 0 0 1-1 1H5a1 1 0 0 1-1-1V3.8a1 1 0 0 1 1-1Z" />
              <path d="M7.2 7h5.6M7.2 10h5.6M7.2 13h3.4" />
            </svg>
            <svg
              v-else-if="link.icon === 'clock'"
              viewBox="0 0 20 20"
              class="h-5 w-5 text-gray-500"
              fill="none"
              stroke="currentColor"
              stroke-width="1.6"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <circle cx="10" cy="10" r="7.2" />
              <path d="M10 6v4l2.6 1.6" />
            </svg>
            <svg
              v-else-if="link.icon === 'plane'"
              viewBox="0 0 20 20"
              class="h-5 w-5 text-gray-500"
              fill="none"
              stroke="currentColor"
              stroke-width="1.6"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M17.2 2.8 9.6 10.4" />
              <path d="m17.2 2.8-4.8 14.4-2.8-6.4-6.4-2.8 14-5.2Z" />
            </svg>
            <svg
              v-else
              viewBox="0 0 20 20"
              class="h-5 w-5 text-gray-500"
              fill="none"
              stroke="currentColor"
              stroke-width="1.6"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <rect x="3" y="4.2" width="14" height="12.8" rx="1.6" />
              <path d="M3 8.2h14M6.8 2.5v3.2M13.2 2.5v3.2" />
            </svg>
            <span class="text-base font-normal text-gray-800">
              {{ link.title }}
            </span>
          </div>

          <div class="flex items-center gap-2">
            <span
              v-if="link.count !== null"
              class="rounded-full bg-gray-100 px-2 py-0.5 text-xs font-medium text-gray-600"
            >
              {{ link.count }}
            </span>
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
        </RouterLink>
      </div>
    </section>

    <!-- Requests Feed with Segmented Control (mirrors RequestPanel.vue) -->
    <section class="w-full">
      <SegmentedTabs
        v-model="mobileFeedTab"
        :options="mobileTabOptions"
      />

      <div
        v-if="(mobileFeedTab === 'my' ? myFeedRows : teamFeedRows).length"
        class="mt-4 divide-y divide-gray-100 overflow-hidden rounded-lg bg-white"
      >
        <MobileRequestRow
          v-for="row in mobileFeedTab === 'my' ? myFeedRows : teamFeedRows"
          :key="row.name"
          :row="row"
          :show-employee="mobileFeedTab === 'team'"
          @select="openDetails"
        />

        <RouterLink
          to="/requests"
          class="flex w-full items-center justify-center py-4 text-sm font-medium text-gray-600 transition active:bg-gray-50"
        >
          View List
        </RouterLink>
      </div>

      <div v-else class="mt-4 rounded-lg bg-white">
        <EmptyState
          :title="mobileFeedTab === 'my' ? 'You have no requests' : 'No team requests'"
          :description="
            mobileFeedTab === 'my'
              ? 'Create your first travel request to see it here.'
              : 'Team travel requests awaiting your review or visibility will appear here.'
          "
        />
      </div>
    </section>
  </div>

  <!-- Desktop / Tablet: existing wide dashboard -->
  <div class="mx-auto hidden w-full max-w-[1180px] px-4 pb-10 pt-7 md:block sm:px-6 lg:px-8">
    <div class="flex flex-wrap items-start justify-between gap-4">
      <div class="min-w-0">
        <p class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.06em] text-[#68778D]">
          {{ longDate }}
        </p>
        <h1 class="mt-2 text-[27px] font-semibold leading-[33px] text-[#172B4D]">
          Welcome back, {{ greetingName }}
        </h1>
        <p class="mt-1 text-[13px] leading-4 text-[#68778D]">
          Here's an overview of your business travel.
        </p>
      </div>

      <Button
        theme="blue"
        variant="solid"
        size="lg"
        icon-left="lucide-plus"
        label="Create travel request"
        route="/requests/new"
      />
    </div>

    <div class="mt-8 grid grid-cols-2 gap-3 sm:gap-5 xl:grid-cols-4 xl:gap-6">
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
        dot="#D69B2B"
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
      class="mt-8 rounded-[9px] border border-[#E5EAF1] bg-white shadow-[0_2px_5px_rgba(23,41,71,0.025)]"
    >
      <div class="flex flex-wrap items-start justify-between gap-3 px-[22px] pt-5">
        <div>
          <h2 class="text-[16px] font-semibold leading-[19px] text-[#172B4D]">
            Upcoming travel
          </h2>
          <p class="mt-1.5 text-[12px] leading-[15px] text-[#68778D]">
            Your next business trips at a glance
          </p>
        </div>
        <RouterLink
          to="/calendar"
          class="inline-flex min-h-[40px] items-center text-[12px] font-medium leading-[15px] text-[#2563EB] hover:underline"
        >
          View calendar →
        </RouterLink>
      </div>

      <div class="mt-5 h-px bg-[#E5EAF1]" />

      <div v-if="upcomingPreview.length" class="grid sm:grid-cols-3">
        <div
          v-for="(trip, index) in upcomingPreview"
          :key="trip.name"
          class="px-[22px] py-5 sm:border-l sm:border-[#E5EAF1] sm:first:border-l-0"
          :class="index > 0 ? 'border-t border-[#E5EAF1] sm:border-t-0' : ''"
        >
          <div class="flex items-start gap-4">
            <div
              v-if="departureDate(trip)"
              class="w-[48px] shrink-0 rounded-[7px] bg-[#F2F6FC] py-1.5 text-center"
            >
              <p class="text-[20px] font-semibold leading-[24px] text-[#172B4D]">
                {{ formatDayPadded(departureDate(trip) as Date) }}
              </p>
              <p class="text-[9px] font-semibold leading-[11px] text-[#68778D]">
                {{ formatMonthShort(departureDate(trip) as Date) }}
              </p>
            </div>
            <div class="min-w-0 flex-1">
              <p class="truncate text-[14px] font-semibold leading-[17px] text-[#172B4D]">
                {{ toTitleCase(trip.employee_name) || '—' }}
              </p>
              <p class="mt-1 truncate text-[11px] leading-[13px] text-[#172B4D]">
                {{ trip.from_city || '—' }} → {{ trip.to_city || '—' }}
              </p>
              <p class="mt-1 truncate text-[11px] leading-[13px] text-[#68778D]">
                {{ trip.purpose_of_travel || 'Business travel' }}
              </p>
              <p class="mt-1 text-[11px] leading-[13px] text-[#68778D]">
                {{ formatRange(trip.departure_date, trip.return_date) }}
                · {{ tripDays(trip.departure_date, trip.return_date) }} days
              </p>
            </div>
          </div>

          <div class="mt-4">
            <span
              class="inline-flex items-center gap-1.5 rounded-[5px] px-[10px] py-[6px] text-[11px] font-medium leading-[13px]"
              :class="{
                'bg-[#EDF8F3] text-[#227453]': trip.workflow_state === STATES.approved,
                'bg-[#FFF7E8] text-[#936416]':
                  trip.workflow_state !== STATES.approved &&
                  trip.workflow_state !== STATES.draft,
                'bg-[#F0F3F7] text-[#677489]': trip.workflow_state === STATES.draft,
              }"
            >
              {{
                trip.workflow_state === STATES.approved
                  ? 'Approved'
                  : trip.workflow_state === STATES.draft
                    ? 'Draft'
                    : 'Pending approval'
              }}
            </span>
            <button
              type="button"
              class="mt-1 flex min-h-[40px] items-center text-[11px] leading-[13px] text-[#68778D] hover:text-[#2563EB]"
              @click="openDetails(trip)"
            >
              {{ trip.name }}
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
      class="mt-6 rounded-[9px] border border-[#E5EAF1] bg-white shadow-[0_2px_5px_rgba(23,41,71,0.025)]"
    >
      <div class="flex flex-wrap items-center justify-between gap-3 px-[22px] py-5">
        <h2 class="text-[16px] font-semibold leading-[19px] text-[#172B4D]">
          Recent travel requests
        </h2>
        <RouterLink
          to="/requests"
          class="inline-flex min-h-[40px] items-center text-[12px] font-medium leading-[15px] text-[#2563EB] hover:underline"
        >
          View all requests →
        </RouterLink>
      </div>

      <div class="h-px bg-[#E5EAF1]" />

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

    <p class="mt-6 text-[10px] leading-[12px] text-[#68778D]">
      <template v-if="recentRows.length">
        Showing the {{ recentRows.length }} most recent request{{ recentRows.length === 1 ? '' : 's' }}.
      </template>
      All dates are shown in your local time. Travel requests follow Sahayog's
      approval policy.
    </p>

  </div>

  <RequestDetailsModal v-model:open="detailsOpen" :request="selectedRequest" />
</template>
