<script setup lang="ts">
import { useRoute } from 'vue-router'

const route = useRoute()

interface TabItem {
  label: string
  to: string
  icon: 'home' | 'requests' | 'profile'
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
    match: (path) => path.startsWith('/requests') || path === '/calendar',
  },
  {
    label: 'Profile',
    to: '/profile',
    icon: 'profile',
    match: (path) => path === '/profile',
  },
]
</script>

<template>
  <nav
    aria-label="Mobile navigation"
    class="fixed inset-x-0 bottom-0 z-30 flex items-center justify-around border-t border-[#EDF1F0] bg-white pb-[max(12px,env(safe-area-inset-bottom))] pt-2 md:hidden"
  >
    <RouterLink
      v-for="tab in tabs"
      :key="tab.to"
      :to="tab.to"
      class="flex flex-1 flex-col items-center justify-center gap-1 transition active:scale-95"
    >
      <span
        class="flex h-[29px] w-[56px] items-center justify-center rounded-[15px] transition-colors"
        :class="tab.match(route.path) ? 'bg-[#EAF2F1]' : 'bg-transparent'"
      >
        <svg
          v-if="tab.icon === 'home'"
          viewBox="0 0 24 24"
          class="h-[21px] w-[21px]"
          :class="tab.match(route.path) ? 'text-[#478384]' : 'text-[#6C7B7B]'"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M3 10.5 12 3l9 7.5" />
          <path d="M5 9v10.5a1.5 1.5 0 0 0 1.5 1.5h11A1.5 1.5 0 0 0 19 19V9" />
        </svg>

        <svg
          v-else-if="tab.icon === 'requests'"
          viewBox="0 0 24 24"
          class="h-[21px] w-[21px]"
          :class="tab.match(route.path) ? 'text-[#478384]' : 'text-[#6C7B7B]'"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M6 3h12a1 1 0 0 1 1 1v16a1 1 0 0 1-1 1H6a1 1 0 0 1-1-1V4a1 1 0 0 1 1-1Z" />
          <path d="M9 8h6M9 12h6M9 16h4" />
        </svg>

        <svg
          v-else
          viewBox="0 0 24 24"
          class="h-[21px] w-[21px]"
          :class="tab.match(route.path) ? 'text-[#478384]' : 'text-[#6C7B7B]'"
          fill="none"
          stroke="currentColor"
          stroke-width="1.7"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <circle cx="12" cy="8" r="4" />
          <path d="M4 20a8 8 0 0 1 16 0" />
        </svg>
      </span>

      <span
        class="text-[12px] leading-[15px]"
        :class="
          tab.match(route.path)
            ? 'font-semibold text-[#356C6D]'
            : 'font-medium text-[#6C7B7B]'
        "
      >
        {{ tab.label }}
      </span>
    </RouterLink>
  </nav>
</template>
