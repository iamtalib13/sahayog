<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Button, toast } from 'frappe-ui'
import JourneyEditorSheet, { type JourneyDraft } from '../components/JourneyEditorSheet.vue'
import { formatCurrency, formatDate, toTitleCase } from '../lib/format'
import {
  createTravelRequest,
  errorMessage,
  formatRouteChain,
  getEmployee,
  getTravelRequest,
  loadTravel,
  MODES_OF_TRAVEL,
  refreshTravel,
  STATES,
  submitTravelRequest,
  travelStore,
  TRAVEL_TYPES,
  type TravelItineraryLeg,
  updateTravelRequest,
} from '../lib/travel'

interface EditableLeg {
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
  showNotes: boolean
}

let legSeq = 1
function makeLeg(partial: Partial<EditableLeg> = {}): EditableLeg {
  return {
    id: legSeq++,
    travel_from: partial.travel_from || '',
    travel_to: partial.travel_to || '',
    departure_date: partial.departure_date || '',
    arrival_date: partial.arrival_date || '',
    mode_of_travel: partial.mode_of_travel || '',
    estimated_cost: partial.estimated_cost ?? '',
    lodging_required: !!partial.lodging_required,
    preferred_area_for_lodging: partial.preferred_area_for_lodging || '',
    check_in_date: partial.check_in_date || '',
    check_out_date: partial.check_out_date || '',
    other_details: partial.other_details || '',
    showNotes: !!partial.other_details,
  }
}

function datePart(value?: string | null): string {
  if (!value) return ''
  return String(value).slice(0, 10)
}

const router = useRouter()
const route = useRoute()

const editingName = computed(() => (route.params.name as string) || '')
const isEdit = computed(() => !!editingName.value)
const editable = ref(true)

const compactInput =
  'h-9 w-full rounded-[6px] border border-[#E5EAF1] bg-white px-2.5 text-[12px] leading-[15px] text-[#172B4D] placeholder:text-[#8A97A8] focus:border-[#2563EB] focus:outline-none'

const form = reactive({
  travel_type: 'Domestic',
  purpose_of_travel: '',
  advance_required: false,
  advance_amount: '' as string | number,
  advance_justification: '',
  deviation_requested: false,
  deviation_reason: '',
  description: '',
})

const legs = ref<EditableLeg[]>([makeLeg()])
const editingLegIndex = ref<number | null>(null)
const journeySheetOpen = ref(false)
const saving = ref(false)
const submitting = ref(false)
const error = ref('')
const managerName = ref('')

const employeeId = computed(() => travelStore.employee?.name || '')
const employeeName = computed(() =>
  toTitleCase(travelStore.employee?.employee_name),
)
const department = computed(() => travelStore.employee?.department || '—')
const managerId = computed(() => travelStore.employee?.reports_to || '')
const managerMissing = computed(
  () => !!employeeId.value && !managerId.value,
)
const employeeMissing = computed(
  () => travelStore.loaded && !employeeId.value,
)
const purposeOptions = computed(() => travelStore.purposeOptions)

const totalEstimatedCost = computed(() =>
  legs.value.reduce((sum, leg) => sum + (Number(leg.estimated_cost) || 0), 0),
)

const hasAirLeg = computed(() =>
  legs.value.some((l) => l.mode_of_travel === 'Air'),
)

const summaryTitle = computed(() => {
  const hasAny = legs.value.some((l) => l.travel_from || l.travel_to)
  if (!hasAny) return 'Your trip'
  return formatRouteChain({
    itinerary: legs.value.map((l) => ({
      travel_from: l.travel_from || '—',
      travel_to: l.travel_to || '—',
      departure_date: l.departure_date,
      mode_of_travel: l.mode_of_travel,
    })),
  })
})

onMounted(async () => {
  await loadTravel()
  await loadDraft()
})

async function loadDraft() {
  if (!isEdit.value) return
  editable.value = false
  try {
    const doc = await getTravelRequest(editingName.value)
    if (!doc) {
      error.value = 'Travel request not found.'
      return
    }
    if (doc.workflow_state && doc.workflow_state !== STATES.draft) {
      error.value = 'Only draft requests can be edited.'
      return
    }
    form.travel_type = doc.travel_type || 'Domestic'
    form.purpose_of_travel = doc.purpose_of_travel || ''
    form.advance_required = !!doc.advance_required
    form.advance_amount = doc.advance_amount != null ? doc.advance_amount : ''
    form.advance_justification = doc.advance_justification || ''
    form.deviation_requested = !!doc.deviation_requested
    form.deviation_reason = doc.deviation_reason || ''
    form.description = doc.description || ''

    if (doc.itinerary?.length) {
      legs.value = doc.itinerary.map((item: TravelItineraryLeg) =>
        makeLeg({
          travel_from: item.travel_from || '',
          travel_to: item.travel_to || '',
          departure_date: datePart(item.departure_date),
          arrival_date: datePart(item.arrival_date),
          mode_of_travel: item.mode_of_travel || '',
          estimated_cost: item.estimated_cost ?? '',
          lodging_required: !!item.lodging_required,
          preferred_area_for_lodging: item.preferred_area_for_lodging || '',
          check_in_date: datePart(item.check_in_date),
          check_out_date: datePart(item.check_out_date),
          other_details: item.other_details || '',
        }),
      )
    } else if (doc.from_city || doc.to_city) {
      // Upgrade legacy single-leg drafts smoothly into one itinerary row.
      legs.value = [
        makeLeg({
          travel_from: doc.from_city || '',
          travel_to: doc.to_city || '',
          departure_date: datePart(doc.departure_date),
          arrival_date: datePart(doc.return_date),
          mode_of_travel: doc.mode_of_travel || '',
          estimated_cost: doc.estimated_travel_cost ?? '',
        }),
      ]
    }
    editable.value = true
  } catch (exception) {
    error.value = errorMessage(exception)
  }
}

