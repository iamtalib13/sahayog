<script setup lang="ts">
import { computed } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { toTitleCase } from '../lib/format'
import { PENDING_STATES, travelStore } from '../lib/travel'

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

const mobileTitle = computed(() => {
  if (route.path === '/requests') return 'Requests'
  if (route.path === '/calendar') return 'Calendar'
  if (route.path === '/profile') return 'Profile'
  return 'Travel'
})

const hasPending = computed(() =>
  travelStore.requests.some((row) =>
    PENDING_STATES.includes(row.workflow_state || ''),
  ),
)

function goBack() {
  if (window.history.length > 1) {
    router.back()
  } else {
    router.push('/requests')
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
        v-if="isCalendarRoute"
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
      <h1 class="truncate text-[28px] font-semibold leading-[34px] text-[#1D2C2C]">
        {{ mobileTitle }}
      </h1>
    </div>

    <div class="flex items-center gap-1">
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

      <RouterLink
        to="/requests?scope=team"
        class="relative flex h-[44px] w-[44px] items-center justify-center rounded-[10px] bg-white text-[#1D2C2C] active:bg-[#F5F8F7]"
        aria-label="Notifications"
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
          <path d="M12 3a6 6 0 0 0-6 6v4l-2 3h16l-2-3V9a6 6 0 0 0-6-6Z" />
          <path d="M9.5 19a2.5 2.5 0 0 0 5 0" />
        </svg>
        <span
          v-if="hasPending"
          class="absolute right-[11px] top-[9px] h-[6px] w-[6px] rounded-full bg-[#478384]"
        />
      </RouterLink>
    </div>
  </header>

  <!-- Desktop / Tablet header: existing workspace header -->
  <header
    class="sticky top-0 z-20 hidden h-[72px] shrink-0 items-center justify-between gap-4 border-b border-[#E5EAF1] bg-white/95 px-3 backdrop-blur md:flex sm:px-6 lg:px-8"
  >
    <div class="flex min-w-0 items-center gap-2 sm:gap-3">
      <button
        type="button"
        class="-ml-1 flex h-10 w-10 shrink-0 items-center justify-center rounded-md text-[#68778D] hover:bg-[#F8FAFC] lg:hidden"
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
        <p class="truncate text-[14px] font-semibold leading-[17px] text-[#172B4D]">
          Travel management
        </p>
        <p class="truncate text-[12px] leading-[15px] text-[#68778D]">
          Employee workspace
        </p>
      </div>
    </div>

    <div class="flex items-center gap-1 sm:gap-3 lg:gap-4">
      <span
        class="hidden rounded-[4px] bg-[#F1F4F8] px-2 py-1 text-[9px] font-semibold uppercase leading-[11px] tracking-[0.08em] text-[#68778D] sm:inline-flex"
      >
        Internal
      </span>

      <button
        type="button"
        class="flex h-10 w-10 items-center justify-center rounded-md text-[#68778D] hover:bg-[#F8FAFC] sm:h-8 sm:w-8"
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
        class="flex min-h-[40px] min-w-[40px] items-center justify-center gap-2 rounded-md px-1 py-1 hover:bg-[#F8FAFC] sm:min-h-0 sm:min-w-0 sm:justify-start"
      >
        <span class="hidden min-w-0 text-right sm:block">
          <span class="block max-w-[190px] truncate text-[12px] font-medium leading-[15px] text-[#172B4D]">
            {{ employeeName }}
          </span>
          <span class="block max-w-[190px] truncate text-[10px] leading-[12px] text-[#68778D]">
            {{ employeeRole }}
          </span>
        </span>
        <svg
          viewBox="0 0 12 12"
          class="h-3 w-3 shrink-0 text-[#68778D]"
          fill="none"
          stroke="currentColor"
          stroke-width="1.4"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M3 4.5 6 7.5 9 4.5" />
        </svg>
      </a>

      <a
        href="/app/sahayog-home"
        class="flex h-10 w-10 items-center justify-center rounded-md text-[#68778D] hover:bg-[#F8FAFC] sm:h-8 sm:w-8"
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
