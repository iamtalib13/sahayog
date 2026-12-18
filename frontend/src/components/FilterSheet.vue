<script setup lang="ts">
import { ref, watch } from 'vue'
import AppDatePicker from '../components/AppDatePicker.vue'
import { ALL_STATES, stateLabel } from '../lib/travel'

const props = defineProps<{
  open: boolean
  statusFilter: string
  dateFilter: string
  fromDate: string
  toDate: string
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  apply: [payload: {
    statusFilter: string
    dateFilter: string
    fromDate: string
    toDate: string
  }]
}>()

const draftStatus = ref(props.statusFilter)
const draftDate = ref(props.dateFilter)
const draftFrom = ref(props.fromDate)
const draftTo = ref(props.toDate)

watch(
  () => props.open,
  (isOpen) => {
    if (isOpen) {
      draftStatus.value = props.statusFilter
      draftDate.value = props.dateFilter
      draftFrom.value = props.fromDate
      draftTo.value = props.toDate
    }
  },
)

const statusOptions = [
  { key: 'all', label: 'All statuses' },
  ...ALL_STATES.map((state) => ({ key: state, label: stateLabel(state) })),
]

const datePresets = [
  { key: 'all', label: 'Any time' },
  { key: 'this-month', label: 'This month' },
  { key: 'custom', label: 'Custom' },
]

function close() {
  emit('update:open', false)
}

function resetAll() {
  draftStatus.value = 'all'
  draftDate.value = 'all'
  draftFrom.value = ''
  draftTo.value = ''
}

function applyFilters() {
  emit('apply', {
    statusFilter: draftStatus.value,
    dateFilter: draftDate.value,
    fromDate: draftDate.value === 'custom' ? draftFrom.value : '',
    toDate: draftDate.value === 'custom' ? draftTo.value : '',
  })
  close()
}
</script>

<template>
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
        v-if="open"
        class="fixed inset-0 z-50 flex items-end bg-black/40 md:hidden"
        role="dialog"
        aria-modal="true"
        @click.self="close"
      >
        <div
          class="flex max-h-[88vh] w-full flex-col rounded-t-[20px] bg-white px-5 pb-[max(20px,env(safe-area-inset-bottom))] pt-2.5 shadow-2xl"
        >
          <!-- Drag handle -->
          <div class="flex justify-center pb-3">
            <span class="h-1 w-[41px] rounded-[2px] bg-outline-gray-3" />
          </div>

          <!-- Title + Reset -->
          <div class="flex items-center justify-between pb-4">
            <h2 class="text-xl-semibold text-ink-gray-8">
              Filter requests
            </h2>
            <button
              type="button"
              class="text-sm font-medium text-ink-blue-6"
              @click="resetAll"
            >
              Reset
            </button>
          </div>

          <div class="flex-1 overflow-y-auto">
            <!-- STATUS -->
            <p class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">
              Status
            </p>
            <div class="mt-2.5 space-y-1">
              <button
                v-for="option in statusOptions"
                :key="option.key"
                type="button"
                class="flex h-[44px] w-full items-center justify-between rounded-[12px] px-3 text-left text-[14px] font-medium transition"
                :class="
                  draftStatus === option.key
                    ? 'bg-surface-blue-2 text-ink-blue-7'
                    : 'bg-transparent text-ink-gray-7'
                "
                @click="draftStatus = option.key"
              >
                <span>{{ option.label }}</span>
                <span
                  class="flex h-[17px] w-[17px] items-center justify-center rounded-full border-[1.5px]"
                  :class="
                    draftStatus === option.key
                      ? 'border-ink-blue-6 bg-ink-blue-6'
                      : 'border-outline-gray-3 bg-white'
                  "
                >
                  <span
                    v-if="draftStatus === option.key"
                    class="h-[7px] w-[7px] rounded-full bg-white"
                  />
                </span>
              </button>
            </div>

            <div class="my-4 h-px bg-outline-gray-1" />

            <!-- TRAVEL DATE -->
            <p class="text-xs font-semibold uppercase tracking-wide text-ink-gray-5">
              Travel date
            </p>
            <div class="mt-2.5 flex h-[44px] rounded-[12px] bg-surface-gray-2 p-[3px]">
              <button
                v-for="preset in datePresets"
                :key="preset.key"
                type="button"
                class="flex-1 rounded-[9px] text-[12px] transition"
                :class="
                  draftDate === preset.key
                    ? 'bg-white font-semibold text-ink-blue-7 shadow-sm'
                    : 'font-medium text-ink-gray-5'
                "
                @click="draftDate = preset.key"
              >
                {{ preset.label }}
              </button>
            </div>

            <div v-if="draftDate === 'custom'" class="mt-3.5 grid grid-cols-2 gap-3">
              <div>
                <label class="text-[12px] text-ink-gray-5">From</label>
                <AppDatePicker
                  v-model="draftFrom"
                  class="mt-1.5"
                  trigger-variant="mobile"
                  placeholder="From date"
                />
              </div>
              <div>
                <label class="text-[12px] text-ink-gray-5">To</label>
                <AppDatePicker
                  v-model="draftTo"
                  class="mt-1.5"
                  trigger-variant="mobile"
                  :min="draftFrom || undefined"
                  placeholder="To date"
                />
              </div>
            </div>
          </div>

          <button
            type="button"
            class="mt-5 h-11 w-full shrink-0 rounded-4 bg-surface-blue-7 text-base font-semibold text-white transition active:scale-[0.99]"
            @click="applyFilters"
          >
            Apply filters
          </button>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
