<script setup lang="ts">
import { reactive, ref, watch } from 'vue'
import { MODES_OF_TRAVEL } from '../lib/travel'

export interface JourneyDraft {
  id: number
  travel_from: string
  travel_to: string
  departure_date: string
  arrival_date: string
  mode_of_travel: string
  estimated_cost: string | number
  lodging_required: boolean
  preferred_area_for_lodging: string
  check_in_date: string
  check_out_date: string
  other_details: string
  showNotes?: boolean
}

const props = defineProps<{
  open: boolean
  journey: JourneyDraft | null
  legNumber: number
  continuesFromPrev?: boolean
}>()

const emit = defineEmits<{
  'update:open': [value: boolean]
  save: [journey: JourneyDraft]
}>()

const draft = reactive<JourneyDraft>({
  id: 0,
  travel_from: '',
  travel_to: '',
  departure_date: '',
  arrival_date: '',
  mode_of_travel: 'Train',
  estimated_cost: '',
  lodging_required: false,
  preferred_area_for_lodging: '',
  check_in_date: '',
  check_out_date: '',
  other_details: '',
})

const validationError = ref('')

watch(
  () => [props.open, props.journey],
  ([isOpen]) => {
    if (isOpen && props.journey) {
      Object.assign(draft, {
        ...props.journey,
        mode_of_travel: props.journey.mode_of_travel || 'Train',
      })
      validationError.value = ''
    }
  },
  { immediate: true },
)

function close() {
  emit('update:open', false)
}

function submitJourney() {
  validationError.value = ''
  if (!draft.travel_from.trim() || !draft.travel_to.trim()) {
    validationError.value = 'Please enter both From and To locations.'
    return
  }
  if (!draft.departure_date) {
    validationError.value = 'Please choose a departure date.'
    return
  }
  if (draft.arrival_date && draft.arrival_date < draft.departure_date) {
    validationError.value = 'Arrival date cannot be before departure date.'
    return
  }
  if (!draft.mode_of_travel) {
    validationError.value = 'Please select a travel mode.'
    return
  }
  if (
    draft.lodging_required &&
    draft.check_in_date &&
    draft.check_out_date &&
    draft.check_out_date < draft.check_in_date
  ) {
    validationError.value = 'Check-out date cannot be before check-in date.'
    return
  }

  emit('save', {
    ...draft,
    travel_from: draft.travel_from.trim(),
    travel_to: draft.travel_to.trim(),
    preferred_area_for_lodging: draft.preferred_area_for_lodging.trim(),
    other_details: draft.other_details.trim(),
    showNotes: !!draft.other_details.trim(),
  })
  close()
}

const paddedNumber = () => String(props.legNumber).padStart(2, '0')
</script>

