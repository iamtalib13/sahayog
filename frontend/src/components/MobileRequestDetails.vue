<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { call } from 'frappe-ui'
import {
  formatCurrency,
  formatDate,
  formatDuration,
  formatRange,
  toTitleCase,
} from '../lib/format'
import {
  applyTravelWorkflow,
  errorMessage,
  getAvailableTravelActions,
  PENDING_STATES,
  refreshTravel,
  STATES,
  travelStore,
  type TravelItineraryLeg,
  type TravelRequestRow,
  type TravelWorkflowAction,
} from '../lib/travel'

const props = defineProps<{
  request: TravelRequestRow
}>()

const emit = defineEmits<{ close: [] }>()

const remarks = ref('')
const rejectOpen = ref(false)
const approveOpen = ref(false)
const acting = ref(false)
const actionError = ref('')

const state = computed(() => props.request.workflow_state || STATES.draft)
const legs = computed<TravelItineraryLeg[]>(() => props.request.itinerary || [])

const employeeName = computed(
  () =>
    toTitleCase(props.request.employee_name) ||
    props.request.employee ||
    '—',
)

const isOwnRequest = computed(() => {
  const employeeId = travelStore.employee?.name
  return employeeId
    ? props.request.employee === employeeId
    : props.request.owner === travelStore.user
})

const availableActions = computed<TravelWorkflowAction[]>(() =>
  getAvailableTravelActions(
    props.request,
    travelStore.user,
    travelStore.employee?.name || '',
    travelStore.roles,
  ),
)

const rejectAction = computed(() =>
  availableActions.value.find((action) => isRejectAction(action.action)),
)

const primaryAction = computed(() =>
  availableActions.value.find((action) => !isRejectAction(action.action)),
)

// Match the reference copy: approval buttons read "Approve" even when the
// workflow action itself is the HR-specific variant.
const primaryLabel = computed(() => {
  const action = primaryAction.value
  if (!action) return ''
  if (action.action.toLowerCase().includes('approve')) return 'Approve'
  return action.label
})

// The reference has separate detail and review screens; the same panel serves
// both, switching its header, banner and footer when the user can act on it.
const isReview = computed(() => availableActions.value.length > 0)

const awaitingMyApproval = computed(() => {
  if (!isReview.value) return false
  return PENDING_STATES.includes(state.value)
})

const headerTitle = computed(() =>
  isReview.value ? 'Review Request' : 'Request Details',
)

const journeyTitle = computed(() =>
  isOwnRequest.value && !isReview.value ? 'Your Journey' : 'Journey Itinerary',
)

// Stage-wise approval history (who actioned each stage, with their remark
// when they entered one). Read-only and best-effort: if the fetch fails the
// section simply stays hidden and the rest of the page works as before.
interface ApprovalHistoryEntry {
  stage_label: string
  decision: 'Approved' | 'Rejected'
  by: string
  remark: string | null
  at: string | null
}

const approvalHistory = ref<ApprovalHistoryEntry[]>([])

watch(
  () => props.request.name,
  async (name) => {
    approvalHistory.value = []
    if (!name) return
    const entries = await call<ApprovalHistoryEntry[]>(
      'sahayog.travel.travel_request.get_travel_approval_history',
      { name },
    ).catch(() => [])
    approvalHistory.value = entries || []
  },
  { immediate: true },
)

const pendingStageLabel = computed(() => {
  if (state.value === STATES.manager) return 'Reporting Manager'
  if (state.value === STATES.fna) return 'Accounts Manager'
  if (state.value === STATES.coo) return 'COO (Travel Policy Approver)'
  return ''
})

const journeyCountLabel = computed(() => {
  const count = legs.value.length || 1
  return `${count} ${count === 1 ? 'journey' : 'journeys'}`
})

const purpose = computed(() => props.request.purpose_of_travel || 'Business travel')

const statusLabel = computed(() => {
  if (state.value === STATES.manager) return 'Pending'
  if (state.value === STATES.fna) return 'Pending'
  if (state.value === STATES.coo) return 'Pending'
  return state.value
})

