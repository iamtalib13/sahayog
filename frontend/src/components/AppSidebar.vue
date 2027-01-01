<script setup lang="ts">
import { useRoute } from 'vue-router'

defineProps<{ open?: boolean }>()
defineEmits<{ close: [] }>()

const route = useRoute()

interface NavItem {
  label: string
  to: string
  icon: 'grid' | 'calendar' | 'requests' | 'plus' | 'user'
  exact: boolean
}

const items: NavItem[] = [
  { label: 'Dashboard', to: '/', icon: 'grid', exact: true },
  { label: 'Travel calendar', to: '/calendar', icon: 'calendar', exact: true },
  { label: 'My travel requests', to: '/requests', icon: 'requests', exact: true },
  { label: 'Create request', to: '/requests/new', icon: 'plus', exact: false },
  { label: 'My profile', to: '/profile', icon: 'user', exact: true },
]

function isActive(item: NavItem): boolean {
  if (item.exact) return route.path === item.to
  return route.path.startsWith(item.to)
}
</script>

<template>
  <div
    v-if="open"
    class="fixed inset-0 z-30 hidden bg-black/30 backdrop-blur-[2px] md:block lg:hidden"
    @click="$emit('close')"
  />

  <aside
    class="fixed inset-y-0 left-0 z-40 hidden w-[244px] shrink-0 flex-col border-r border-[#E6E6E6] bg-white transition-transform duration-200 md:flex lg:sticky lg:top-0 lg:h-screen lg:translate-x-0"
    :class="open ? 'translate-x-0' : '-translate-x-full'"
  >
    <!-- Brand -->
    <div class="flex items-center gap-3 px-5 pb-5 pt-6">
      <span
        class="flex h-10 w-10 shrink-0 items-center justify-center rounded-[12px] bg-gradient-to-br from-[#262626] to-[#171717] text-white shadow-[0_6px_14px_-6px_rgba(0,0,0,0.65)]"
      >
        <svg
          viewBox="0 0 24 24"
          class="h-5 w-5"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
          stroke-linejoin="round"
          aria-hidden="true"
        >
          <path d="M21 3 10.5 13.5" />
          <path d="m21 3-5.5 18-4-8-8-4L21 3Z" />
        </svg>
      </span>
      <div class="min-w-0">
        <p class="text-[16px] font-bold leading-[20px] tracking-[0.04em] text-[#171717]">
          SAHAYOG
        </p>
        <p class="mt-0.5 text-[10px] font-semibold uppercase leading-[12px] tracking-[0.12em] text-[#8A8A8A]">
          Travel desk
        </p>
      </div>
    </div>

    <!-- Navigation -->
    <nav class="flex-1 overflow-y-auto px-3 pt-2">
      <p class="px-3 pb-2 text-[10px] font-semibold uppercase leading-[12px] tracking-[0.1em] text-[#9A9A9A]">
        Workspace
      </p>
      <RouterLink
        v-for="item in items"
        :key="item.to"
        :to="item.to"
        class="relative mb-1 flex h-[42px] items-center gap-3 rounded-[10px] px-3 text-[13px] leading-4 transition-colors"
        :class="
          isActive(item)
            ? 'bg-[#F2F2F2] font-semibold text-[#262626]'
            : 'font-medium text-[#6B6B6B] hover:bg-[#F7F7F7] hover:text-[#171717]'
        "
        @click="$emit('close')"
      >
        <span
          v-if="isActive(item)"
          class="absolute left-0 top-1/2 h-5 w-[3px] -translate-y-1/2 rounded-r-full bg-[#262626]"
          aria-hidden="true"
        />

        <svg
          v-if="item.icon === 'grid'"
          viewBox="0 0 18 18"
          class="h-[18px] w-[18px] shrink-0"
          fill="none"
          stroke="currentColor"
          stroke-width="1.6"
        >
          <rect x="2.2" y="2.2" width="5.6" height="5.6" rx="1.4" />
          <rect x="10.2" y="2.2" width="5.6" height="5.6" rx="1.4" />
          <rect x="2.2" y="10.2" width="5.6" height="5.6" rx="1.4" />
          <rect x="10.2" y="10.2" width="5.6" height="5.6" rx="1.4" />
        </svg>
        <svg
          v-else-if="item.icon === 'calendar'"
          viewBox="0 0 18 18"
          class="h-[18px] w-[18px] shrink-0"
          fill="none"
          stroke="currentColor"
          stroke-width="1.6"
          stroke-linecap="round"
        >
          <rect x="2.2" y="3.8" width="13.6" height="12" rx="2" />
          <path d="M2.2 7.8h13.6M6 2.2v3.2M12 2.2v3.2" />
        </svg>
        <svg
          v-else-if="item.icon === 'requests'"
          viewBox="0 0 18 18"
          class="h-[18px] w-[18px] shrink-0"
          fill="none"
          stroke="currentColor"
          stroke-width="1.6"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M4.5 2.2h9a1 1 0 0 1 1 1v11.6a1 1 0 0 1-1 1h-9a1 1 0 0 1-1-1V3.2a1 1 0 0 1 1-1Z" />
          <path d="M6.4 6h5.2M6.4 9h5.2M6.4 12h3.2" />
        </svg>
        <svg
          v-else-if="item.icon === 'plus'"
          viewBox="0 0 18 18"
          class="h-[18px] w-[18px] shrink-0"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
        >
          <path d="M9 3.8v10.4M3.8 9h10.4" />
        </svg>
        <svg
          v-else
          viewBox="0 0 18 18"
          class="h-[18px] w-[18px] shrink-0"
          fill="none"
          stroke="currentColor"
          stroke-width="1.6"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <circle cx="9" cy="6.2" r="3" />
          <path d="M3.4 15.2a5.6 5.6 0 0 1 11.2 0" />
        </svg>

        <span class="truncate">{{ item.label }}</span>
      </RouterLink>
    </nav>

  </aside>
</template>
