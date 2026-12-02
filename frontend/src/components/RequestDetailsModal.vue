<script setup lang="ts">
import { onBeforeUnmount, watch } from 'vue'
import { Dialog } from 'frappe-ui'
import type { TravelRequestRow } from '../lib/travel'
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
})
</script>

<template>
  <!-- Desktop: standard Frappe UI Dialog -->
  <div class="hidden md:block">
    <Dialog
      :open="open"
      :title="request?.name || 'Travel details'"
      size="sm"
      @update:open="$emit('update:open', $event)"
    >
      <TravelDetailsPanel :request="request" plain @close="close" />
    </Dialog>
  </div>

  <!-- Mobile: Frappe HR style slide-up Bottom Sheet -->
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
        v-if="open && request"
        class="fixed inset-0 z-50 flex items-end bg-black/40 md:hidden"
        role="dialog"
        aria-modal="true"
        @click.self="close"
      >
        <div
          class="flex max-h-[88vh] w-full flex-col overflow-hidden rounded-t-2xl bg-white pb-safe-bottom shadow-2xl"
        >
          <div class="flex justify-center pt-2.5 pb-1">
            <span class="h-1 w-10 rounded-full bg-gray-300" />
          </div>

          <div class="flex-1 overflow-y-auto">
            <TravelDetailsPanel
              :request="request"
              plain
              closable
              @close="close"
            />
          </div>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