watch(
  managerId,
  async (id) => {
    if (!id) {
      managerName.value = ''
      return
    }
    const manager = await getEmployee(id)
    managerName.value = toTitleCase(manager?.employee_name) || id
  },
  { immediate: true },
)

function addLeg() {
  const prev = legs.value[legs.value.length - 1]
  legs.value.push(
    makeLeg({
      travel_from: prev?.travel_to?.trim() || '',
      departure_date: prev?.arrival_date || prev?.departure_date || '',
    }),
  )
}

function removeLeg(index: number) {
  if (legs.value.length <= 1) return
  legs.value.splice(index, 1)
}

function validate(): boolean {
  error.value = ''

  if (!employeeId.value) {
    error.value =
      'No Employee record is linked to your user. Please contact HR before creating a travel request.'
    return false
  }
  if (!managerId.value) {
    error.value =
      'No reporting manager is mapped to your Employee profile. Please ask HR to set "Reports To" before submitting a travel request.'
    return false
  }
  if (!form.purpose_of_travel) {
    error.value = 'Please select the purpose of travel.'
    return false
  }
  if (!legs.value.length) {
    error.value = 'Please add at least one travel leg.'
    return false
  }

  for (let i = 0; i < legs.value.length; i += 1) {
    const leg = legs.value[i]
    const label = `Leg ${i + 1}`
    if (!leg.travel_from.trim() || !leg.travel_to.trim()) {
      error.value = `${label}: Please enter both Travel From and Travel To cities.`
      return false
    }
    if (!leg.departure_date) {
      error.value = `${label}: Please choose a departure date.`
      return false
    }
    if (leg.arrival_date && leg.arrival_date < leg.departure_date) {
      error.value = `${label}: Arrival date cannot be before departure date.`
      return false
    }
    if (!leg.mode_of_travel) {
      error.value = `${label}: Please select a mode of travel.`
      return false
    }
    if (
      leg.lodging_required &&
      leg.check_in_date &&
      leg.check_out_date &&
      leg.check_out_date < leg.check_in_date
    ) {
      error.value = `${label}: Hotel check-out date cannot be before check-in date.`
      return false
    }
  }

  if (form.advance_required) {
    if (Number(form.advance_amount) <= 0) {
      error.value = 'Please enter an advance amount greater than zero.'
      return false
    }
    if (!form.advance_justification.trim()) {
      error.value = 'Please add a justification for the travel advance.'
      return false
    }
  }
  if (form.deviation_requested && !form.deviation_reason.trim()) {
    error.value = 'Please explain the reason for the policy deviation.'
    return false
  }
  return true
}

function buildPayload() {
  const itinerary = legs.value.map((leg) => ({
    travel_from: leg.travel_from.trim(),
    travel_to: leg.travel_to.trim(),
    departure_date: leg.departure_date,
    arrival_date: leg.arrival_date || null,
    mode_of_travel: leg.mode_of_travel,
    estimated_cost: Number(leg.estimated_cost) || 0,
    lodging_required: leg.lodging_required ? 1 : 0,
    preferred_area_for_lodging: leg.lodging_required
      ? leg.preferred_area_for_lodging.trim()
      : '',
    check_in_date: leg.lodging_required ? leg.check_in_date || null : null,
    check_out_date: leg.lodging_required ? leg.check_out_date || null : null,
    other_details: leg.other_details.trim(),
  }))

  return {
    employee: employeeId.value,
    travel_type: form.travel_type,
    purpose_of_travel: form.purpose_of_travel,
    reporting_manager: managerId.value,
    advance_required: form.advance_required ? 1 : 0,
    advance_amount: form.advance_required ? Number(form.advance_amount) || 0 : 0,
    advance_justification: form.advance_required
      ? form.advance_justification.trim()
      : '',
    deviation_requested: form.deviation_requested ? 1 : 0,
    deviation_reason: form.deviation_requested
      ? form.deviation_reason.trim()
      : '',
    description: form.description.trim(),
    itinerary,
  }
}