<template>
  <Teleport to="body">
    <div
      v-if="open"
      class="fixed inset-0 z-50 flex flex-col bg-white md:hidden"
      role="dialog"
      aria-modal="true"
    >
      <!-- Header -->
      <header class="flex h-14 shrink-0 items-center justify-between px-3">
        <div class="flex items-center gap-1">
          <button
            type="button"
            class="flex h-11 w-11 items-center justify-center rounded-full text-[#1D2C2C] active:bg-[#F5F8F7]"
            aria-label="Back to itinerary"
            @click="close"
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
          <h1 class="text-[22px] font-semibold text-[#1D2C2C]">
            {{ draft.travel_to ? 'Edit journey' : 'Add journey' }}
          </h1>
        </div>

        <span class="mr-2 rounded-[8px] bg-[#EAF2F1] px-3 py-1 text-[12px] font-semibold text-[#356C6D]">
          {{ paddedNumber() }}
        </span>
      </header>

      <!-- Scrollable Journey Form -->
      <div class="flex-1 space-y-4 overflow-y-auto px-5 pb-6 pt-2">
        <!-- Travel mode tiles -->
        <div>
          <label class="text-[13px] font-medium text-[#6C7B7B]">Travel mode</label>
          <div class="mt-2 grid grid-cols-3 gap-2.5">
            <button
              v-for="mode in MODES_OF_TRAVEL"
              :key="mode"
              type="button"
              class="flex h-[64px] flex-col items-center justify-center gap-1.5 rounded-[14px] transition"
              :class="
                draft.mode_of_travel === mode
                  ? 'border border-[#478384] bg-[#EAF2F1] font-semibold text-[#356C6D]'
                  : 'bg-[#F5F8F7] font-medium text-[#6C7B7B]'
              "
              @click="draft.mode_of_travel = mode"
            >
              <svg
                v-if="mode === 'Train'"
                viewBox="0 0 24 24"
                class="h-5 w-5"
                fill="none"
                stroke="currentColor"
                stroke-width="1.7"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <rect x="5" y="3" width="14" height="14" rx="3" />
                <path d="M5 11h14M9 17l-2 4M15 17l2 4" />
              </svg>
              <svg
                v-else-if="mode === 'Air'"
                viewBox="0 0 24 24"
                class="h-5 w-5"
                fill="none"
                stroke="currentColor"
                stroke-width="1.7"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path d="M17.8 19.2 16 11l3.5-3.5C21 6 21.5 4 21 3c-1-.5-3 0-4.5 1.5L13 8 4.8 6.2c-.5-.1-.9.1-1.1.5l-.3.5c-.2.5-.1 1 .3 1.3L9 12l-2 3H4l-1 1 3 2 2 3 1-1v-3l3-2 3.5 5.3c.3.4.8.5 1.3.3l.5-.2c.4-.3.6-.7.5-1.2Z" />
              </svg>
              <svg
                v-else-if="mode === 'Bus'"
                viewBox="0 0 24 24"
                class="h-5 w-5"
                fill="none"
                stroke="currentColor"
                stroke-width="1.7"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <rect x="4" y="3" width="16" height="15" rx="2" />
                <path d="M4 11h16M7 18v2M17 18v2" />
              </svg>
              <svg
                v-else
                viewBox="0 0 24 24"
                class="h-5 w-5"
                fill="none"
                stroke="currentColor"
                stroke-width="1.7"
                stroke-linecap="round"
                stroke-linejoin="round"
              >
                <path d="M5 17h14v-5l-2-5H7l-2 5v5Z" />
                <circle cx="7.5" cy="17" r="1.5" />
                <circle cx="16.5" cy="17" r="1.5" />
              </svg>
              <span class="text-[12px]">{{ mode }}</span>
            </button>
          </div>
        </div>

        <!-- From -->
        <div>
          <label class="text-[13px] font-medium text-[#6C7B7B]">From *</label>
          <div class="relative mt-1.5 flex h-12 items-center rounded-[12px] bg-[#F5F8F7] px-3.5">
            <svg
              viewBox="0 0 24 24"
              class="mr-3 h-5 w-5 shrink-0 text-[#478384]"
              fill="none"
              stroke="currentColor"
              stroke-width="1.7"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M12 21s7-5.8 7-11a7 7 0 1 0-14 0c0 5.2 7 11 7 11Z" />
              <circle cx="12" cy="10" r="2.5" />
            </svg>
            <input
              v-model="draft.travel_from"
              type="text"
              placeholder="Gondia"
              class="w-full bg-transparent text-[15px] font-medium text-[#1D2C2C] placeholder:text-[#8A96A5] focus:outline-none"
            />
          </div>
          <p v-if="continuesFromPrev" class="mt-1.5 text-[11px] text-[#6C7B7B]">
            Continues from your previous journey
          </p>
        </div>

        <!-- To -->
        <div>
          <label class="text-[13px] font-medium text-[#6C7B7B]">To *</label>
          <div class="relative mt-1.5 flex h-12 items-center rounded-[12px] bg-[#F5F8F7] px-3.5">
            <svg
              viewBox="0 0 24 24"
              class="mr-3 h-5 w-5 shrink-0 text-[#478384]"
              fill="none"
              stroke="currentColor"
              stroke-width="1.7"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="M5 12h14M13 6l6 6-6 6" />
            </svg>
            <input
              v-model="draft.travel_to"
              type="text"
              placeholder="Nagpur"
              class="w-full bg-transparent text-[15px] font-medium text-[#1D2C2C] placeholder:text-[#8A96A5] focus:outline-none"
            />
          </div>
        </div>

        <!-- Dates -->
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="text-[13px] font-medium text-[#6C7B7B]">Departure date *</label>
            <input
              v-model="draft.departure_date"
              type="date"
              class="mt-1.5 h-12 w-full rounded-[12px] bg-[#F5F8F7] px-3 text-[13px] font-medium text-[#1D2C2C] focus:outline-none focus:ring-1 focus:ring-[#478384]"
            />
          </div>
          <div>
            <label class="text-[13px] font-medium text-[#6C7B7B]">Arrival date</label>
            <input
              v-model="draft.arrival_date"
              type="date"
              :min="draft.departure_date || undefined"
              class="mt-1.5 h-12 w-full rounded-[12px] bg-[#F5F8F7] px-3 text-[13px] font-medium text-[#1D2C2C] focus:outline-none focus:ring-1 focus:ring-[#478384]"
            />
          </div>
        </div>

        <!-- Estimated cost & Hotel toggle -->
        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="text-[13px] font-medium text-[#6C7B7B]">Estimated cost</label>
            <input
              v-model="draft.estimated_cost"
              type="number"
              min="0"
              placeholder="0"
              class="mt-1.5 h-12 w-full rounded-[12px] bg-[#F5F8F7] px-3.5 text-[14px] font-medium text-[#1D2C2C] placeholder:text-[#8A96A5] focus:outline-none focus:ring-1 focus:ring-[#478384]"
            />
          </div>
          <div class="flex flex-col justify-end">
            <button
              type="button"
              class="flex h-12 w-full items-center justify-center gap-2 rounded-[12px] text-[13px] font-semibold transition"
              :class="
                draft.lodging_required
                  ? 'border border-[#478384] bg-[#EAF2F1] text-[#356C6D]'
                  : 'bg-[#F5F8F7] text-[#6C7B7B]'
              "
              @click="draft.lodging_required = !draft.lodging_required"
            >
              <span>{{ draft.lodging_required ? '✓ Hotel added' : '+ Need hotel' }}</span>
            </button>
          </div>
        </div>

        <!-- Hotel / Lodging details -->
        <div v-if="draft.lodging_required" class="space-y-3 rounded-[16px] bg-[#F5F8F7] p-3.5">
          <div>
            <label class="text-[12px] font-medium text-[#6C7B7B]">
              Preferred area / hotel
            </label>
            <input
              v-model="draft.preferred_area_for_lodging"
              type="text"
              placeholder="Near station / city center"
              class="mt-1 h-11 w-full rounded-[10px] bg-white px-3 text-[14px] text-[#1D2C2C] focus:outline-none focus:ring-1 focus:ring-[#478384]"
            />
          </div>
          <div class="grid grid-cols-2 gap-2.5">
            <div>
              <label class="text-[12px] font-medium text-[#6C7B7B]">Check-in</label>
              <input
                v-model="draft.check_in_date"
                type="date"
                class="mt-1 h-11 w-full rounded-[10px] bg-white px-2.5 text-[13px] text-[#1D2C2C] focus:outline-none"
              />
            </div>
            <div>
              <label class="text-[12px] font-medium text-[#6C7B7B]">Check-out</label>
              <input
                v-model="draft.check_out_date"
                type="date"
                :min="draft.check_in_date || undefined"
                class="mt-1 h-11 w-full rounded-[10px] bg-white px-2.5 text-[13px] text-[#1D2C2C] focus:outline-none"
              />
            </div>
          </div>
        </div>

        <!-- Notes -->
        <div>
          <div class="flex items-center justify-between">
            <label class="text-[13px] font-medium text-[#6C7B7B]">Notes</label>
            <span class="text-[11px] text-[#6C7B7B]">Optional</span>
          </div>
          <textarea
            v-model="draft.other_details"
            rows="3"
            placeholder="Pickup point, timing or travel preference"
            class="mt-1.5 w-full rounded-[12px] bg-[#F5F8F7] px-3.5 py-3 text-[14px] text-[#1D2C2C] placeholder:text-[#8A96A5] focus:outline-none focus:ring-1 focus:ring-[#478384]"
          />
        </div>

        <p
          v-if="validationError"
          class="rounded-[10px] bg-[#FDECEC] px-3 py-2 text-[12px] text-[#B43930]"
        >
          {{ validationError }}
        </p>
      </div>

      <!-- Sticky Footer -->
      <footer class="shrink-0 border-t border-[#E5ECEA] bg-white px-5 pb-[max(16px,env(safe-area-inset-bottom))] pt-4">
        <button
          type="button"
          class="h-12 w-full rounded-[12px] bg-[#3B7374] text-[16px] font-semibold text-white transition active:scale-[0.99]"
          @click="submitJourney"
        >
          Save journey
        </button>
        <p class="mt-2.5 text-center text-[12px] text-[#6C7B7B]">
          Journey {{ legNumber }} · {{ draft.travel_from || 'Start' }} → {{ draft.travel_to || 'End' }}
        </p>
      </footer>
    </div>
  </Teleport>
</template>
