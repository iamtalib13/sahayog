<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { toTitleCase } from '../lib/format'
import { mobileRequestsFilterCount, mobileRequestsFilterOpen, mobileRequestsIsMyScope, mobileRequestsSearchOpen } from '../lib/requestsUi'
import { mobileCalendarEmployeeActive, mobileCalendarEmployeeOpen, mobileCalendarStatusActive, mobileCalendarStatusOpen } from '../lib/calendarUi'
import { theme, toggleTheme } from '../lib/theme'
import { travelStore } from '../lib/travel'

defineEmits<{ toggleNav: [] }>()

const route = useRoute()
const router = useRouter()

const employeeName = computed(() => {
  if (travelStore.employee?.employee_name) {
    return toTitleCase(travelStore.employee.employee_name)
  }
  return travelStore.user || ''
})

const employeeRole = computed(() => {
  return (
    travelStore.employee?.designation ||
    travelStore.employee?.department ||
    'Employee workspace'
  )
})

const isFormRoute = computed(
  () => route.path.startsWith('/requests/new') || route.path.endsWith('/edit'),
)

const isCalendarRoute = computed(() => route.path === '/calendar')
const isRequestsRoute = computed(() => route.path === '/requests')
const isHomeRoute = computed(() => route.path === '/')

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

  <!-- Desktop / Tablet header: existing workspace header -->
  <header
    class="sticky top-0 z-20 hidden h-[72px] shrink-0 items-center justify-between gap-4 border-b border-[#E5ECEA] bg-white/95 px-3 backdrop-blur md:flex sm:px-6 lg:px-8"
  >
    <div class="flex min-w-0 items-center gap-2 sm:gap-3">
      <button
        type="button"
        class="-ml-1 flex h-10 w-10 shrink-0 items-center justify-center rounded-md text-[#6C7B7B] hover:bg-[#F5F8F7] lg:hidden"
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

      <div class="min-w-0">
        <p class="truncate text-[14px] font-semibold leading-[17px] text-[#1D2C2C]">
          Travel management
        </p>
        <p class="truncate text-[12px] leading-[15px] text-[#6C7B7B]">
          Employee workspace
        </p>
      </div>
    </div>

    <div class="flex items-center gap-1 sm:gap-3 lg:gap-4">
      <span
        class="hidden rounded-[4px] bg-[#EFF3F2] px-2 py-1 text-[9px] font-semibold uppercase leading-[11px] tracking-[0.08em] text-[#6C7B7B] sm:inline-flex"
      >
        Internal
      </span>

      <button
        type="button"
        class="flex h-10 w-10 items-center justify-center rounded-md text-[#6C7B7B] hover:bg-[#F5F8F7] sm:h-8 sm:w-8"
        aria-label="Notifications"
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
          <path d="M10 2.5a5 5 0 0 0-5 5v3.2L3.6 13.4h12.8L15 10.7V7.5a5 5 0 0 0-5-5Z" />
          <path d="M8 15.5a2 2 0 0 0 4 0" />
        </svg>
      </button>

      <a
        href="/app/user"
        class="flex min-h-[40px] min-w-[40px] items-center justify-center gap-2 rounded-md px-1 py-1 hover:bg-[#F5F8F7] sm:min-h-0 sm:min-w-0 sm:justify-start"
      >
        <span class="hidden min-w-0 text-right sm:block">
          <span class="block max-w-[190px] truncate text-[12px] font-medium leading-[15px] text-[#1D2C2C]">
            {{ employeeName }}
          </span>
          <span class="block max-w-[190px] truncate text-[10px] leading-[12px] text-[#6C7B7B]">
            {{ employeeRole }}
          </span>
        </span>
        <svg
          viewBox="0 0 12 12"
          class="h-3 w-3 shrink-0 text-[#6C7B7B]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.4"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M3 4.5 6 7.5 9 4.5" />
        </svg>
      </a>

      <button
        type="button"
        class="flex h-10 w-10 items-center justify-center rounded-md text-[#6C7B7B] hover:bg-[#F5F8F7] sm:h-8 sm:w-8"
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
          <path d="M21 12.8A9 9 0 1 1 11.2 3a7 7 0 1 0 9.8 9.8Z" />
        </svg>
      </button>

      <a
        href="/app/sahayog-home"
        class="flex h-10 w-10 items-center justify-center rounded-md text-[#6C7B7B] hover:bg-[#F5F8F7] sm:h-8 sm:w-8"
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
