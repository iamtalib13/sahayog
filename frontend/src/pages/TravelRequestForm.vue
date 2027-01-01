<script setup lang="ts">
import { computed, onMounted, reactive, ref, watch } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { Checkbox, toast } from 'frappe-ui'
import JourneyEditorSheet, { type JourneyDraft } from '../components/JourneyEditorSheet.vue'
import AppDatePicker from '../components/AppDatePicker.vue'
import AppSelect from '../components/AppSelect.vue'
import TravelModeIcon from '../components/TravelModeIcon.vue'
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
  'h-10 w-full rounded-[10px] border border-[#E6E6E6] bg-white px-3 text-[13px] leading-[18px] text-[#171717] placeholder:text-[#9A9A9A] transition focus:border-[#A3A3A3] focus:outline-none focus:ring-[3px] focus:ring-[#262626]/12'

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
      departure_date: '',
      arrival_date: '',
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
    <header class="sticky top-0 z-20 flex items-center bg-white px-3 pb-2 pt-4">
      <div class="flex items-center gap-1">
        <button
          type="button"
          class="flex h-11 w-11 items-center justify-center rounded-full text-[#1D2C2C] active:bg-white"
          aria-label="Back to Requests"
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
        <h1 class="text-[22px] font-semibold leading-[28px] text-[#1D2C2C]">
          {{ isEdit ? 'Edit Request' : 'New Request' }}
        </h1>
      </div>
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
          <label class="text-sm font-medium text-[#1D2C2C]">Travel purpose</label>
          <AppSelect
            v-model="form.purpose_of_travel"
            class="mt-1.5"
            trigger-variant="mobile"
            :options="purposeOptions"
            placeholder="Select travel purpose"
          />
        </div>

        <div>
          <label class="text-sm font-medium text-[#1D2C2C]">Travel type</label>
          <AppSelect
            v-model="form.travel_type"
            class="mt-1.5"
            trigger-variant="mobile"
            :options="TRAVEL_TYPES"
            placeholder="Travel type"
          />
        </div>
      </section>

      <!-- Your journey -->
      <section>
        <div class="flex items-center justify-between">
          <h2 class="text-base font-semibold text-[#1D2C2C]">
            Your journey
          </h2>
          <span class="rounded-full bg-surface-gray-2 px-2.5 py-0.5 text-xs font-semibold text-ink-gray-7">
            {{ legs.length }}
          </span>
        </div>

        <div class="mt-3 space-y-2.5">
          <div
            v-for="(leg, index) in legs"
            :key="leg.id"
            class="rounded-xl border border-[#E5ECEA] bg-white p-3"
          >
            <div class="flex items-center justify-between">
              <span class="text-[10px] font-semibold uppercase tracking-wide text-[#6C7B7B]">
                JOURNEY {{ String(index + 1).padStart(2, '0') }}
              </span>
              <div class="flex items-center gap-1">
                <button
                  type="button"
                  class="flex h-8 w-8 items-center justify-center rounded-lg text-[#6C7B7B] active:bg-white"
                  aria-label="Edit Journey"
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
                  aria-label="Remove Journey"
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
              <div class="flex items-center gap-2 text-[15px] font-semibold text-[#1D2C2C]">
                <span class="truncate">{{ leg.travel_from || 'From city' }}</span>
                <svg
                  viewBox="0 0 20 20"
                  class="h-4 w-4 shrink-0 text-[#6C7B7B]"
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

              <div class="mt-2 flex flex-wrap items-center gap-1.5 text-xs">
                <span class="font-medium text-ink-gray-7">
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
            class="flex h-10 w-full items-center justify-center gap-2 rounded-lg border border-[#E5ECEA] bg-white text-sm font-semibold text-ink-gray-7 active:bg-surface-gray-2"
            @click="addMobileJourney"
          >
            <span class="text-[18px] leading-none">+</span>
            <span>Add Another Journey</span>
          </button>
        </div>
      </section>

      <!-- Advance & Deviation Toggles -->
      <section class="space-y-2.5">
        <div class="rounded-[12px] border border-[#E5ECEA] bg-white p-3.5">
          <div class="flex items-center justify-between text-[13px] font-medium text-[#1D2C2C]">
            <span>Travel advance required</span>
            <Checkbox v-model="form.advance_required" />
          </div>
          <div v-if="form.advance_required" class="mt-3 grid grid-cols-2 gap-2.5">
            <input
              v-model="form.advance_amount"
              type="number"
              min="0"
              placeholder="Amount *"
              class="h-10 rounded-lg border border-[#E5ECEA] bg-white px-3 text-sm text-[#1D2C2C] focus:outline-none"
            />
            <input
              v-model="form.advance_justification"
              type="text"
              placeholder="Justification *"
              class="h-10 rounded-lg border border-[#E5ECEA] bg-white px-3 text-sm text-[#1D2C2C] focus:outline-none"
            />
          </div>
        </div>

        <div class="rounded-[12px] border border-[#E5ECEA] bg-white p-3.5">
          <div class="flex items-center justify-between text-[13px] font-medium text-[#1D2C2C]">
            <span>Policy deviation requested</span>
            <Checkbox v-model="form.deviation_requested" />
          </div>
          <div v-if="form.deviation_requested" class="mt-3">
            <input
              v-model="form.deviation_reason"
              type="text"
              placeholder="Deviation reason *"
              class="h-10 w-full rounded-lg border border-[#E5ECEA] bg-white px-3 text-sm text-[#1D2C2C] focus:outline-none"
            />
          </div>
        </div>
      </section>

      <!-- Notes -->
      <section>
        <label class="text-sm font-medium text-[#1D2C2C]">Notes</label>
        <input
          v-model="form.description"
          type="text"
          placeholder="Optional"
          class="mt-1.5 h-10 w-full rounded-lg border border-[#E5ECEA] bg-white px-3 text-sm text-[#1D2C2C] placeholder:text-[#6C7B7B] focus:outline-none focus:ring-1 focus:ring-[#D8E2E1]"
        />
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
          class="h-10 w-[115px] shrink-0 rounded-lg border border-[#E5ECEA] bg-white text-sm font-semibold text-[#1D2C2C] active:bg-white disabled:opacity-50"
          :disabled="saving || !editable"
          @click="save(false)"
        >
          {{ saving && !submitting ? 'Saving...' : 'Save Draft' }}
        </button>
        <button
          type="button"
          class="h-10 flex-1 rounded-lg bg-[#1D2C2C] text-sm font-semibold text-white active:opacity-90 disabled:opacity-50"
          :disabled="saving || !editable"
          @click="save(true)"
        >
          {{ saving && submitting ? 'Submitting...' : 'Submit Request' }}
        </button>
      </div>
      <p class="mt-2.5 text-center text-xs text-[#6C7B7B]">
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

  <!-- Desktop / Tablet -->
  <div class="mx-auto hidden w-full max-w-[1280px] px-4 pb-10 pt-6 md:block sm:px-6 lg:px-8">
    <!-- Employee meta strip -->
    <div class="mt-5 grid gap-2.5 sm:grid-cols-3">
      <div
        class="flex items-center gap-2.5 rounded-[12px] border border-[#E6E6E6] bg-white px-3.5 py-2.5"
      >
        <span
          class="flex h-8 w-8 shrink-0 items-center justify-center rounded-[9px] bg-[#F2F2F2] text-[#262626]"
        >
          <svg viewBox="0 0 20 20" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <circle cx="10" cy="7" r="3" />
            <path d="M4.2 16.2a5.8 5.8 0 0 1 11.6 0" />
          </svg>
        </span>
        <div class="min-w-0">
          <p class="text-[9.5px] font-semibold uppercase leading-[12px] tracking-[0.07em] text-[#8A8A8A]">
            Employee
          </p>
          <p class="mt-0.5 truncate text-[12px] font-semibold leading-[16px] text-[#171717]">
            {{ employeeName || '—' }}
            <span v-if="employeeId" class="font-normal text-[#737373]"> · {{ employeeId }}</span>
          </p>
        </div>
      </div>

      <div
        class="flex items-center gap-2.5 rounded-[12px] border border-[#E6E6E6] bg-white px-3.5 py-2.5"
      >
        <span
          class="flex h-8 w-8 shrink-0 items-center justify-center rounded-[9px] bg-[#F2F2F2] text-[#262626]"
        >
          <svg viewBox="0 0 20 20" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M3.5 6.5h13v9h-13zM7 6.5V5a1.5 1.5 0 0 1 1.5-1.5h3A1.5 1.5 0 0 1 13 5v1.5" />
          </svg>
        </span>
        <div class="min-w-0">
          <p class="text-[9.5px] font-semibold uppercase leading-[12px] tracking-[0.07em] text-[#8A8A8A]">
            Department
          </p>
          <p class="mt-0.5 truncate text-[12px] font-semibold leading-[16px] text-[#171717]">
            {{ department }}
          </p>
        </div>
      </div>

      <div
        class="flex items-center gap-2.5 rounded-[12px] border px-3.5 py-2.5"
        :class="
          managerMissing
            ? 'border-[#F3C7C3] bg-[#FDECEA]'
            : 'border-[#E6E6E6] bg-white'
        "
      >
        <span
          class="flex h-8 w-8 shrink-0 items-center justify-center rounded-[9px]"
          :class="
            managerMissing
              ? 'bg-white text-[#B42318]'
              : 'bg-[#F2F2F2] text-[#262626]'
          "
        >
          <svg viewBox="0 0 20 20" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
            <path d="M10 3 4 5.4v4.2c0 3.6 2.5 6.8 6 7.5 3.5-.7 6-3.9 6-7.5V5.4L10 3Z" />
            <path d="m7.7 10 1.6 1.6 3-3.2" />
          </svg>
        </span>
        <div class="min-w-0">
          <p
            class="text-[9.5px] font-semibold uppercase leading-[12px] tracking-[0.07em]"
            :class="managerMissing ? 'text-[#B42318]' : 'text-[#8A8A8A]'"
          >
            Approver
          </p>
          <p
            class="mt-0.5 truncate text-[12px] font-semibold leading-[16px]"
            :class="managerMissing ? 'text-[#B42318]' : 'text-[#171717]'"
          >
            {{ managerName || 'Not mapped' }}
          </p>
        </div>
      </div>
    </div>

    <div
      v-if="employeeMissing || managerMissing"
      class="mt-3 flex items-start gap-2.5 rounded-[12px] border border-[#F3C7C3] bg-[#FDECEA] px-3.5 py-2.5 text-[12px] leading-[17px] text-[#B42318]"
    >
      <svg viewBox="0 0 20 20" class="mt-0.5 h-4 w-4 shrink-0" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true">
        <circle cx="10" cy="10" r="7.2" />
        <path d="M10 6.2v4.2M10 13.5v.2" />
      </svg>
      <span>
        {{
          employeeMissing
            ? 'No Employee record is linked to your user. Please contact HR.'
            : 'No Reporting Manager ("Reports To") is mapped to your Employee profile. Ask HR to set it.'
        }}
      </span>
    </div>

    <div class="mt-5 grid items-start gap-5 lg:grid-cols-[minmax(0,1fr)_336px]">
      <!-- Left column -->
      <div class="min-w-0 space-y-5">
        <!-- Trip details -->
        <section class="rounded-[16px] border border-[#E6E6E6] bg-white p-5 shadow-[0_2px_8px_rgba(0,0,0,0.035)]">
          <div class="flex items-center gap-3">
            <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-[#F2F2F2] text-[#262626]">
              <svg viewBox="0 0 20 20" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <rect x="3" y="4.2" width="14" height="12.8" rx="2" />
                <path d="M3 8.2h14M6.8 2.5v3.2M13.2 2.5v3.2" />
              </svg>
            </span>
            <div>
              <p class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.08em] text-[#737373]">
                Step 01
              </p>
              <h2 class="mt-0.5 text-[15px] font-semibold leading-[20px] text-[#171717]">
                Trip details
              </h2>
            </div>
          </div>

          <div class="mt-4 grid gap-4 sm:grid-cols-2">
            <div>
              <label class="text-[11.5px] font-semibold text-[#404040]">
                Purpose of travel *
              </label>
              <AppSelect
                v-model="form.purpose_of_travel"
                class="mt-1.5"
                :options="purposeOptions"
                placeholder="Select purpose"
              />
            </div>

            <div>
              <label class="text-[11.5px] font-semibold text-[#404040]">
                Travel type *
              </label>
              <AppSelect
                v-model="form.travel_type"
                class="mt-1.5"
                :options="TRAVEL_TYPES"
                placeholder="Travel type"
              />
            </div>

            <div class="sm:col-span-2">
              <label class="text-[11.5px] font-semibold text-[#404040]">
                Trip remarks
                <span class="font-normal text-[#9A9A9A]">(optional)</span>
              </label>
              <input
                v-model="form.description"
                type="text"
                placeholder="Meeting details or preferences"
                :class="compactInput"
                class="mt-1.5"
              />
            </div>
          </div>
        </section>

        <!-- Travel itinerary -->
        <section class="rounded-[16px] border border-[#E6E6E6] bg-white p-5 shadow-[0_2px_8px_rgba(0,0,0,0.035)]">
          <div class="flex flex-wrap items-center justify-between gap-3">
            <div class="flex items-center gap-3">
              <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-[#F2F2F2] text-[#262626]">
                <svg viewBox="0 0 20 20" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M17.2 2.8 9.6 10.4" />
                  <path d="m17.2 2.8-4.8 14.4-2.8-6.4-6.4-2.8 14-5.2Z" />
                </svg>
              </span>
              <div>
                <p class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.08em] text-[#737373]">
                  Step 02
                </p>
                <div class="mt-0.5 flex items-center gap-2">
                  <h2 class="text-[15px] font-semibold leading-[20px] text-[#171717]">
                    Travel itinerary
                  </h2>
                  <span class="rounded-full bg-[#F3F3F3] px-2 py-0.5 text-[10px] font-semibold text-[#666666]">
                    {{ legs.length }} {{ legs.length === 1 ? 'leg' : 'legs' }}
                  </span>
                </div>
              </div>
            </div>

            <button
              type="button"
              class="inline-flex h-9 items-center gap-1.5 rounded-[9px] border border-[#D4D4D4] bg-[#F7F7F7] px-3 text-[11.5px] font-semibold text-[#262626] transition hover:bg-[#F2F2F2] active:scale-[0.99]"
              @click="addLeg"
            >
              <svg viewBox="0 0 20 20" class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" aria-hidden="true">
                <path d="M10 4.5v11M4.5 10h11" />
              </svg>
              Add travel leg
            </button>
          </div>

          <div
            v-if="hasAirLeg"
            class="mt-3.5 flex items-start gap-2.5 rounded-[12px] border border-[#EBD7A6] bg-[#FEF9EF] px-3.5 py-2.5 text-[11.5px] leading-[17px] text-[#8A5C00]"
          >
            <svg viewBox="0 0 20 20" class="mt-0.5 h-4 w-4 shrink-0" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M10 2.8 4 5.2v4.3c0 3.7 2.5 6.9 6 7.7 3.5-.8 6-4 6-7.7V5.2L10 2.8Z" />
              <path d="M10 7v3.2M10 13v.2" />
            </svg>
            <span>
              Air travel requires Economy class on the lowest fare. Exceptions require a policy deviation (COO approval).
            </span>
          </div>

          <div v-if="legs.length" class="mt-4 space-y-3">
            <div
              v-for="(leg, index) in legs"
              :key="leg.id"
              class="rounded-[14px] border border-[#E6E6E6] bg-[#FBFBFB] p-4"
            >
              <div class="flex flex-wrap items-center justify-between gap-2">
                <div class="flex items-center gap-2.5">
                  <span class="flex h-6 w-6 items-center justify-center rounded-full bg-[#F2F2F2] text-[10.5px] font-semibold text-[#262626]">
                    {{ index + 1 }}
                  </span>
                  <p class="text-[12px] font-semibold leading-[16px] text-[#171717]">
                    {{ leg.travel_from || 'From' }}
                    <span class="mx-1 text-[#A3A3A3]">→</span>
                    {{ leg.travel_to || 'To' }}
                  </p>
                  <span v-if="leg.mode_of_travel" class="inline-flex items-center gap-1 rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-[#666666] ring-1 ring-inset ring-[#E6E6E6]">
                    <TravelModeIcon :mode="leg.mode_of_travel" class="h-3 w-3" />
                    {{ leg.mode_of_travel }}
                  </span>
                </div>

                <div class="flex items-center gap-1.5">
                  <button
                    type="button"
                    class="inline-flex h-8 items-center gap-1.5 rounded-[8px] border px-2.5 text-[11px] font-semibold transition"
                    :class="
                      leg.lodging_required
                        ? 'border-[#9FD3B5] bg-[#E9F7EF] text-[#186B42]'
                        : 'border-[#E6E6E6] bg-white text-[#737373] hover:border-[#D4D4D4] hover:text-[#171717]'
                    "
                    title="Toggle hotel / lodging details"
                    @click="leg.lodging_required = !leg.lodging_required"
                  >
                    <svg viewBox="0 0 20 20" class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                      <path d="M3 15.5V8.5M3 12h14v3.5M17 12V9.5a2 2 0 0 0-2-2h-5V12" />
                      <circle cx="6.5" cy="7.5" r="1.4" />
                    </svg>
                    Hotel
                  </button>
                  <button
                    type="button"
                    class="inline-flex h-8 items-center gap-1.5 rounded-[8px] border px-2.5 text-[11px] font-semibold transition"
                    :class="
                      leg.showNotes || leg.other_details
                        ? 'border-[#D4D4D4] bg-[#F2F2F2] text-[#262626]'
                        : 'border-[#E6E6E6] bg-white text-[#737373] hover:border-[#D4D4D4] hover:text-[#171717]'
                    "
                    title="Add leg notes"
                    @click="leg.showNotes = !leg.showNotes"
                  >
                    <svg viewBox="0 0 20 20" class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                      <path d="M4.5 4.5h11v8h-5.5L7 15.5v-3H4.5v-8Z" />
                    </svg>
                    Note
                  </button>
                  <button
                    type="button"
                    :disabled="legs.length <= 1"
                    class="inline-flex h-8 w-8 items-center justify-center rounded-[8px] border border-[#E6E6E6] bg-white text-[#737373] transition hover:border-[#F3C7C3] hover:bg-[#FDECEA] hover:text-[#B42318] disabled:cursor-not-allowed disabled:opacity-40"
                    title="Remove leg"
                    aria-label="Remove leg"
                    @click="removeLeg(index)"
                  >
                    <svg viewBox="0 0 20 20" class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                      <path d="M4.5 6h11M8 6V4.5h4V6M6 6l.7 9.5h6.6L14 6" />
                    </svg>
                  </button>
                </div>
              </div>

              <div class="mt-3.5">
                <label class="text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#737373]">
                  Mode of travel *
                </label>
                <div class="mt-1.5 grid grid-cols-3 gap-1.5 sm:grid-cols-6">
                  <button
                    v-for="mode in MODES_OF_TRAVEL"
                    :key="mode"
                    type="button"
                    class="flex h-[54px] flex-col items-center justify-center gap-1 rounded-[10px] border text-[10.5px] transition"
                    :class="
                      leg.mode_of_travel === mode
                        ? 'border-[#262626] bg-[#F2F2F2] font-semibold text-[#171717]'
                        : 'border-[#E6E6E6] bg-white font-medium text-[#737373] hover:border-[#D4D4D4] hover:text-[#171717]'
                    "
                    :aria-pressed="leg.mode_of_travel === mode"
                    @click="leg.mode_of_travel = mode"
                  >
                    <TravelModeIcon :mode="mode" class="h-[18px] w-[18px]" />
                    <span class="leading-none">{{ mode }}</span>
                  </button>
                </div>
              </div>

              <div class="mt-3 grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
                <div>
                  <label class="text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#737373]">
                    Travel from *
                  </label>
                  <input
                    v-model="leg.travel_from"
                    type="text"
                    placeholder="Gondia"
                    :class="compactInput"
                    class="mt-1"
                  />
                </div>
                <div>
                  <label class="text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#737373]">
                    Travel to *
                  </label>
                  <input
                    v-model="leg.travel_to"
                    type="text"
                    placeholder="Nagpur"
                    :class="compactInput"
                    class="mt-1"
                  />
                </div>
                <div>
                  <label class="text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#737373]">
                    Departure *
                  </label>
                  <AppDatePicker
                    v-model="leg.departure_date"
                    class="mt-1"
                    placeholder="Select date"
                  />
                </div>
                <div>
                  <label class="text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#737373]">
                    Arrival
                  </label>
                  <AppDatePicker
                    v-model="leg.arrival_date"
                    class="mt-1"
                    :min="leg.departure_date || undefined"
                    placeholder="Select date"
                  />
                </div>
                <div>
                  <label class="text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#737373]">
                    Estimated cost
                  </label>
                  <input
                    v-model="leg.estimated_cost"
                    type="number"
                    min="0"
                    step="1"
                    placeholder="0"
                    :class="compactInput"
                    class="mt-1"
                  />
                </div>
              </div>

              <!-- Expandable lodging & notes -->
              <div
                v-if="leg.lodging_required || leg.showNotes"
                class="mt-3.5 grid gap-3 border-t border-[#E6E6E6] pt-3.5 sm:grid-cols-3"
              >
                <template v-if="leg.lodging_required">
                  <div class="sm:col-span-3 lg:col-span-1">
                    <label class="text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#737373]">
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
                    <label class="text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#737373]">
                      Check-in date
                    </label>
                    <AppDatePicker
                      v-model="leg.check_in_date"
                      class="mt-1"
                      placeholder="Check-in"
                    />
                  </div>
                  <div>
                    <label class="text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#737373]">
                      Check-out date
                    </label>
                    <AppDatePicker
                      v-model="leg.check_out_date"
                      class="mt-1"
                      :min="leg.check_in_date || undefined"
                      placeholder="Check-out"
                    />
                  </div>
                </template>
                <div :class="leg.lodging_required ? 'sm:col-span-3' : 'sm:col-span-3'">
                  <label class="text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#737373]">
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
        </section>

        <!-- Advance & deviation -->
        <div class="grid items-start gap-5 md:grid-cols-2">
          <section class="rounded-[16px] border border-[#E6E6E6] bg-white p-5 shadow-[0_2px_8px_rgba(0,0,0,0.035)]">
            <label class="flex cursor-pointer items-start gap-3">
              <input
                v-model="form.advance_required"
                type="checkbox"
                class="mt-0.5 h-[17px] w-[17px] shrink-0 rounded-[5px] border-[#D4D4D4] text-[#262626] accent-[#262626] focus:ring-[#262626]/25"
              />
              <span class="min-w-0">
                <span class="block text-[13px] font-semibold leading-[18px] text-[#171717]">
                  Travel advance required
                </span>
                <span class="mt-0.5 block text-[11px] leading-[15px] text-[#737373]">
                  Request funds before the trip starts.
                </span>
              </span>
            </label>

            <div v-if="form.advance_required" class="mt-4 grid gap-3 sm:grid-cols-2">
              <div>
                <label class="text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#737373]">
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
                <label class="text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#737373]">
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

          <section class="rounded-[16px] border border-[#E6E6E6] bg-white p-5 shadow-[0_2px_8px_rgba(0,0,0,0.035)]">
            <label class="flex cursor-pointer items-start gap-3">
              <input
                v-model="form.deviation_requested"
                type="checkbox"
                class="mt-0.5 h-[17px] w-[17px] shrink-0 rounded-[5px] border-[#D4D4D4] text-[#262626] accent-[#262626] focus:ring-[#262626]/25"
              />
              <span class="min-w-0">
                <span class="block text-[13px] font-semibold leading-[18px] text-[#171717]">
                  Policy deviation requested
                </span>
                <span class="mt-0.5 block text-[11px] leading-[15px] text-[#737373]">
                  Requires additional approval from the policy approver.
                </span>
              </span>
            </label>

            <div v-if="form.deviation_requested" class="mt-4">
              <label class="text-[10.5px] font-semibold uppercase tracking-[0.04em] text-[#737373]">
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
      </div>

      <!-- Right sticky summary rail -->
      <aside class="space-y-4 lg:sticky lg:top-[88px]">
        <section class="overflow-hidden rounded-[16px] border border-[#E6E6E6] bg-white shadow-[0_2px_8px_rgba(0,0,0,0.035)]">
          <div class="border-b border-[#E6E6E6] bg-[#FAFAFA] px-5 py-4">
            <p class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.08em] text-[#737373]">
              Request summary
            </p>
            <p class="mt-1.5 text-[16px] font-semibold leading-[21px] tracking-[-0.01em] text-[#171717]">
              {{ summaryTitle }}
            </p>
            <div class="mt-2 flex flex-wrap items-center gap-1.5">
              <span class="inline-flex items-center rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-[#262626] ring-1 ring-inset ring-[#E0E0E0]">
                {{ form.travel_type || 'Domestic' }} travel
              </span>
              <span class="inline-flex items-center rounded-full bg-white px-2 py-0.5 text-[10px] font-semibold text-[#666666] ring-1 ring-inset ring-[#E6E6E6]">
                {{ legs.length }} {{ legs.length === 1 ? 'leg' : 'legs' }}
              </span>
            </div>
          </div>

          <div class="px-5 py-4">
            <dl class="space-y-2.5 text-[11.5px]">
              <div class="flex items-start justify-between gap-3">
                <dt class="shrink-0 text-[#737373]">Employee</dt>
                <dd class="min-w-0 truncate text-right font-semibold text-[#171717]">
                  {{ employeeName || '—' }}
                </dd>
              </div>
              <div class="flex items-start justify-between gap-3">
                <dt class="shrink-0 text-[#737373]">Department</dt>
                <dd class="min-w-0 truncate text-right font-semibold text-[#171717]">
                  {{ department }}
                </dd>
              </div>
              <div class="flex items-start justify-between gap-3">
                <dt class="shrink-0 text-[#737373]">Approver</dt>
                <dd
                  class="min-w-0 truncate text-right font-semibold"
                  :class="managerMissing ? 'text-[#B42318]' : 'text-[#171717]'"
                >
                  {{ managerName || 'Not mapped' }}
                </dd>
              </div>
              <div
                v-if="form.purpose_of_travel"
                class="flex items-start justify-between gap-3"
              >
                <dt class="shrink-0 text-[#737373]">Purpose</dt>
                <dd class="min-w-0 truncate text-right font-semibold text-[#171717]">
                  {{ form.purpose_of_travel }}
                </dd>
              </div>
            </dl>

            <div class="mt-4 flex items-center justify-between gap-3 rounded-[12px] border border-[#E0E0E0] bg-[#F7F7F7] px-3.5 py-3">
              <div>
                <p class="text-[9.5px] font-semibold uppercase leading-[12px] tracking-[0.07em] text-[#737373]">
                  Total estimated cost
                </p>
                <p class="mt-1 text-[18px] font-semibold leading-[22px] text-[#171717]">
                  {{ formatCurrency(totalEstimatedCost) }}
                </p>
              </div>
              <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-white text-[#262626]">
                <svg viewBox="0 0 20 20" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                  <path d="M10 3v14M13.5 6.5H8.2a2 2 0 0 0 0 4h3.6a2 2 0 0 1 0 4H7" />
                </svg>
              </span>
            </div>

            <div class="mt-3.5 flex items-start gap-2.5 rounded-[12px] border border-[#E6E6E6] bg-white px-3 py-2.5">
              <svg viewBox="0 0 20 20" class="mt-0.5 h-4 w-4 shrink-0 text-[#262626]" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <circle cx="10" cy="10" r="7.2" />
                <path d="M10 9v4M10 6.6v.2" />
              </svg>
              <p class="text-[10.5px] leading-[15px] text-[#737373]">
                Review the travel policy before submitting. Drafts can be edited anytime.
              </p>
            </div>

            <div
              v-if="error"
              class="mt-3.5 flex items-start gap-2.5 rounded-[12px] border border-[#F3C7C3] bg-[#FDECEA] px-3 py-2.5 text-[11px] leading-[16px] text-[#B42318]"
            >
              <svg viewBox="0 0 20 20" class="mt-0.5 h-4 w-4 shrink-0" fill="none" stroke="currentColor" stroke-width="1.7" stroke-linecap="round" aria-hidden="true">
                <circle cx="10" cy="10" r="7.2" />
                <path d="M10 6.2v4.2M10 13.5v.2" />
              </svg>
              <span>{{ error }}</span>
            </div>
          </div>

          <div class="space-y-2.5 border-t border-[#E6E6E6] px-5 py-4">
            <button
              type="button"
              class="flex h-10 w-full items-center justify-center gap-2 rounded-[10px] bg-[#262626] text-[12.5px] font-semibold text-white shadow-[0_6px_16px_-8px_rgba(0,0,0,0.6)] transition hover:bg-[#171717] active:scale-[0.99] disabled:cursor-not-allowed disabled:opacity-50"
              :disabled="saving || !editable"
              @click="save(true)"
            >
              {{ saving && submitting ? 'Submitting…' : 'Submit request' }}
              <svg v-if="!(saving && submitting)" viewBox="0 0 20 20" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
                <path d="M4 10h12M11 5l5 5-5 5" />
              </svg>
            </button>
            <button
              type="button"
              class="flex h-10 w-full items-center justify-center gap-2 rounded-[10px] border border-[#E6E6E6] bg-white text-[12.5px] font-semibold text-[#171717] transition hover:border-[#D4D4D4] hover:bg-[#FAFAFA] disabled:cursor-not-allowed disabled:opacity-50"
              :disabled="saving || !editable"
              @click="save(false)"
            >
              {{ saving && !submitting ? 'Saving…' : 'Save as draft' }}
            </button>
            <button
              type="button"
              class="flex h-9 w-full items-center justify-center rounded-[10px] text-[12px] font-semibold text-[#737373] transition hover:text-[#171717]"
              @click="cancel"
            >
              Cancel
            </button>
          </div>
        </section>
      </aside>
    </div>
  </div>
</template>