async function save(submit: boolean) {
  if (saving.value || !editable.value) return
  if (!validate()) return

  saving.value = true
  submitting.value = submit
  error.value = ''
  try {
    const payload = buildPayload()
    const doc = isEdit.value
      ? await updateTravelRequest(editingName.value, payload)
      : await createTravelRequest(payload)
    if (submit) {
      await submitTravelRequest(doc.name)
    }
    await refreshTravel()
    toast.success(
      submit ? 'Travel request submitted' : 'Travel request saved as draft',
      { description: `${doc.name} · ${summaryTitle.value}` },
    )
    router.push('/requests')
  } catch (exception) {
    error.value = errorMessage(exception)
    toast.error(submit ? 'Could not submit request' : 'Could not save draft', {
      description: error.value,
    })
  } finally {
    saving.value = false
    submitting.value = false
  }
}

function openMobileJourneyEditor(index: number) {
  editingLegIndex.value = index
  journeySheetOpen.value = true
}

function addMobileJourney() {
  addLeg()
  openMobileJourneyEditor(legs.value.length - 1)
}

function handleJourneySave(updated: JourneyDraft) {
  if (editingLegIndex.value === null) return
  const target = legs.value[editingLegIndex.value]
  if (!target) return
  Object.assign(target, updated)
}

const activeJourneyDraft = computed(() =>
  editingLegIndex.value !== null ? legs.value[editingLegIndex.value] || null : null,
)

function cancel() {
  router.push('/requests')
}
</script>