const statusPillClass = computed(() => {
  if (state.value === STATES.approved)
    return 'bg-[#E9F7EF] text-[#217344]'
  if (state.value === STATES.rejected)
    return 'bg-[#FDECEC] text-[#B43930]'
  if (state.value === STATES.draft)
    return 'bg-[#F0F2F5] text-[#596574]'
  return 'bg-[#FFF6DD] text-[#8D620C]'
})

const banner = computed(() => {
  if (state.value === STATES.approved) {
    return {
      tone: 'bg-[#E9F7EF]',
      titleClass: 'text-[#217344]',
      title: 'Request Approved',
      text: isOwnRequest.value
        ? 'Your request has been approved.'
        : `${employeeName.value} can see your decision in My Requests.`,
    }
  }
  if (state.value === STATES.rejected) {
    return {
      tone: 'bg-[#FDECEC]',
      titleClass: 'text-[#B43930]',
      title: 'Request Rejected',
      text: isOwnRequest.value
        ? 'You can revise and resubmit this request.'
        : `${employeeName.value} can see your decision in My Requests.`,
    }
  }
  if (state.value === STATES.draft) {
    return {
      tone: 'bg-[#EFF3F2]',
      titleClass: 'text-[#5B6B6B]',
      title: 'Draft Request',
      text: 'Submit this request for approval when you are ready.',
    }
  }
  if (awaitingMyApproval.value) {
    return null
  }
  const pendingFrom =
    state.value === STATES.manager
      ? `Pending from ${
          toTitleCase(
            travelStore.managerNames[props.request.reporting_manager || ''],
          ) ||
          props.request.reporting_manager ||
          'Reporting Manager'
        }`
      : state.value === STATES.fna
        ? 'Pending from Accounts Team'
        : state.value === STATES.coo
          ? 'Pending from COO'
          : 'Your request is awaiting approval.'
  return {
    tone: 'bg-surface-gray-2',
    titleClass: 'text-[#5B6B6B]',
    title: 'Request Submitted',
    text: pendingFrom,
  }
})

// Facts available in the travel doctype. The reference also shows "Traveling
// for" and "Travelers"; those fields do not exist here, so the same grid shows
// the data the request actually carries instead of inventing values.
const summaryFacts = computed(() => {
  const facts: Array<{ label: string; value: string }> = []
  if (!isOwnRequest.value) {
    facts.push({ label: 'Requested by', value: employeeName.value })
  }
  facts.push({
    label: 'Travel type',
    value: props.request.travel_type || 'Domestic',
  })
  facts.push({
    label: 'Journeys',
    value: String(legs.value.length || 1),
  })
  if (facts.length < 3) {
    facts.push({
      label: 'Est. cost',
      value: formatCurrency(props.request.estimated_travel_cost),
    })
  }
  return facts
})

// Trip-level facts the mobile screens did not show before (the desktop
// panel carries them): overall travel window, duration and reporting manager.
const tripDetails = computed(() => [
  {
    label: 'Travel dates',
    value: formatRange(props.request.departure_date, props.request.return_date),
  },
  {
    label: 'Duration',
    value: formatDuration(props.request.departure_date, props.request.return_date),
  },
  {
    label: 'Reporting manager',
    value:
      toTitleCase(travelStore.managerNames[props.request.reporting_manager || '']) ||
      props.request.reporting_manager ||
      '—',
  },
])

const notes = computed(() => {
  const items: string[] = []
  if (props.request.description) items.push(props.request.description)
  if (props.request.advance_required) {
    const amount = formatCurrency(props.request.advance_amount)
    const reason = props.request.advance_justification
    items.push(`Advance requested: ${amount}${reason ? ` · ${reason}` : ''}`)
  }
  if (props.request.deviation_requested) {
    items.push(
      `Policy deviation: ${props.request.deviation_reason || 'Requested'}`,
    )
  }
  // Approver remarks are shown inside the Approval History entry for the
  // stage that entered them, not as a separate notes box.
  return items
})

function isRejectAction(action: string): boolean {
  return action.toLowerCase().includes('reject')
}

