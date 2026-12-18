<script setup lang="ts">
import { onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { Dialog } from 'frappe-ui'
import type { TravelRequestRow } from '../lib/travel'
import MobileRequestDetails from './MobileRequestDetails.vue'
import TravelDetailsPanel from './TravelDetailsPanel.vue'

const props = defineProps<{
  open: boolean
  request: TravelRequestRow | null
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
}>()

function close() {
  emit('update:open', false)
}

// frappe-ui's Dialog renders through a portal, so a parent `hidden md:block`
// wrapper does not keep it off the mobile screen. Track the breakpoint and
// mount the right presentation instead of rendering both.
const isDesktop = ref(false)
let desktopQuery: MediaQueryList | null = null

function syncDesktop() {
  isDesktop.value = desktopQuery?.matches ?? false
}

onMounted(() => {
  if (typeof window === 'undefined') return
  desktopQuery = window.matchMedia('(min-width: 768px)')
  syncDesktop()
  desktopQuery.addEventListener('change', syncDesktop)
})

watch(
  () => props.open,
  (isOpen) => {
    if (typeof document === 'undefined') return
    document.body.style.overflow = isOpen ? 'hidden' : ''
  },
)

onBeforeUnmount(() => {
  if (typeof document !== 'undefined') {
    document.body.style.overflow = ''
  }
  desktopQuery?.removeEventListener('change', syncDesktop)
})
</script>

<template>
  <!-- Desktop: standard Frappe UI Dialog -->
  <div v-if="isDesktop">
    <Dialog
      :open="open"
      :title="request?.name || 'Travel details'"
      size="sm"
      @update:open="$emit('update:open', $event)"
    >
      <TravelDetailsPanel :request="request" plain bounded @close="close" />
    </Dialog>
  </div>

  <!-- Mobile: full-screen request details / manager review, matching the app's
       Figma reference screens. -->
  <Teleport to="body">
    <Transition
      enter-active-class="transition duration-200 ease-out"
      enter-from-class="opacity-0"
      enter-to-class="opacity-100"
      leave-active-class="transition duration-150 ease-in"
      leave-from-class="opacity-100"
      leave-to-class="opacity-0"
    >
      <div
        v-if="!isDesktop && open && request"
        class="fixed inset-0 z-50 bg-white md:hidden"
        role="dialog"
        aria-modal="true"
      >
        <MobileRequestDetails :request="request" @close="close" />
      </div>
    </Transition>
  </Teleport>
</template>
