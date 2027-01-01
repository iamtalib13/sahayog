<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { firstName, formatDateLong, toISODate, today } from '../lib/format'
import { mobileRequestsFilterCount, mobileRequestsFilterOpen, mobileRequestsIsMyScope, mobileRequestsSearchOpen } from '../lib/requestsUi'
import { mobileCalendarEmployeeActive, mobileCalendarEmployeeOpen, mobileCalendarStatusActive, mobileCalendarStatusOpen } from '../lib/calendarUi'
import { theme, toggleTheme } from '../lib/theme'
import { getAvailableTravelActions, PENDING_STATES, travelStore, upcomingRows } from '../lib/travel'

defineEmits<{ toggleNav: [] }>()

const route = useRoute()
const router = useRouter()


const greeting = computed(() => {
  const hour = new Date().getHours()
  if (hour < 12) return 'Good morning'
  if (hour < 17) return 'Good afternoon'
  return 'Good evening'
})

const longDate = formatDateLong(today())

const greetingTitle = computed(() => {
  const name = travelStore.employee?.employee_name
    ? firstName(travelStore.employee.employee_name)
    : ''
  return name ? `${greeting.value}, ${name}` : greeting.value
})

const headerSummary = computed(() => {
  const rows = travelStore.requests
  const todayIso = toISODate(today())
  const pendingCount = rows.filter((row) =>
    PENDING_STATES.includes(row.workflow_state || ''),
  ).length
  const approvals = rows.filter(
    (row) =>
      PENDING_STATES.includes(row.workflow_state || '') &&
      getAvailableTravelActions(
        row,
        travelStore.user,
        travelStore.employee?.name || '',
        travelStore.roles,
      ).length > 0,
  ).length
  const upcoming = upcomingRows(rows, todayIso, 30).length
  const parts: string[] = []
  if (approvals) {
    parts.push(
      `${approvals} request${approvals === 1 ? '' : 's'} waiting for your review`,
    )
  }
  if (pendingCount) parts.push(`${pendingCount} awaiting approval`)
  if (upcoming) {
    parts.push(`${upcoming} trip${upcoming === 1 ? '' : 's'} in the next 30 days`)
  }
  return parts.length
    ? parts.join(' · ')
    : 'Here is an overview of your travel requests and upcoming trips.'
})

const isFormRoute = computed(
  () => route.path.startsWith('/requests/new') || route.path.endsWith('/edit'),
)

const isCalendarRoute = computed(() => route.path === '/calendar')
const isRequestsRoute = computed(() => route.path === '/requests')
const isHomeRoute = computed(() => route.path === '/')
const isEditRoute = computed(() => route.path.endsWith('/edit'))

const desktopHeader = computed(() => {
  if (isCalendarRoute.value) {
    return {
      eyebrow: 'Calendar',
      title: 'Travel calendar',
      subtitle: 'See team trips across the month and open any request for details.',
    }
  }
  if (isRequestsRoute.value) {
    return {
      eyebrow: 'Requests',
      title: 'My travel requests',
      subtitle: 'Create, review and track every business trip in one place.',
    }
  }
  if (isFormRoute.value) {
    return isEditRoute.value
      ? {
          eyebrow: 'Edit request',
          title: 'Edit travel request',
          subtitle: 'Update the details of your draft and resubmit for approval.',
        }
      : {
          eyebrow: 'New request',
          title: 'New travel request',
          subtitle:
            'Add your trip details, itinerary and any advance needs. Fields marked * are required.',
        }
  }
  if (route.path === '/profile') {
    return {
      eyebrow: 'Profile',
      title: 'My profile',
      subtitle: 'Your employee details used for travel requests and approvals.',
    }
  }
  return {
    eyebrow: '',
    title: '',
    subtitle: '',
  }
})

const mobileTitle = computed(() => {
  if (route.path === '/requests') return 'Requests'
  if (route.path === '/calendar') return 'Calendar'
  if (route.path === '/profile') return 'Profile'
  return 'Travel'
})