function legDate(value?: string): string {
  if (!value) return ''
  const label = formatDate(value).replace(/\s\d{4}$/, '')
  const match = /[ T](\d{2}):(\d{2})/.exec(value)
  if (!match) return label
  if (match[1] === '00' && match[2] === '00') return label
  return `${label}, ${match[1]}:${match[2]}`
}

function modePaths(mode?: string): string[] {
  const value = (mode || '').toLowerCase()
  if (value.includes('train')) {
    return [
      'M8 3h8a3 3 0 0 1 3 3v7a3 3 0 0 1-3 3H8a3 3 0 0 1-3-3V6a3 3 0 0 1 3-3Z',
      'M9 7h6',
      'M9 11h6',
      'M8 16l-2 4',
      'M16 16l2 4',
    ]
  }
  if (value.includes('bus')) {
    return [
      'M5 6a2 2 0 0 1 2-2h10a2 2 0 0 1 2 2v8a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2Z',
      'M5 10h14',
      'M8 19v-1',
      'M16 19v-1',
      'M8 13h.01',
      'M16 13h.01',
    ]
  }
  if (value.includes('air') || value.includes('flight')) {
    return [
      'M12 2c.7 0 1.3.6 1.3 1.3v5.6l7 4v2l-7-2.2v4.3l2.4 1.8v1.6L12 19.6l-3.7 1.4v-1.6l2.4-1.8v-4.3L3.7 15.5v-2l7-4V3.3C10.7 2.6 11.3 2 12 2Z',
    ]
  }
  if (value.includes('bike')) {
    return [
      'M5.5 18.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z',
      'M18.5 18.5a3.5 3.5 0 1 0 0-7 3.5 3.5 0 0 0 0 7Z',
      'M6 15l4-6h4l3 6',
      'M9 9h5',
    ]
  }
  if (value.includes('cab') || value.includes('car') || value.includes('taxi')) {
    return [
      'M4 16v-3l2-4h12l2 4v3',
      'M4 16h16',
      'M6.5 19a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3Z',
      'M17.5 19a1.5 1.5 0 1 0 0-3 1.5 1.5 0 0 0 0 3Z',
      'M7 9h10',
    ]
  }
  return ['M4 12h16', 'M15 7l5 5-5 5']
}

function legName(leg: TravelItineraryLeg) {
  return {
    from: leg.travel_from || '—',
    to: leg.travel_to || '—',
    mode: leg.mode_of_travel || '',
    date: legDate(leg.departure_date),
    note: leg.other_details || '',
    stay:
      leg.lodging_required && (leg.preferred_area_for_lodging || leg.check_in_date)
        ? `Stay: ${leg.preferred_area_for_lodging || 'Hotel'}${
            leg.check_in_date || leg.check_out_date
              ? ` · ${formatRange(leg.check_in_date, leg.check_out_date)}`
              : ''
          }`
        : '',
  }
}

async function runPrimary() {
  const action = primaryAction.value
  if (!action || acting.value) return
  acting.value = true
  actionError.value = ''
  try {
    await applyTravelWorkflow(props.request.name, action.action, remarks.value)
    await refreshTravel()
    approveOpen.value = false
    emit('close')
  } catch (exception) {
    actionError.value = errorMessage(exception)
  } finally {
    acting.value = false
  }
}

// Approver note is only asked for on the approve confirmation sheet, after
// clicking Approve. Non-approve primary actions (e.g. Resubmit) run directly.
function onPrimaryClick() {
  const action = primaryAction.value
  if (!action) return
  if (action.action.toLowerCase().includes('approve')) {
    actionError.value = ''
    approveOpen.value = true
  } else {
    runPrimary()
  }
}

function closeApprove() {
  if (acting.value) return
  approveOpen.value = false
  actionError.value = ''
}

function openReject() {
  actionError.value = ''
  rejectOpen.value = true
}

function closeReject() {
  if (acting.value) return
  rejectOpen.value = false
  actionError.value = ''
}

async function confirmReject() {
  const action = rejectAction.value
  if (!action || acting.value) return
  if (!remarks.value.trim()) {
    actionError.value = 'Please add a reason before rejecting this request.'
    return
  }
  acting.value = true
  actionError.value = ''
  try {
    await applyTravelWorkflow(props.request.name, action.action, remarks.value)
    await refreshTravel()
    rejectOpen.value = false
    emit('close')
  } catch (exception) {
    actionError.value = errorMessage(exception)
  } finally {
    acting.value = false
  }
}
</script>

