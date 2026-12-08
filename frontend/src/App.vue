<script setup lang="ts">
import { computed, onMounted, ref } from 'vue'
import { useRoute } from 'vue-router'
import { FrappeUIProvider } from 'frappe-ui'
import AppHeader from './components/AppHeader.vue'
import AppSidebar from './components/AppSidebar.vue'
import MobileBottomTabs from './components/MobileBottomTabs.vue'
import { loadTravel, travelStore } from './lib/travel'

const route = useRoute()
const navOpen = ref(false)

const showBottomTabs = computed(
  () => !route.path.startsWith('/requests/new') && !route.path.endsWith('/edit'),
)

// Loaded once here so the header can show the logged-in employee and every
// page reuses the same permission-scoped dataset.
onMounted(() => loadTravel())
</script>

<template>
  <FrappeUIProvider>
    <!-- Standalone pages own their whole viewport (e.g. the mobile shell). -->
    <RouterView v-if="route.meta.standalone" />

    <div
      v-else
      class="flex min-h-screen overflow-x-clip bg-white text-[#1D2C2C] antialiased md:bg-[#F8FAFC] md:text-[#172B4D]"
    >
      <AppSidebar :open="navOpen" @close="navOpen = false" />

      <div class="flex min-w-0 flex-1 flex-col">
        <AppHeader @toggle-nav="navOpen = !navOpen" />
        <div
          v-if="travelStore.error"
          class="border-b border-[#F6D5D5] bg-[#FDECEC] px-4 py-2 text-[11px] leading-4 text-[#B42318] sm:px-6 lg:px-8"
        >
          Could not load travel requests. {{ travelStore.error }}
        </div>
        <main class="min-w-0 flex-1" :class="showBottomTabs ? 'pb-20 md:pb-0' : ''">
          <RouterView />
        </main>
      </div>

      <MobileBottomTabs v-if="showBottomTabs" />
    </div>
  </FrappeUIProvider>
</template>
