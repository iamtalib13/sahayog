<script setup lang="ts">
import { computed } from 'vue'
import { useRoute } from 'vue-router'
import { PENDING_STATES, travelStore } from '../lib/travel'

const route = useRoute()

interface TabItem {
  label: string
  to: string
  icon: 'home' | 'requests' | 'calendar' | 'plus'
  match: (path: string) => boolean
}

const tabs: TabItem[] = [
  {
    label: 'Home',
    to: '/',
    icon: 'home',
    match: (path) => path === '/',
  },
  {
    label: 'Requests',
    to: '/requests',
    icon: 'requests',
    match: (path) => path === '/requests',
  },
  {
    label: 'Calendar',
    to: '/calendar',
    icon: 'calendar',
    match: (path) => path === '/calendar',
  },
  {
    label: 'New Trip',
    to: '/requests/new',
    icon: 'plus',
    match: (path) => path.startsWith('/requests/new'),
  },
]

const pendingCount = computed(
  () =>
    travelStore.requests.filter((row) =>
      PENDING_STATES.includes(row.workflow_state || ''),
    ).length,
)
</script>

<template>
  <nav
    aria-label="Mobile navigation"
    class="fixed inset-x-0 bottom-0 z-30 flex items-center justify-around border-t border-gray-200/80 bg-white py-2 pb-safe-bottom shadow-[0_-2px_10px_rgba(15,23,42,0.05)] md:hidden"
  >
    <RouterLink
      v-for="tab in tabs"
      :key="tab.to"
      :to="tab.to"
      class="relative flex min-w-[64px] flex-col items-center justify-center gap-1 py-0.5 text-[11px] leading-tight transition active:scale-95"
      :class="
        tab.match(route.path)
          ? 'font-semibold text-gray-900'
          : 'font-normal text-gray-500'
      "
    >
      <span class="relative inline-flex">
        <svg
          v-if="tab.icon === 'home'"
          viewBox="0 0 20 20"
          class="h-5 w-5"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M3 8.8 10 3l7 5.8" />
          <path d="M5 7.5V16.5a.8.8 0 0 0 .8.8h8.4a.8.8 0 0 0 .8-.8V7.5" />
        </svg>

        <svg
          v-else-if="tab.icon === 'requests'"
          viewBox="0 0 20 20"
          class="h-5 w-5"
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
          v-else-if="tab.icon === 'calendar'"
          viewBox="0 0 20 20"
          class="h-5 w-5"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <rect x="3" y="4.2" width="14" height="12.8" rx="1.6" />
          <path d="M3 8.2h14M6.8 2.5v3.2M13.2 2.5v3.2" />
        </svg>

        <svg
          v-else
          viewBox="0 0 20 20"
          class="h-5 w-5"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <circle cx="10" cy="10" r="7.5" />
          <path d="M10 6.8v6.4M6.8 10h6.4" />
        </svg>

        <span
          v-if="tab.icon === 'requests' && pendingCount > 0"
          class="absolute -right-1.5 -top-1 inline-flex h-2 w-2 rounded-full bg-amber-500 ring-2 ring-white"
        />
      </span>
      <span>{{ tab.label }}</span>
    </RouterLink>
  </nav>
</template>