<template>
  <!-- Mobile: Figma Screen 4 (New travel request) + Screen 5 (Add journey sheet) -->
  <div class="flex min-h-screen flex-col bg-white pb-32 md:hidden">
    <!-- Mobile Figma Header -->
    <header class="sticky top-0 z-20 flex h-14 items-center justify-between bg-white px-3">
      <div class="flex items-center gap-1">
        <button
          type="button"
          class="flex h-11 w-11 items-center justify-center rounded-full text-[#1D2C2C] active:bg-[#F5F8F7]"
          aria-label="Back to requests"
          @click="cancel"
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
        <h1 class="text-[24px] font-semibold leading-[29px] text-[#1D2C2C]">
          {{ isEdit ? 'Edit request' : 'New request' }}
        </h1>
      </div>

      <span class="mr-2 rounded-[8px] bg-[#EFF3F2] px-3.5 py-1.5 text-[12px] font-medium text-[#6C7B7B]">
        Draft
      </span>
    </header>

    <div class="space-y-5 px-5 pt-2">
      <div
        v-if="employeeMissing || managerMissing"
        class="rounded-[12px] bg-[#FDECEC] px-3.5 py-2.5 text-xs text-[#B43930]"
      >
        {{
          employeeMissing
            ? 'No Employee record is linked to your user. Please contact HR.'
            : 'No Reporting Manager ("Reports To") is mapped to your Employee profile.'
        }}
      </div>

      <!-- Request details -->
      <section class="space-y-4">
        <div>
          <label class="text-[13px] font-medium text-[#6C7B7B]">Travel purpose *</label>
          <div class="relative mt-1.5">
            <select
              v-model="form.purpose_of_travel"
              class="h-12 w-full appearance-none rounded-[12px] bg-[#F5F8F7] px-3.5 pr-9 text-[15px] font-medium text-[#1D2C2C] focus:outline-none focus:ring-1 focus:ring-[#478384]"
            >
              <option value="" disabled>Select travel purpose</option>
              <option v-for="purpose in purposeOptions" :key="purpose" :value="purpose">
                {{ purpose }}
              </option>
            </select>
            <span class="pointer-events-none absolute right-3.5 top-1/2 -translate-y-1/2 text-xs text-[#6C7B7B]">
              ⌄
            </span>
          </div>
        </div>

        <div class="grid grid-cols-2 gap-3">
          <div>
            <label class="text-[13px] font-medium text-[#6C7B7B]">Travel type</label>
            <div class="relative mt-1.5">
              <select
                v-model="form.travel_type"
                class="h-12 w-full appearance-none rounded-[12px] bg-[#F5F8F7] px-3.5 pr-8 text-[15px] font-medium text-[#1D2C2C] focus:outline-none focus:ring-1 focus:ring-[#478384]"
              >
                <option v-for="type in TRAVEL_TYPES" :key="type" :value="type">
                  {{ type }}
                </option>
              </select>
              <span class="pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-xs text-[#6C7B7B]">
                ⌄
              </span>
            </div>
          </div>

          <div>
            <label class="text-[13px] font-medium text-[#6C7B7B]">Notes</label>
            <input
              v-model="form.description"
              type="text"
              placeholder="Optional"
              class="mt-1.5 h-12 w-full rounded-[12px] bg-[#F5F8F7] px-3.5 text-[14px] text-[#1D2C2C] placeholder:text-[#6C7B7B] focus:outline-none focus:ring-1 focus:ring-[#478384]"
            />
          </div>
        </div>
      </section>

      <!-- Your journey -->
      <section>
        <div class="flex items-center justify-between">
          <h2 class="text-[18px] font-semibold leading-[22px] text-[#1D2C2C]">
            Your journey
          </h2>
          <span class="rounded-[13px] bg-[#EAF2F1] px-3 py-1 text-[12px] font-semibold text-[#356C6D]">
            {{ legs.length }}
          </span>
        </div>
        <p class="mt-1 text-[13px] text-[#6C7B7B]">
          Add each stop and choose how you’ll travel.
        </p>

        <div class="mt-3.5 space-y-3">
          <div
            v-for="(leg, index) in legs"
            :key="leg.id"
            class="rounded-[16px] bg-[#F5F8F7] p-4"
          >
            <div class="flex items-center justify-between">
              <span class="text-[10px] font-semibold uppercase tracking-wide text-[#6C7B7B]">
                JOURNEY {{ String(index + 1).padStart(2, '0') }}
              </span>
              <div class="flex items-center gap-1">
                <button
                  type="button"
                  class="flex h-8 w-8 items-center justify-center rounded-lg text-[#6C7B7B] active:bg-white"
                  aria-label="Edit journey"
                  @click="openMobileJourneyEditor(index)"
                >
                  <svg
                    viewBox="0 0 20 20"
                    class="h-4 w-4"
                    fill="none"
                    stroke="currentColor"
                    stroke-width="1.7"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                  >
                    <path d="M13.5 3.5a2.1 2.1 0 0 1 3 3L7 16l-4 1 1-4 9.5-9.5Z" />
                  </svg>
                </button>
                <button
                  v-if="legs.length > 1"
                  type="button"
                  class="flex h-8 w-8 items-center justify-center rounded-lg text-[#B43930] active:bg-white"
                  aria-label="Remove journey"
                  @click="removeLeg(index)"
                >
                  ×
                </button>
              </div>
            </div>

            <button
              type="button"
              class="mt-1.5 block w-full text-left"
              @click="openMobileJourneyEditor(index)"
            >
              <div class="flex items-center gap-2.5 text-[17px] font-semibold text-[#1D2C2C]">
                <span class="truncate">{{ leg.travel_from || 'From city' }}</span>
                <svg
                  viewBox="0 0 20 20"
                  class="h-[18px] w-[18px] shrink-0 text-[#478384]"
                  fill="none"
                  stroke="currentColor"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                >
                  <path d="M4 10h12M11 5l5 5-5 5" />
                </svg>
                <span class="truncate">{{ leg.travel_to || 'To city' }}</span>
              </div>

              <div class="mt-2.5 flex flex-wrap items-center gap-2 text-[13px]">
                <span class="font-medium text-[#356C6D]">
                  {{ leg.mode_of_travel || 'Select mode' }}
                </span>
                <span class="text-[#6C7B7B]">·</span>
                <span class="text-[#6C7B7B]">
                  {{ leg.departure_date ? formatDate(leg.departure_date) : 'Pick date' }}
                </span>
                <template v-if="Number(leg.estimated_cost) > 0">
                  <span class="text-[#6C7B7B]">·</span>
                  <span class="font-medium text-[#1D2C2C]">
                    {{ formatCurrency(leg.estimated_cost) }}
                  </span>
                </template>
                <span
                  v-if="leg.lodging_required"
                  class="rounded-md bg-[#E9F7EF] px-2 py-0.5 text-[11px] font-medium text-[#217344]"
                >
                  Hotel
                </span>
              </div>
            </button>
          </div>

          <button
            type="button"
            class="flex h-[46px] w-full items-center justify-center gap-2 rounded-[12px] border border-[#E5ECEA] bg-white text-[14px] font-semibold text-[#356C6D] active:bg-[#F5F8F7]"
            @click="addMobileJourney"
          >
            <span class="text-[18px] leading-none">+</span>
            <span>Add journey</span>
          </button>
        </div>
      </section>

      <!-- Advance & Deviation Toggles -->
      <section class="space-y-2.5">
        <div class="rounded-[12px] bg-[#F5F8F7] p-3.5">
          <label class="flex items-center justify-between text-[13px] font-medium text-[#1D2C2C]">
            <span>Travel advance required</span>
            <input
              v-model="form.advance_required"
              type="checkbox"
              class="h-4 w-4 rounded border-[#CBD3DE] text-[#3B7374] focus:ring-[#3B7374]"
            />
          </label>
          <div v-if="form.advance_required" class="mt-3 grid grid-cols-2 gap-2.5">
            <input
              v-model="form.advance_amount"
              type="number"
              min="0"
              placeholder="Amount *"
              class="h-11 rounded-[10px] bg-white px-3 text-[14px] text-[#1D2C2C] focus:outline-none"
            />
            <input
              v-model="form.advance_justification"
              type="text"
              placeholder="Justification *"
              class="h-11 rounded-[10px] bg-white px-3 text-[14px] text-[#1D2C2C] focus:outline-none"
            />
          </div>
        </div>

        <div class="rounded-[12px] bg-[#F5F8F7] p-3.5">
          <label class="flex items-center justify-between text-[13px] font-medium text-[#1D2C2C]">
            <span>Policy deviation requested</span>
            <input
              v-model="form.deviation_requested"
              type="checkbox"
              class="h-4 w-4 rounded border-[#CBD3DE] text-[#3B7374] focus:ring-[#3B7374]"
            />
          </label>
          <div v-if="form.deviation_requested" class="mt-3">
            <input
              v-model="form.deviation_reason"
              type="text"
              placeholder="Deviation reason *"
              class="h-11 w-full rounded-[10px] bg-white px-3 text-[14px] text-[#1D2C2C] focus:outline-none"
            />
          </div>
        </div>
      </section>

      <div
        v-if="error"
        class="rounded-[12px] bg-[#FDECEC] px-3.5 py-2.5 text-[12px] text-[#B43930]"
      >
        {{ error }}
      </div>
    </div>

    <!-- Mobile Sticky Footer (Figma Screen 4) -->
    <footer class="fixed inset-x-0 bottom-0 z-30 border-t border-[#E5ECEA] bg-white px-5 pb-[max(14px,env(safe-area-inset-bottom))] pt-3.5">
      <div class="flex items-center gap-2.5">
        <button
          type="button"
          class="h-12 w-[115px] shrink-0 rounded-[12px] border border-[#E5ECEA] bg-white text-[14px] font-semibold text-[#1D2C2C] active:bg-[#F5F8F7] disabled:opacity-50"
          :disabled="saving || !editable"
          @click="save(false)"
        >
          {{ saving && !submitting ? 'Saving...' : 'Save draft' }}
        </button>
        <button
          type="button"
          class="h-12 flex-1 rounded-[12px] bg-[#3B7374] text-[16px] font-semibold text-white active:opacity-90 disabled:opacity-50"
          :disabled="saving || !editable"
          @click="save(true)"
        >
          {{ saving && submitting ? 'Submitting...' : 'Submit request' }}
        </button>
      </div>
      <p class="mt-2.5 text-center text-[12px] text-[#6C7B7B]">
        {{ legs.length }} {{ legs.length === 1 ? 'journey' : 'journeys' }} ·
        {{ formatCurrency(totalEstimatedCost) }}
      </p>
    </footer>

    <JourneyEditorSheet
      v-model:open="journeySheetOpen"
      :journey="activeJourneyDraft"
      :leg-number="(editingLegIndex ?? 0) + 1"
      :continues-from-prev="(editingLegIndex ?? 0) > 0"
      @save="handleJourneySave"
    />
  </div>

  <!-- Desktop / Tablet: Compact Single-Screen Layout -->
  <div class="mx-auto hidden w-full max-w-[1260px] px-4 pb-6 pt-5 md:block sm:px-6 lg:px-8">
    <!-- Slim Desktop Title + Employee Meta Strip (zero wasted vertical space) -->
    <div class="hidden items-center justify-between gap-4 border-b border-[#E5EAF1] pb-3 md:flex">
      <h1 class="text-[20px] font-semibold leading-6 text-[#172B4D]">
        {{ isEdit ? 'Edit travel request' : 'New travel request' }}
      </h1>

      <div class="flex flex-wrap items-center gap-2 text-[11px]">
        <span class="rounded-md border border-[#E5EAF1] bg-white px-2.5 py-1 text-[#172B4D]">
          <span class="text-[#68778D]">Employee:</span>
          <strong class="ml-1 font-medium">{{ employeeName || '—' }}</strong>
          <span v-if="employeeId" class="ml-1 text-[#68778D]">({{ employeeId }})</span>
        </span>
        <span class="rounded-md border border-[#E5EAF1] bg-white px-2.5 py-1 text-[#172B4D]">
          <span class="text-[#68778D]">Dept:</span>
          <strong class="ml-1 font-medium">{{ department }}</strong>
        </span>
        <span
          class="rounded-md border px-2.5 py-1"
          :class="
            managerMissing
              ? 'border-[#F6D5D5] bg-[#FDECEC] text-[#B42318]'
              : 'border-[#E5EAF1] bg-white text-[#172B4D]'
          "
        >
          <span class="opacity-75">Approver:</span>
          <strong class="ml-1 font-medium">{{ managerName || 'Not mapped' }}</strong>
        </span>
      </div>
    </div>

    <!-- Mobile Employee Info Banner -->
    <div
      v-if="employeeMissing || managerMissing"
      class="mb-3 rounded-lg border border-[#F6D5D5] bg-[#FDECEC] px-3.5 py-2.5 text-xs text-[#B42318]"
    >
      {{
        employeeMissing
          ? 'No Employee record is linked to your user. Please contact HR.'
          : 'No Reporting Manager ("Reports To") is mapped to your Employee profile. Ask HR to set it.'
      }}
    </div>

    <div class="mt-1 space-y-3.5 md:mt-4">
      <!-- Compact Trip Metadata Card -->
        <section class="rounded-lg bg-white p-4 md:border md:border-[#E5EAF1]">
          <div class="grid gap-3 md:grid-cols-3">
            <div>
              <label class="text-[11px] font-medium text-[#172B4D]">
                Purpose of travel *
              </label>
              <div class="relative mt-1">
                <select
                  v-model="form.purpose_of_travel"
                  :class="compactInput"
                  class="appearance-none pr-7"
                >
                  <option value="" disabled>Select purpose</option>
                  <option
                    v-for="purpose in purposeOptions"
                    :key="purpose"
                    :value="purpose"
                  >
                    {{ purpose }}
                  </option>
                </select>
                <span class="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-[11px] text-[#68778D]">
                  ⌄
                </span>
              </div>
            </div>

            <div>
              <label class="text-[11px] font-medium text-[#172B4D]">
                Travel type *
              </label>
              <div class="relative mt-1">
                <select
                  v-model="form.travel_type"
                  :class="compactInput"
                  class="appearance-none pr-7"
                >
                  <option v-for="type in TRAVEL_TYPES" :key="type" :value="type">
                    {{ type }}
                  </option>
                </select>
                <span class="pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-[11px] text-[#68778D]">
                  ⌄
                </span>
              </div>
            </div>

            <div>
              <label class="text-[11px] font-medium text-[#172B4D]">
                Trip remarks (optional)
              </label>
              <input
                v-model="form.description"
                type="text"
                placeholder="Meeting details or preferences"
                :class="compactInput"
                class="mt-1"
              />
            </div>
          </div>
        </section>

        <!-- Multi-Leg Travel Itinerary Card -->
        <section class="rounded-lg bg-white p-4 md:border md:border-[#E5EAF1]">
          <div class="flex items-center justify-between gap-2">
            <div class="flex items-center gap-2">
              <h2 class="text-[14px] font-semibold text-[#172B4D]">
                Travel itinerary
              </h2>
              <span class="rounded-full bg-[#EFF5FF] px-2 py-0.5 text-[10px] font-semibold text-[#2563EB]">
                {{ legs.length }} {{ legs.length === 1 ? 'leg' : 'legs' }}
              </span>
            </div>

            <button
              type="button"
              class="inline-flex h-8 items-center gap-1 rounded-[6px] border border-[#2563EB] bg-[#EFF5FF] px-2.5 text-[11px] font-semibold text-[#2563EB] transition hover:bg-[#DCE8FF] active:scale-95"
              @click="addLeg"
            >
              <span>+ Add travel leg</span>
            </button>
          </div>

          <div
            v-if="hasAirLeg"
            class="mt-2.5 rounded-[6px] border border-[#F5DFB0] bg-[#FFF7E8] px-3 py-1.5 text-[11px] text-[#936416]"
          >
            Air travel requires Economy class on the lowest fare. Exceptions require policy deviation (COO approval).
          </div>

          <!-- Desktop Compact Single-Row Table per Leg -->
          <div class="mt-3 hidden space-y-2 md:block">
            <div
              class="grid grid-cols-[24px_1.15fr_1.15fr_126px_126px_104px_92px_auto] items-center gap-2 px-2 text-[10px] font-semibold uppercase tracking-[0.04em] text-[#68778D]"
            >
              <span>#</span>
              <span>Travel from *</span>
              <span>Travel to *</span>
              <span>Departure *</span>
              <span>Arrival</span>
              <span>Mode *</span>
              <span>Est. cost</span>
              <span class="text-right">Hotel / Actions</span>
            </div>

            <div
              v-for="(leg, index) in legs"
              :key="leg.id"
              class="rounded-[7px] border border-[#E5EAF1] bg-[#FAFBFD] p-2"
            >
              <div
                class="grid grid-cols-[24px_1.15fr_1.15fr_126px_126px_104px_92px_auto] items-center gap-2"
              >
                <span class="text-center text-[11px] font-semibold text-[#68778D]">
                  {{ index + 1 }}
                </span>
                <input
                  v-model="leg.travel_from"
                  type="text"
                  placeholder="Gondia"
                  :class="compactInput"
                />
                <input
                  v-model="leg.travel_to"
                  type="text"
                  placeholder="Nagpur"
                  :class="compactInput"
                />
                <input
                  v-model="leg.departure_date"
                  type="date"
                  :class="compactInput"
                />
                <input
                  v-model="leg.arrival_date"
                  type="date"
                  :min="leg.departure_date || undefined"
                  :class="compactInput"
                />
                <select v-model="leg.mode_of_travel" :class="compactInput">
                  <option value="" disabled>Mode</option>
                  <option v-for="mode in MODES_OF_TRAVEL" :key="mode" :value="mode">
                    {{ mode }}
                  </option>
                </select>
                <input
                  v-model="leg.estimated_cost"
                  type="number"
                  min="0"
                  step="1"
                  placeholder="0"
                  :class="compactInput"
                />
                <div class="flex items-center justify-end gap-1">
                  <button
                    type="button"
                    class="inline-flex h-8 items-center gap-1 rounded-[6px] border px-2 text-[11px] font-medium transition"
                    :class="
                      leg.lodging_required
                        ? 'border-[#2563EB] bg-[#EFF5FF] text-[#2563EB]'
                        : 'border-[#E5EAF1] bg-white text-[#68778D] hover:text-[#172B4D]'
                    "
                    title="Toggle hotel / lodging details"
                    @click="leg.lodging_required = !leg.lodging_required"
                  >
                    Hotel
                  </button>
                  <button
                    type="button"
                    class="inline-flex h-8 items-center rounded-[6px] border px-2 text-[11px] font-medium transition"
                    :class="
                      leg.showNotes || leg.other_details
                        ? 'border-[#2563EB] bg-[#EFF5FF] text-[#2563EB]'
                        : 'border-[#E5EAF1] bg-white text-[#68778D] hover:text-[#172B4D]'
                    "
                    title="Add leg notes"
                    @click="leg.showNotes = !leg.showNotes"
                  >
                    Note
                  </button>
                  <button
                    type="button"
                    :disabled="legs.length <= 1"
                    class="inline-flex h-8 w-8 items-center justify-center rounded-[6px] border border-[#E5EAF1] bg-white text-[#68778D] hover:border-[#F6D5D5] hover:bg-[#FDECEC] hover:text-[#B42318] disabled:cursor-not-allowed disabled:opacity-40"
                    title="Remove leg"
                    @click="removeLeg(index)"
                  >
                    ×
                  </button>
                </div>
              </div>

              <!-- Expandable Lodging & Notes Sub-row (collapsed by default -> zero scroll) -->
              <div
                v-if="leg.lodging_required || leg.showNotes"
                class="mt-2 grid gap-2 border-t border-[#E5EAF1] pt-2 sm:grid-cols-4"
              >
                <template v-if="leg.lodging_required">
                  <div>
                    <label class="text-[10px] font-medium text-[#68778D]">
                      Preferred area / hotel
                    </label>
                    <input
                      v-model="leg.preferred_area_for_lodging"
                      type="text"
                      placeholder="Near station / Sitabuldi"
                      :class="compactInput"
                      class="mt-1"
                    />
                  </div>
                  <div>
                    <label class="text-[10px] font-medium text-[#68778D]">
                      Check-in date
                    </label>
                    <input
                      v-model="leg.check_in_date"
                      type="date"
                      :class="compactInput"
                      class="mt-1"
                    />
                  </div>
                  <div>
                    <label class="text-[10px] font-medium text-[#68778D]">
                      Check-out date
                    </label>
                    <input
                      v-model="leg.check_out_date"
                      type="date"
                      :min="leg.check_in_date || undefined"
                      :class="compactInput"
                      class="mt-1"
                    />
                  </div>
                </template>
                <div :class="leg.lodging_required ? '' : 'sm:col-span-4'">
                  <label class="text-[10px] font-medium text-[#68778D]">
                    Other details
                  </label>
                  <input
                    v-model="leg.other_details"
                    type="text"
                    placeholder="Train/flight timing or pickup note"
                    :class="compactInput"
                    class="mt-1"
                  />
                </div>
              </div>
            </div>
          </div>

          <!-- Mobile Clean Stacked Leg Cards -->
          <div class="mt-3 space-y-3 md:hidden">
            <div
              v-for="(leg, index) in legs"
              :key="leg.id"
              class="rounded-lg border border-gray-200 bg-gray-50/70 p-3"
            >
              <div class="mb-2.5 flex items-center justify-between">
                <span class="text-xs font-semibold uppercase tracking-wide text-gray-700">
                  Leg {{ index + 1 }}
                </span>
                <button
                  v-if="legs.length > 1"
                  type="button"
                  class="text-xs font-medium text-red-600"
                  @click="removeLeg(index)"
                >
                  Remove
                </button>
              </div>

              <div class="grid grid-cols-2 gap-2.5">
                <div>
                  <label class="text-[11px] font-medium text-gray-700">From *</label>
                  <input
                    v-model="leg.travel_from"
                    type="text"
                    placeholder="Gondia"
                    :class="compactInput"
                    class="mt-1"
                  />
                </div>
                <div>
                  <label class="text-[11px] font-medium text-gray-700">To *</label>
                  <input
                    v-model="leg.travel_to"
                    type="text"
                    placeholder="Nagpur"
                    :class="compactInput"
                    class="mt-1"
                  />
                </div>
                <div>
                  <label class="text-[11px] font-medium text-gray-700">Departure *</label>
                  <input
                    v-model="leg.departure_date"
                    type="date"
                    :class="compactInput"
                    class="mt-1"
                  />
                </div>
                <div>
                  <label class="text-[11px] font-medium text-gray-700">Arrival</label>
                  <input
                    v-model="leg.arrival_date"
                    type="date"
                    :min="leg.departure_date || undefined"
                    :class="compactInput"
                    class="mt-1"
                  />
                </div>
                <div>
                  <label class="text-[11px] font-medium text-gray-700">Mode *</label>
                  <select
                    v-model="leg.mode_of_travel"
                    :class="compactInput"
                    class="mt-1"
                  >
                    <option value="" disabled>Select</option>
                    <option v-for="mode in MODES_OF_TRAVEL" :key="mode" :value="mode">
                      {{ mode }}
                    </option>
                  </select>
                </div>
                <div>
                  <label class="text-[11px] font-medium text-gray-700">Est. cost</label>
                  <input
                    v-model="leg.estimated_cost"
                    type="number"
                    min="0"
                    placeholder="0"
                    :class="compactInput"
                    class="mt-1"
                  />
                </div>
              </div>

              <div class="mt-2.5 flex items-center gap-4">
                <label class="inline-flex items-center gap-2 text-xs font-medium text-gray-700">
                  <input
                    v-model="leg.lodging_required"
                    type="checkbox"
                    class="h-4 w-4 rounded border-gray-300 text-blue-600"
                  />
                  Hotel / Lodging required
                </label>
              </div>

              <div v-if="leg.lodging_required" class="mt-2.5 grid grid-cols-2 gap-2.5">
                <div class="col-span-2">
                  <label class="text-[11px] font-medium text-gray-700">
                    Preferred area / hotel
                  </label>
                  <input
                    v-model="leg.preferred_area_for_lodging"
                    type="text"
                    placeholder="Near station / city center"
                    :class="compactInput"
                    class="mt-1"
                  />
                </div>
                <div>
                  <label class="text-[11px] font-medium text-gray-700">Check-in</label>
                  <input
                    v-model="leg.check_in_date"
                    type="date"
                    :class="compactInput"
                    class="mt-1"
                  />
                </div>
                <div>
                  <label class="text-[11px] font-medium text-gray-700">Check-out</label>
                  <input
                    v-model="leg.check_out_date"
                    type="date"
                    :min="leg.check_in_date || undefined"
                    :class="compactInput"
                    class="mt-1"
                  />
                </div>
              </div>

              <div class="mt-2.5">
                <label class="text-[11px] font-medium text-gray-700">Other details</label>
                <input
                  v-model="leg.other_details"
                  type="text"
                  placeholder="Optional timing or travel notes"
                  :class="compactInput"
                  class="mt-1"
                />
              </div>
            </div>
          </div>
        </section>

        <!-- Compact 2-Column Options Row (Advance + Policy Deviation) -->
        <div class="grid gap-3.5 md:grid-cols-2">
          <section class="rounded-lg bg-white p-3.5 md:border md:border-[#E5EAF1]">
            <label class="flex cursor-pointer items-center gap-2.5 text-[12px] font-medium text-[#172B4D]">
              <input
                v-model="form.advance_required"
                type="checkbox"
                class="h-4 w-4 rounded border-[#E5EAF1] text-[#2563EB] focus:ring-[#2563EB]"
              />
              Travel advance required
            </label>

            <div v-if="form.advance_required" class="mt-3 grid gap-2.5 sm:grid-cols-2">
              <div>
                <label class="text-[11px] font-medium text-[#172B4D]">
                  Advance amount *
                </label>
                <input
                  v-model="form.advance_amount"
                  type="number"
                  min="0"
                  step="1"
                  placeholder="0"
                  :class="compactInput"
                  class="mt-1"
                />
              </div>
              <div>
                <label class="text-[11px] font-medium text-[#172B4D]">
                  Justification *
                </label>
                <input
                  v-model="form.advance_justification"
                  type="text"
                  placeholder="Why advance is needed"
                  :class="compactInput"
                  class="mt-1"
                />
              </div>
            </div>
          </section>

          <section class="rounded-lg bg-white p-3.5 md:border md:border-[#E5EAF1]">
            <label class="flex cursor-pointer items-center gap-2.5 text-[12px] font-medium text-[#172B4D]">
              <input
                v-model="form.deviation_requested"
                type="checkbox"
                class="h-4 w-4 rounded border-[#E5EAF1] text-[#2563EB] focus:ring-[#2563EB]"
              />
              Policy deviation requested
            </label>

            <div v-if="form.deviation_requested" class="mt-3">
              <label class="text-[11px] font-medium text-[#172B4D]">
                Deviation reason *
              </label>
              <input
                v-model="form.deviation_reason"
                type="text"
                placeholder="Explain why standard policy does not apply"
                :class="compactInput"
                class="mt-1"
              />
            </div>
          </section>
        </div>

        <div
          v-if="error"
          class="rounded-[6px] border border-[#F6D5D5] bg-[#FDECEC] px-3.5 py-2.5 text-[12px] text-[#B42318]"
        >
          {{ error }}
        </div>

        <!-- Desktop Compact Action Bar -->
        <div class="hidden items-center justify-between gap-4 rounded-lg border border-[#E5EAF1] bg-white px-4 py-3 md:flex">
          <div class="flex flex-wrap items-center gap-3 text-[12px] text-[#68778D]">
            <span>
              Total est. cost:
              <strong class="ml-1 font-semibold text-[#172B4D]">
                {{ formatCurrency(totalEstimatedCost) }}
              </strong>
            </span>
          </div>

          <div class="flex items-center gap-2.5">
            <button
              type="button"
              class="inline-flex h-8 items-center rounded-[6px] px-3 text-[12px] font-medium text-[#68778D] hover:bg-[#F8FAFC] hover:text-[#172B4D]"
              @click="cancel"
            >
              Cancel
            </button>
            <Button
              variant="outline"
              size="md"
              label="Save draft"
              :loading="saving && !submitting"
              :disabled="saving || !editable"
              @click="save(false)"
            />
            <Button
              theme="blue"
              variant="solid"
              size="md"
              label="Submit request"
              icon-right="lucide-arrow-right"
              :loading="saving && submitting"
              :disabled="saving || !editable"
              @click="save(true)"
            />
          </div>
        </div>
    </div>

  </div>
</template>