<template>
  <div class="flex h-full min-h-0 flex-col bg-white">
    <!-- Header -->
    <header
      class="flex shrink-0 items-center gap-1 px-3 pb-1.5 pt-[max(12px,env(safe-area-inset-top))]"
    >
      <button
        type="button"
        class="flex h-10 w-10 shrink-0 items-center justify-center rounded-full text-[#1D2C2C] active:bg-surface-gray-2"
        aria-label="Back"
        @click="$emit('close')"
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
      <h1 class="truncate text-[20px] font-semibold leading-[25px] text-[#1D2C2C]">
        {{ headerTitle }}
      </h1>
    </header>

    <!-- Scrollable body -->
    <div class="min-h-0 flex-1 overflow-y-auto overscroll-contain">
      <div class="space-y-3 px-4 pb-6 pt-1.5">
        <!-- State banner -->
        <div v-if="banner" class="rounded-[12px] px-3.5 py-3" :class="banner.tone">
          <p class="text-[14px] font-semibold leading-[18px]" :class="banner.titleClass">
            {{ banner.title }}
          </p>
          <p class="mt-1 text-[12px] leading-4 text-[#1D2C2C]">
            {{ banner.text }}
          </p>
        </div>

        <!-- Request summary -->
        <div class="rounded-[14px] border border-[#E5E7EB] bg-white px-3.5 py-3">
          <div class="flex items-center justify-between gap-2">
            <p class="text-[11px] font-medium leading-[14px] text-[#5B6B6B]">
              {{ request.name }}
            </p>
            <span
              class="inline-flex h-5 items-center rounded-[5px] px-1.5 text-[10px] font-medium leading-[12px]"
              :class="statusPillClass"
            >
              {{ statusLabel }}
            </span>
          </div>

          <div class="mt-2">
            <p class="text-[11px] font-medium leading-[14px] text-[#5B6B6B]">
              Travel purpose
            </p>
            <p class="mt-0.5 text-[16px] font-semibold leading-5 text-[#1D2C2C]">
              {{ purpose }}
            </p>
          </div>

          <div class="my-2 h-px bg-[#E5ECEA]" />

          <div
            class="grid gap-2.5"
            :style="{
              gridTemplateColumns: `repeat(${summaryFacts.length}, minmax(0, 1fr))`,
            }"
          >
            <div v-for="fact in summaryFacts" :key="fact.label" class="min-w-0">
              <p class="truncate text-[11px] font-medium leading-[14px] text-[#5B6B6B]">
                {{ fact.label }}
              </p>
              <p class="mt-0.5 break-words text-[13px] font-medium leading-4 text-[#1D2C2C]">
                {{ fact.value }}
              </p>
            </div>
          </div>
        </div>

        <!-- Itinerary -->
        <section class="pt-1.5">
          <div class="flex items-center justify-between gap-2">
            <h2 class="text-[15px] font-semibold leading-[19px] text-[#1D2C2C]">
              {{ journeyTitle }}
            </h2>
            <span
              class="inline-flex items-center rounded-[11px] bg-surface-gray-2 px-2.5 py-1 text-[11px] font-medium leading-[14px] text-[#5B6B6B]"
            >
              {{ journeyCountLabel }}
            </span>
          </div>

          <div class="mt-2.5 space-y-2">
            <template v-if="legs.length">
              <div
                v-for="(leg, index) in legs"
                :key="leg.name || index"
                class="rounded-[14px] border border-[#E5E7EB] bg-white px-3.5 py-3"
              >
                <p
                  class="text-[10px] font-medium uppercase leading-[12px] tracking-[0.04em] text-[#6C7B7B]"
                >
                  Journey {{ String(index + 1).padStart(2, '0') }}
                </p>

                <div class="mt-1.5 flex flex-wrap items-center gap-2.5">
                  <p class="text-[15px] font-medium leading-[19px] text-[#1D2C2C]">
                    {{ legName(leg).from }}
                  </p>
                  <svg
                    viewBox="0 0 24 24"
                    class="h-4 w-4 shrink-0"
                    fill="none"
                    stroke="#6C7B7B"
                    stroke-width="1.8"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    aria-hidden="true"
                  >
                    <path d="M4 12h15" />
                    <path d="m14 7 5 5-5 5" />
                  </svg>
                  <p class="text-[15px] font-medium leading-[19px] text-[#1D2C2C]">
                    {{ legName(leg).to }}
                  </p>
                </div>

                <div class="mt-1 flex flex-wrap items-center gap-1.5">
                  <svg
                    viewBox="0 0 24 24"
                    class="h-[15px] w-[15px] shrink-0"
                    fill="none"
                    stroke="#6C7B7B"
                    stroke-width="1.7"
                    stroke-linecap="round"
                    stroke-linejoin="round"
                    aria-hidden="true"
                  >
                    <path
                      v-for="(path, pathIndex) in modePaths(leg.mode_of_travel)"
                      :key="pathIndex"
                      :d="path"
                    />
                  </svg>
                  <span class="text-[12px] font-medium leading-4 text-[#5B6B6B]">
                    {{ legName(leg).mode || 'Travel' }}
                  </span>
                  <template v-if="legName(leg).date">
                    <span class="text-[12px] leading-4 text-[#5B6B6B]">·</span>
                    <span class="text-[12px] leading-4 text-[#5B6B6B]">
                      {{ legName(leg).date }}
                    </span>
                  </template>
                </div>

                <p
                  v-if="legName(leg).stay"
                  class="mt-1 text-[11px] font-medium leading-[14px] text-[#5B6B6B]"
                >
                  {{ legName(leg).stay }}
                </p>
                <p
                  v-if="legName(leg).note"
                  class="mt-1 text-[11px] font-normal leading-[14px] text-[#5B6B6B]"
                >
                  {{ legName(leg).note }}
                </p>
              </div>
            </template>

            <!-- Requests saved before the itinerary child table existed still
                 carry a single route on the parent document. -->
            <div v-else class="rounded-[14px] border border-[#E5E7EB] bg-white px-3.5 py-3">
              <p
                class="text-[10px] font-medium uppercase leading-[12px] tracking-[0.04em] text-[#6C7B7B]"
              >
                Journey 01
              </p>
              <div class="mt-1.5 flex flex-wrap items-center gap-2.5">
                <p class="text-[15px] font-medium leading-[19px] text-[#1D2C2C]">
                  {{ request.from_city || '—' }}
                </p>
                <svg
                  viewBox="0 0 24 24"
                  class="h-4 w-4 shrink-0"
                  fill="none"
                  stroke="#6C7B7B"
                  stroke-width="1.8"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  aria-hidden="true"
                >
                  <path d="M4 12h15" />
                  <path d="m14 7 5 5-5 5" />
                </svg>
                <p class="text-[15px] font-medium leading-[19px] text-[#1D2C2C]">
                  {{ request.to_city || '—' }}
                </p>
              </div>
              <div class="mt-1 flex flex-wrap items-center gap-1.5">
                <svg
                  viewBox="0 0 24 24"
                  class="h-[15px] w-[15px] shrink-0"
                  fill="none"
                  stroke="#6C7B7B"
                  stroke-width="1.7"
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  aria-hidden="true"
                >
                  <path
                    v-for="(path, pathIndex) in modePaths(request.mode_of_travel)"
                    :key="pathIndex"
                    :d="path"
                  />
                </svg>
                <span class="text-[12px] font-medium leading-4 text-[#5B6B6B]">
                  {{ request.mode_of_travel || 'Travel' }}
                </span>
                <template v-if="legDate(request.departure_date)">
                  <span class="text-[12px] leading-4 text-[#5B6B6B]">·</span>
                  <span class="text-[12px] leading-4 text-[#5B6B6B]">
                    {{ legDate(request.departure_date) }}
                  </span>
                </template>
              </div>
            </div>
          </div>
        </section>

        <!-- Trip facts already on the request but missing on mobile -->
        <section>
          <h2 class="text-[15px] font-semibold leading-[19px] text-[#1D2C2C]">
            Trip details
          </h2>
          <div class="mt-2.5 rounded-[14px] border border-[#E5E7EB] bg-white px-3.5 py-3">
            <div
              v-for="fact in tripDetails"
              :key="fact.label"
              class="flex items-center justify-between gap-3 py-1.5 first:pt-0 last:pb-0"
            >
              <span class="shrink-0 text-[12px] leading-4 text-[#5B6B6B]">
                {{ fact.label }}
              </span>
              <span
                class="min-w-0 truncate text-right text-[13px] font-medium leading-4 text-[#1D2C2C]"
              >
                {{ fact.value }}
              </span>
            </div>
          </div>
        </section>

        <!-- Creation-time notes (entered by the employee on the request) -->
        <section v-if="notes.length">
          <h2 class="text-[15px] font-semibold leading-[19px] text-[#1D2C2C]">
            Notes
          </h2>
          <div class="mt-2 space-y-1.5">
            <div
              v-for="(note, index) in notes"
              :key="index"
              class="rounded-[10px] border border-[#E5E7EB] bg-white px-3.5 py-2.5 text-[12px] leading-[16px] text-[#5B6B6B]"
            >
              {{ note }}
            </div>
          </div>
        </section>

        <!-- Approval history: who actioned each stage and why -->
        <section v-if="approvalHistory.length">
          <h2 class="text-[15px] font-semibold leading-[19px] text-[#1D2C2C]">
            Approval History
          </h2>
          <div class="mt-2.5 rounded-[14px] border border-[#E5E7EB] bg-white px-3.5 py-3">
            <div
              v-for="(entry, index) in approvalHistory"
              :key="index"
              class="border-b border-outline-gray-1 py-2.5 first:pt-0 last:border-b-0 last:pb-0"
            >
              <div class="flex items-center justify-between gap-2">
                <span class="text-[12px] font-medium leading-4 text-[#5B6B6B]">
                  {{ entry.stage_label }}
                </span>
                <span
                  class="text-[12px] font-semibold leading-4"
                  :class="entry.decision === 'Approved' ? 'text-[#217344]' : 'text-[#B43930]'"
                >
                  {{ entry.decision }}
                </span>
              </div>
              <p class="mt-0.5 text-[12px] leading-4 text-[#1D2C2C]">
                {{ entry.by }}
                <span v-if="entry.at" class="text-[#6C7B7B]">· {{ formatDate(entry.at) }}</span>
              </p>
              <p
                v-if="entry.remark"
                class="mt-1 text-[12px] leading-4 text-[#5B6B6B]"
              >
                “{{ entry.remark }}”
              </p>
            </div>

            <div
              v-if="pendingStageLabel"
              class="flex items-center justify-between gap-2 border-t border-outline-gray-1 pt-2.5"
              :class="approvalHistory.length ? 'mt-2.5' : 'pt-0 mt-0 border-t-0'"
            >
              <span class="text-[12px] font-medium leading-4 text-[#5B6B6B]">
                {{ pendingStageLabel }}
              </span>
              <span class="text-[12px] font-semibold leading-4 text-[#8D620C]">
                Pending
              </span>
            </div>
          </div>
        </section>

      </div>
    </div>

    <!-- Footer actions -->
    <footer
      class="shrink-0 border-t border-[#E5ECEA] bg-white px-4 pb-[max(10px,env(safe-area-inset-bottom))] pt-2.5"
    >
      <p
        v-if="actionError && !rejectOpen && !approveOpen"
        class="mb-2 text-[11px] leading-4 text-[#B43930]"
      >
        {{ actionError }}
      </p>

      <div
        v-if="rejectAction && primaryAction"
        class="flex items-center gap-2.5"
      >
        <button
          type="button"
          class="h-11 flex-1 rounded-[10px] border border-[#E7BDBB] bg-white text-[14px] font-medium leading-[18px] text-[#A43C38] active:bg-[#FDF4F3] disabled:opacity-50"
          :disabled="acting"
          @click="openReject"
        >
          Reject
        </button>
        <button
          type="button"
          class="h-11 flex-1 rounded-[10px] bg-[#1D2C2C] text-[14px] font-medium leading-[18px] text-white active:opacity-90 disabled:opacity-50"
          :disabled="acting"
          @click="onPrimaryClick"
        >
          {{ acting ? 'Please wait…' : primaryLabel }}
        </button>
      </div>

      <button
        v-else-if="primaryAction"
        type="button"
        class="h-11 w-full rounded-[10px] bg-[#1D2C2C] text-[14px] font-medium leading-[18px] text-white active:opacity-90 disabled:opacity-50"
        :disabled="acting"
        @click="onPrimaryClick"
      >
        {{ acting ? 'Please wait…' : primaryLabel }}
      </button>

      <RouterLink
        v-else-if="state === STATES.draft && isOwnRequest"
        :to="`/requests/${request.name}/edit`"
        class="flex h-11 w-full items-center justify-center rounded-[10px] bg-[#1D2C2C] text-[14px] font-medium leading-[18px] text-white active:opacity-90"
      >
        Edit Draft
      </RouterLink>

      <button
        v-else
        type="button"
        class="h-11 w-full rounded-[10px] border border-[#E5E7EB] bg-white text-[14px] font-medium leading-[18px] text-[#1D2C2C] active:bg-surface-gray-2"
        @click="$emit('close')"
      >
        {{ isOwnRequest ? 'Back to My Requests' : 'Back to Team Requests' }}
      </button>
    </footer>

    <!-- Reject sheet -->
    <Teleport to="body">
      <Transition
        enter-active-class="transition duration-200 ease-out"
        enter-from-class="translate-y-6 opacity-0"
        enter-to-class="translate-y-0 opacity-100"
        leave-active-class="transition duration-150 ease-in"
        leave-from-class="translate-y-0 opacity-100"
        leave-to-class="translate-y-6 opacity-0"
      >
        <div
          v-if="rejectOpen"
          class="fixed inset-0 z-[70] flex items-end bg-[rgba(23,32,43,0.46)]"
          role="dialog"
          aria-modal="true"
          aria-labelledby="mobile-reject-title"
          @click.self="closeReject"
        >
          <div
            class="w-full rounded-t-[20px] bg-white px-4 pb-[max(16px,env(safe-area-inset-bottom))] pt-2.5"
          >
            <div class="flex justify-center pb-2">
              <span class="h-1 w-[41px] rounded-[2px] bg-[#D7DDE5]" />
            </div>

            <div class="mt-2">
              <h2
                id="mobile-reject-title"
                class="text-[18px] font-semibold leading-[23px] text-[#1D2C2C]"
              >
                Reject Request?
              </h2>
              <p class="mt-1 text-[12px] font-medium leading-4 text-[#5B6B6B]">
                {{ request.name }} · {{ purpose }}
              </p>
            </div>

            <div class="mt-3.5">
              <div class="flex items-center justify-between gap-2">
                <label
                  for="mobile-reject-reason"
                  class="text-[13px] font-medium leading-[16px] text-[#1D2C2C]"
                >
                  Reason for rejection
                </label>
                <span class="text-[11px] font-medium leading-[14px] text-[#A43C38]">
                  Required
                </span>
              </div>
              <textarea
                id="mobile-reject-reason"
                v-model="remarks"
                rows="3"
                placeholder="Why is this request being rejected?"
                class="mt-1.5 w-full resize-none rounded-[10px] border border-[#E5E7EB] bg-white px-3 py-2.5 text-[13px] leading-[17px] text-[#1D2C2C] placeholder:text-[#6C7B7B] focus:border-[#9CA3AF] focus:outline-none"
              />
            </div>

            <p class="mt-2 text-[11px] leading-[15px] text-[#5B6B6B]">
              {{ employeeName }} will see this reason in My Requests.
            </p>

            <p
              v-if="actionError"
              class="mt-2 rounded-[10px] bg-[#FDECEC] px-3 py-2 text-[11px] leading-4 text-[#B43930]"
            >
              {{ actionError }}
            </p>

            <div class="mt-3.5 flex items-center gap-2.5">
              <button
                type="button"
                class="h-11 flex-1 rounded-[10px] border border-[#E5E7EB] bg-white text-[14px] font-medium leading-[18px] text-[#1D2C2C] active:bg-surface-gray-2 disabled:opacity-50"
                :disabled="acting"
                @click="closeReject"
              >
                Cancel
              </button>
              <button
                type="button"
                class="h-11 flex-1 rounded-[10px] bg-[#A43C38] text-[14px] font-medium leading-[18px] text-white active:opacity-90 disabled:opacity-50"
                :disabled="acting"
                @click="confirmReject"
              >
                {{ acting ? 'Rejecting…' : 'Reject Request' }}
              </button>
            </div>
          </div>
        </div>
      </Transition>
    </Teleport>

    <!-- Approve sheet (optional approver note, asked on confirm) -->
    <Teleport to="body">
      <Transition
        enter-active-class="transition duration-200 ease-out"
        enter-from-class="translate-y-6 opacity-0"
        enter-to-class="translate-y-0 opacity-100"
        leave-active-class="transition duration-150 ease-in"
        leave-from-class="translate-y-0 opacity-100"
        leave-to-class="translate-y-6 opacity-0"
      >
        <div
          v-if="approveOpen"
          class="fixed inset-0 z-[70] flex items-end bg-[rgba(23,32,43,0.46)]"
          role="dialog"
          aria-modal="true"
          aria-labelledby="mobile-approve-title"
          @click.self="closeApprove"
        >
          <div
            class="w-full rounded-t-[20px] bg-white px-4 pb-[max(16px,env(safe-area-inset-bottom))] pt-2.5"
          >
            <div class="flex justify-center pb-2">
              <span class="h-1 w-[41px] rounded-[2px] bg-[#D7DDE5]" />
            </div>

            <div class="mt-2">
              <h2
                id="mobile-approve-title"
                class="text-[18px] font-semibold leading-[23px] text-[#1D2C2C]"
              >
                Approve Request?
              </h2>
              <p class="mt-1 text-[12px] font-medium leading-4 text-[#5B6B6B]">
                {{ request.name }} · {{ purpose }}
              </p>
            </div>

            <div class="mt-3.5">
              <div class="flex items-center justify-between gap-2">
                <label
                  for="mobile-approve-note"
                  class="text-[13px] font-medium leading-[16px] text-[#1D2C2C]"
                >
                  Approver note
                </label>
                <span class="text-[11px] font-medium leading-[14px] text-[#6C7B7B]">
                  Optional
                </span>
              </div>
              <textarea
                id="mobile-approve-note"
                v-model="remarks"
                rows="3"
                placeholder="Add a note for the employee"
                class="mt-1.5 w-full resize-none rounded-[10px] border border-[#E5E7EB] bg-white px-3 py-2.5 text-[13px] leading-[17px] text-[#1D2C2C] placeholder:text-[#6C7B7B] focus:border-[#9CA3AF] focus:outline-none"
              />
            </div>

            <p class="mt-2 text-[11px] leading-[15px] text-[#5B6B6B]">
              {{ employeeName }} will see this note in My Requests.
            </p>

            <p
              v-if="actionError"
              class="mt-2 rounded-[10px] bg-[#FDECEC] px-3 py-2 text-[11px] leading-4 text-[#B43930]"
            >
              {{ actionError }}
            </p>

            <div class="mt-3.5 flex items-center gap-2.5">
              <button
                type="button"
                class="h-11 flex-1 rounded-[10px] border border-[#E5E7EB] bg-white text-[14px] font-medium leading-[18px] text-[#1D2C2C] active:bg-surface-gray-2 disabled:opacity-50"
                :disabled="acting"
                @click="closeApprove"
              >
                Cancel
              </button>
              <button
                type="button"
                class="h-11 flex-1 rounded-[10px] bg-[#1D2C2C] text-[14px] font-medium leading-[18px] text-white active:opacity-90 disabled:opacity-50"
                :disabled="acting"
                @click="runPrimary"
              >
                {{ acting ? 'Approving…' : 'Approve Request' }}
              </button>
            </div>
          </div>
        </div>
      </Transition>
    </Teleport>
  </div>
</template>
