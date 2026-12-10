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
        class="fixed inset-0 z-50 flex items-end bg-[#1D2C2C]/35 md:hidden"
        role="dialog"
        aria-modal="true"
        @click.self="close"
      >
        <div
          class="flex max-h-[88vh] w-full flex-col overflow-hidden rounded-t-[28px] bg-white pb-[max(20px,env(safe-area-inset-bottom))] pt-2.5 shadow-2xl"
        >
          <!-- Drag handle -->
          <div class="flex justify-center pb-3">
            <span class="h-1 w-[41px] rounded-[2px] bg-[#D7DDE5]" />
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