function goBack() {
  if (window.history.length > 1) {
    router.back()
  } else {
    window.location.href = '/app/sahayog-home'
  }
}
</script>

<template>
  <!-- Mobile header (hidden on form routes because TravelRequestForm renders the Figma back + Draft header) -->
  <header
    v-if="!isFormRoute"
    class="sticky top-0 z-20 flex shrink-0 items-center justify-between bg-white px-5 pb-2 pt-4 md:hidden"
  >
    <div class="flex min-w-0 items-center gap-2">
      <button
        v-if="!isHomeRoute"
        type="button"
        class="-ml-2 flex h-10 w-10 items-center justify-center rounded-[10px] text-[#1D2C2C] active:bg-[#F5F8F7]"
        aria-label="Go back"
        @click="goBack"
      >
        <svg
          viewBox="0 0 24 24"
          class="h-6 w-6"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="m15 18-6-6 6-6" />
        </svg>
      </button>
      <h1 class="truncate text-[22px] font-semibold leading-[28px] text-[#1D2C2C]">
        {{ mobileTitle }}
      </h1>
    </div>

    <div v-if="isRequestsRoute" class="flex items-center gap-1">
      <button
        type="button"
        class="flex h-[44px] w-[44px] items-center justify-center rounded-[10px] text-[#1D2C2C] active:bg-[#F5F8F7]"
        :class="mobileRequestsSearchOpen ? 'bg-surface-gray-2' : 'bg-white'"
        aria-label="Search requests"
        @click="mobileRequestsSearchOpen = !mobileRequestsSearchOpen; if (mobileRequestsSearchOpen) mobileRequestsFilterOpen = false"
      >
        <svg
          viewBox="0 0 24 24"
          class="h-[22px] w-[22px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <circle cx="11" cy="11" r="7" />
          <path d="m20 20-3.5-3.5" />
        </svg>
      </button>

      <button
        type="button"
        class="relative flex h-[44px] w-[44px] items-center justify-center rounded-[10px] text-[#1D2C2C] active:bg-[#F5F8F7]"
        :class="mobileRequestsFilterOpen ? 'bg-surface-gray-2' : 'bg-white'"
        aria-label="Filter requests"
        @click="mobileRequestsFilterOpen = !mobileRequestsFilterOpen; if (mobileRequestsFilterOpen) mobileRequestsSearchOpen = false"
      >
        <svg
          viewBox="0 0 24 24"
          class="h-[22px] w-[22px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M4 5h16M7 12h10M10 19h4" />
        </svg>
        <span
          v-if="mobileRequestsFilterCount > 0"
          class="absolute -right-0.5 -top-0.5 inline-flex h-[18px] min-w-[18px] items-center justify-center rounded-full bg-[#1D4ED8] px-1 text-[10px] font-semibold leading-none text-white"
        >
          {{ mobileRequestsFilterCount }}
        </span>
      </button>

      <RouterLink
        v-if="mobileRequestsIsMyScope"
        to="/requests/new"
        class="flex h-[44px] w-[44px] items-center justify-center rounded-[10px] bg-white text-[#1D2C2C] active:bg-[#F5F8F7]"
        aria-label="New Request"
      >
        <svg
          viewBox="0 0 24 24"
          class="h-[22px] w-[22px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M12 5v14M5 12h14" />
        </svg>
      </RouterLink>
    </div>

    <div v-else-if="isCalendarRoute" class="flex items-center gap-1">
      <button
        type="button"
        class="relative flex h-[44px] w-[44px] items-center justify-center rounded-[10px] text-[#1D2C2C] active:bg-[#F5F8F7]"
        :class="mobileCalendarEmployeeOpen ? 'bg-surface-gray-2' : 'bg-white'"
        aria-label="Filter by employee"
        @click="mobileCalendarEmployeeOpen = !mobileCalendarEmployeeOpen; if (mobileCalendarEmployeeOpen) mobileCalendarStatusOpen = false"
      >
        <svg viewBox="0 0 24 24" class="h-[22px] w-[22px]" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
          <path d="M16 21v-2a4 4 0 0 0-4-4H6a4 4 0 0 0-4 4v2" />
          <circle cx="9" cy="7" r="4" />
          <path d="M22 21v-2a4 4 0 0 0-3-3.87M16 3.13a4 4 0 0 1 0 7.75" />
        </svg>
        <span v-if="mobileCalendarEmployeeActive" class="absolute right-[10px] top-[10px] h-[7px] w-[7px] rounded-full bg-[#1D4ED8]" />
      </button>

      <button
        type="button"
        class="relative flex h-[44px] w-[44px] items-center justify-center rounded-[10px] text-[#1D2C2C] active:bg-[#F5F8F7]"
        :class="mobileCalendarStatusOpen ? 'bg-surface-gray-2' : 'bg-white'"
        aria-label="Filter by status"
        @click="mobileCalendarStatusOpen = !mobileCalendarStatusOpen; if (mobileCalendarStatusOpen) mobileCalendarEmployeeOpen = false"
      >
        <svg viewBox="0 0 24 24" class="h-[22px] w-[22px]" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round">
          <path d="M4 5h16M7 12h10M10 19h4" />
        </svg>
        <span v-if="mobileCalendarStatusActive" class="absolute right-[10px] top-[10px] h-[7px] w-[7px] rounded-full bg-[#1D4ED8]" />
      </button>
    </div>

    <div v-else class="flex items-center gap-1">
      <RouterLink
        to="/calendar"
        class="flex h-[44px] w-[44px] items-center justify-center rounded-[10px] bg-white text-[#1D2C2C] active:bg-[#F5F8F7]"
        aria-label="Calendar view"
      >
        <svg
          viewBox="0 0 24 24"
          class="h-[22px] w-[22px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <rect x="3" y="5" width="18" height="16" rx="2" />
          <path d="M3 10h18M8 3v4M16 3v4" />
        </svg>
      </RouterLink>

      <button
        type="button"
        class="flex h-[44px] w-[44px] items-center justify-center rounded-[10px] bg-white text-[#1D2C2C] active:bg-[#F5F8F7]"
        :aria-label="theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'"
        :title="theme === 'dark' ? 'Light mode' : 'Dark mode'"
        @click="toggleTheme"
      >
        <svg
          v-if="theme === 'dark'"
          viewBox="0 0 24 24"
          class="h-[22px] w-[22px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2.5v2.2M12 19.3v2.2M4.2 4.2l1.6 1.6M18.2 18.2l1.6 1.6M2.5 12h2.2M19.3 12h2.2M4.2 19.8l1.6-1.6M18.2 5.8l1.6-1.6" />
        </svg>
        <svg
          v-else
          viewBox="0 0 24 24"
          class="h-[22px] w-[22px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 1 0 9.8 9.8Z" />
        </svg>
      </button>

      <a
        href="/app/sahayog-home"
        class="flex h-[44px] w-[44px] items-center justify-center rounded-[10px] bg-white text-[#1D2C2C] active:bg-[#F5F8F7]"
        aria-label="Sahayog home"
      >
        <svg
          viewBox="0 0 24 24"
          class="h-[22px] w-[22px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M3 10.5 12 3l9 7.5" />
          <path d="M5 9.5V21h14V9.5" />
          <path d="M9 21v-6h6v6" />
        </svg>
      </a>
    </div>
  </header>

  <!-- Desktop / Tablet header -->
  <header
    class="sticky top-0 z-20 hidden min-h-[72px] shrink-0 items-center justify-between gap-4 border-b border-[#E6E6E6] bg-white/90 px-4 py-2.5 backdrop-blur-md md:flex sm:px-6 lg:px-8"
  >
    <div class="flex min-w-0 items-center gap-2.5 sm:gap-3">
      <button
        type="button"
        class="-ml-1 flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] text-[#6B6B6B] transition hover:bg-[#F7F7F7] hover:text-[#171717] lg:hidden"
        aria-label="Open navigation"
        @click="$emit('toggleNav')"
      >
        <svg
          viewBox="0 0 24 24"
          class="h-5 w-5"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
        >
          <path d="M4 7h16M4 12h16M4 17h16" />
        </svg>
      </button>

      <div v-if="isHomeRoute" class="min-w-0">
        <div class="flex flex-wrap items-center gap-2 text-[10px] font-semibold uppercase leading-[12px] tracking-[0.08em] text-[#737373]">
          <span>{{ longDate }}</span>
          <span class="h-1 w-1 rounded-full bg-[#D4D4D4]" aria-hidden="true" />
          <span class="text-[#262626]">Travel desk</span>
        </div>
        <h1 class="mt-1 truncate text-[21px] font-semibold leading-[26px] tracking-[-0.01em] text-[#171717]">
          {{ greetingTitle }}
        </h1>
        <p class="mt-0.5 truncate text-[11.5px] leading-[15px] text-[#737373]">
          {{ headerSummary }}
        </p>
      </div>

      <div v-else class="min-w-0">
        <p class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.08em] text-[#737373]">
          Workspace <span class="mx-1 text-[#C4C4C4]">/</span>
          <span class="text-[#262626]">{{ desktopHeader.eyebrow }}</span>
        </p>
        <h1 class="mt-1 truncate text-[21px] font-semibold leading-[26px] tracking-[-0.01em] text-[#171717]">
          {{ desktopHeader.title }}
        </h1>
        <p class="mt-0.5 truncate text-[11.5px] leading-[15px] text-[#737373]">
          {{ desktopHeader.subtitle }}
        </p>
      </div>
    </div>

    <div class="flex items-center gap-1.5 sm:gap-2.5">
      <RouterLink
        to="/requests/new"
        class="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-[#262626] text-white shadow-[0_2px_6px_rgba(0,0,0,0.25)] transition hover:bg-[#1F1F1F] active:scale-[0.97]"
        aria-label="New travel request"
        title="New travel request"
      >
        <svg
          viewBox="0 0 20 20"
          class="h-[18px] w-[18px]"
          fill="none"
          stroke="currentColor"
          stroke-width="2"
          stroke-linecap="round"
          aria-hidden="true"
        >
          <path d="M10 4.5v11M4.5 10h11" />
        </svg>
      </RouterLink>

      <span class="mx-0.5 hidden h-6 w-px bg-[#E6E6E6] sm:block" aria-hidden="true" />

      <button
        type="button"
        class="flex h-9 w-9 items-center justify-center rounded-[10px] text-[#6B6B6B] transition hover:bg-[#F7F7F7] hover:text-[#171717]"
        :aria-label="theme === 'dark' ? 'Switch to light mode' : 'Switch to dark mode'"
        :title="theme === 'dark' ? 'Light mode' : 'Dark mode'"
        @click="toggleTheme"
      >
        <svg
          v-if="theme === 'dark'"
          viewBox="0 0 24 24"
          class="h-[18px] w-[18px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <circle cx="12" cy="12" r="4" />
          <path d="M12 2.5v2.2M12 19.3v2.2M4.2 4.2l1.6 1.6M18.2 18.2l1.6 1.6M2.5 12h2.2M19.3 12h2.2M4.2 19.8l1.6-1.6M18.2 5.8l1.6-1.6" />
        </svg>
        <svg
          v-else
          viewBox="0 0 24 24"
          class="h-[18px] w-[18px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 0 0 9.8 9.8Z" />
        </svg>
      </button>

      <a
        href="/app/sahayog-home"
        class="flex h-9 w-9 items-center justify-center rounded-[10px] text-[#6B6B6B] transition hover:bg-[#F7F7F7] hover:text-[#171717]"
        aria-label="Home"
        title="Home"
      >
        <svg
          viewBox="0 0 20 20"
          class="h-[18px] w-[18px]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M3.2 8.7 10 3.1l6.8 5.6" />
          <path d="M5.1 8v8.4h9.8V8" />
        </svg>
      </a>
    </div>
  </header>
</template>
