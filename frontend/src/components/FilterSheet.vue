<script setup lang="ts">
import { ref, watch } from 'vue'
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
        class="fixed inset-0 z-50 flex items-end bg-[#1D2C2C]/35 md:hidden"
        role="dialog"
        aria-modal="true"
        @click.self="close"
      >
        <div
          class="flex max-h-[88vh] w-full flex-col rounded-t-[28px] bg-white px-5 pb-[max(20px,env(safe-area-inset-bottom))] pt-2.5 shadow-2xl"
        >
          <!-- Drag handle -->
          <div class="flex justify-center pb-3">
            <span class="h-1 w-[41px] rounded-[2px] bg-[#D7DDE5]" />
          </div>

          <!-- Title + Reset -->
          <div class="flex items-center justify-between pb-4">
            <h2 class="text-[20px] font-semibold leading-6 text-[#1D2C2C]">
              Filter requests
            </h2>
            <button
              type="button"
              class="text-[13px] font-medium text-[#356C6D]"
              @click="resetAll"
            >
              Reset
            </button>
          </div>

          <div class="flex-1 overflow-y-auto">
            <!-- STATUS -->
            <p class="text-[11px] font-semibold uppercase tracking-wide text-[#6C7B7B]">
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
                    ? 'bg-[#EDF4F3] text-[#356C6D]'
                    : 'bg-transparent text-[#465A59]'
                "
                @click="draftStatus = option.key"
              >
                <span>{{ option.label }}</span>
                <span
                  class="flex h-[17px] w-[17px] items-center justify-center rounded-full border-[1.5px]"
                  :class="
                    draftStatus === option.key
                      ? 'border-[#478384] bg-[#478384]'
                      : 'border-[#CBD3DE] bg-white'
                  "
                >
                  <span
                    v-if="draftStatus === option.key"
                    class="h-[7px] w-[7px] rounded-full bg-white"
                  />
                </span>
              </button>
            </div>

            <div class="my-4 h-px bg-[#E5ECEA]" />

            <!-- TRAVEL DATE -->
            <p class="text-[11px] font-semibold uppercase tracking-wide text-[#6C7B7B]">
              Travel date
            </p>
            <div class="mt-2.5 flex h-[44px] rounded-[12px] bg-[#EFF3F2] p-[3px]">
              <button
                v-for="preset in datePresets"
                :key="preset.key"
                type="button"
                class="flex-1 rounded-[9px] text-[12px] transition"
                :class="
                  draftDate === preset.key
                    ? 'bg-white font-semibold text-[#356C6D] shadow-sm'
                    : 'font-medium text-[#6C7B7B]'
                "
                @click="draftDate = preset.key"
              >
                {{ preset.label }}
              </button>
            </div>

            <div v-if="draftDate === 'custom'" class="mt-3.5 grid grid-cols-2 gap-3">
              <div>
                <label class="text-[12px] text-[#6C7B7B]">From</label>
                <input
                  v-model="draftFrom"
                  type="date"
                  class="mt-1.5 h-12 w-full rounded-[12px] border border-[#E5ECEA] bg-white px-3 text-[13px] font-medium text-[#1D2C2C] focus:border-[#478384] focus:outline-none"
                />
              </div>
              <div>
                <label class="text-[12px] text-[#6C7B7B]">To</label>
                <input
                  v-model="draftTo"
                  type="date"
                  :min="draftFrom || undefined"
                  class="mt-1.5 h-12 w-full rounded-[12px] border border-[#E5ECEA] bg-white px-3 text-[13px] font-medium text-[#1D2C2C] focus:border-[#478384] focus:outline-none"
                />
              </div>
            </div>
          </div>

          <button
            type="button"
            class="mt-5 h-[52px] w-full shrink-0 rounded-[14px] bg-[#3B7374] text-[16px] font-semibold text-white transition active:scale-[0.99]"
            @click="applyFilters"
          >
            Apply filters
          </button>
        </div>
      </div>
    </Transition>
  </Teleport>
</template>
