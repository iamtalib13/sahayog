<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import {
  formatCurrency,
  formatDuration,
  formatLongRange,
  formatRange,
  toTitleCase,
} from '../lib/format'
import {
  applyTravelWorkflow,
  formatRouteChain,
  getAvailableTravelActions,
  refreshTravel,
  STATES,
  travelStore,
  type TravelRequestRow,
} from '../lib/travel'
import StatusBadge from './StatusBadge.vue'

const props = withDefaults(
  defineProps<{
    request: TravelRequestRow | null
    closable?: boolean
    /** Rendered inside a dialog, which already supplies the card surface. */
    plain?: boolean
  }>(),
  { closable: false, plain: false },
)

const emit = defineEmits<{ close: [] }>()

const remarks = ref('')
const acting = ref(false)
const actionError = ref('')
const confirmOpen = ref(false)
const pendingAction = ref('')

const currentUser = computed(() => travelStore.user)
const currentEmployee = computed(() => travelStore.employee?.name || '')
const roles = computed(() => travelStore.roles)

// Desktop dialog only (plain without its own close button): cap the panel
// height so the body scrolls inside the dialog and the footer stays visible,
// instead of the whole dialog scrolling past the viewport.
const bounded = computed(() => props.plain && !props.closable)

const availableActions = computed(() =>
  getAvailableTravelActions(
    props.request,
    currentUser.value,
    currentEmployee.value,
    roles.value,
  ),
)

// Show the "awaiting you" hint only when this user can actually act on the
// request, so other approvers do not see a misleading message.
const awaitingMyApproval = computed(() => {
  const state = props.request?.workflow_state
  if (!state || state === STATES.draft || state === STATES.approved || state === STATES.rejected) {
    return false
  }
  return availableActions.value.length > 0
})

async function runAction(action: string) {
  if (!props.request || acting.value) return
  actionError.value = ''

  // Rejections must carry a reason and need explicit confirmation.
  if (isRejectAction(action)) {
    if (!remarks.value.trim()) {
      actionError.value = 'Please add a reason before rejecting this request.'
      return
    }
    pendingAction.value = action
    confirmOpen.value = true
    return
  }

  await executeAction(action)
}

async function executeAction(action: string) {
  if (!props.request || acting.value) return
  acting.value = true
  actionError.value = ''
  try {
    await applyTravelWorkflow(props.request.name, action, remarks.value)
    remarks.value = ''
    await refreshTravel()
    emit('close')
  } catch (exception) {
    actionError.value =
      (exception as { message?: string })?.message || 'Action failed'
  } finally {
    acting.value = false
  }
}

function isRejectAction(action: string): boolean {
  return action.toLowerCase().includes('reject')
}

function cancelReject() {
  confirmOpen.value = false
  pendingAction.value = ''
}

async function confirmReject() {
  const action = pendingAction.value
  confirmOpen.value = false
  pendingAction.value = ''
  if (action) await executeAction(action)
}

function actionTone(tone: string): string {
  const base = ''
  if (tone === 'green')
    return 'border-[#217344] bg-[#E9F7EF] text-[#217344] hover:bg-[#DCEFE6]'
  if (tone === 'amber')
    return 'border-[#8D620C] bg-[#FFF6DD] text-[#8D620C] hover:bg-[#FDEFD6]'
  if (tone === 'red')
    return 'border-[#B43930] bg-[#FDECEC] text-[#B43930] hover:bg-[#FAD9D9]'
  return 'border-[#3B7374] bg-[#EAF2F1] text-[#3B7374] hover:bg-[#D7E9E8]'
}
watch(
  () => props.request?.name,
  () => {
    remarks.value = ''
    actionError.value = ''
    confirmOpen.value = false
    pendingAction.value = ''
  },
)

const deskUrl = computed(() =>
  props.request ? `/app/travel-request/${props.request.name}` : '',
)

const routeTitle = computed(() =>
  props.request ? formatRouteChain(props.request) : '—',
)

const itineraryLegs = computed(() => props.request?.itinerary || [])
</script>

<template>
  <div
    v-if="request"
    class="flex flex-col"
    :class="[
      plain ? '' : 'h-full rounded-lg border border-[#E5ECEA] bg-white',
      bounded ? 'max-h-[calc(100dvh_-_12.5rem)]' : '',
    ]"
  >
    <div v-if="!plain || closable" class="flex items-center justify-between px-5 pt-4">
      <p class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.08em] text-[#6C7B7B]">
        Travel details
      </p>
      <button
        v-if="closable"
        type="button"
        class="flex h-9 w-9 items-center justify-center rounded-full text-[#6C7B7B] active:bg-[#F5F8F7] hover:bg-[#F5F8F7] sm:h-7 sm:w-7"
        aria-label="Close details"
        @click="$emit('close')"
      >
        <svg
          viewBox="0 0 24 24"
          class="h-5 w-5"
          fill="none"
          stroke="currentColor"
          stroke-width="1.8"
          stroke-linecap="round"
          stroke-linejoin="round"
        >
          <path d="M18 6 6 18M6 6l12 12" />
        </svg>
      </button>
    </div>

    <div
      class="flex-1 px-5 pb-4 pt-3"
      :class="bounded ? 'min-h-0 overflow-y-auto panel-scroll' : ''"
    >
      <div class="flex flex-wrap items-center justify-between gap-2">
        <StatusBadge :state="request.workflow_state" :full="true" />
        <span class="text-[11px] font-medium text-[#6C7B7B]">
          {{ request.name }} · {{ request.travel_type || 'Domestic' }}
        </span>
      </div>

      <p class="mt-3 text-[18px] font-semibold leading-snug text-[#1D2C2C]">
        {{ routeTitle }}
      </p>

      <div class="my-3.5 h-px bg-[#E5ECEA]" />

      <!-- Compact 2-column metadata grid (fits cleanly without excessive scrolling) -->
      <dl class="grid grid-cols-2 gap-x-4 gap-y-3">
        <div>
          <dt class="text-[9px] font-semibold uppercase tracking-[0.08em] text-[#6C7B7B]">
            Employee
          </dt>
          <dd class="mt-1 text-[12px] font-medium text-[#1D2C2C]">
            {{ toTitleCase(request.employee_name) || '—' }}
          </dd>
          <dd class="text-[10px] text-[#6C7B7B]">
            {{ request.employee || '—' }}
          </dd>
        </div>

        <div>
          <dt class="text-[9px] font-semibold uppercase tracking-[0.08em] text-[#6C7B7B]">
            Travel window
          </dt>
          <dd class="mt-1 text-[12px] font-medium text-[#1D2C2C]">
            {{ formatLongRange(request.departure_date, request.return_date) }}
          </dd>
          <dd class="text-[10px] text-[#6C7B7B]">
            {{ formatDuration(request.departure_date, request.return_date) }}
          </dd>
        </div>

        <div>
          <dt class="text-[9px] font-semibold uppercase tracking-[0.08em] text-[#6C7B7B]">
            Purpose
          </dt>
          <dd class="mt-1 text-[12px] font-medium text-[#1D2C2C]">
            {{ request.purpose_of_travel || '—' }}
          </dd>
        </div>

        <div>
          <dt class="text-[9px] font-semibold uppercase tracking-[0.08em] text-[#6C7B7B]">
            Est. total cost
          </dt>
          <dd class="mt-1 text-[12px] font-semibold text-[#1D2C2C]">
            {{ formatCurrency(request.estimated_travel_cost) }}
          </dd>
        </div>

        <div v-if="request.advance_required" class="col-span-2">
          <dt class="text-[9px] font-semibold uppercase tracking-[0.08em] text-[#6C7B7B]">
            Advance requested
          </dt>
          <dd class="mt-1 text-[12px] font-medium text-[#1D2C2C]">
            {{ formatCurrency(request.advance_amount) }}
            <span v-if="request.advance_justification" class="font-normal text-[#6C7B7B]">
              · {{ request.advance_justification }}
            </span>
          </dd>
        </div>

        <div v-if="request.deviation_requested" class="col-span-2">
          <dt class="text-[9px] font-semibold uppercase tracking-[0.08em] text-[#6C7B7B]">
            Policy deviation
          </dt>
          <dd class="mt-1 text-[12px] text-[#8D620C]">
            {{ request.deviation_reason || 'Requested' }}
          </dd>
        </div>
      </dl>

      <!-- Multi-leg Itinerary Timeline -->
      <div v-if="itineraryLegs.length" class="mt-4">
        <div class="mb-2 flex items-center justify-between">
          <p class="text-[9px] font-semibold uppercase tracking-[0.08em] text-[#6C7B7B]">
            Travel itinerary
          </p>
          <span class="text-[10px] font-medium text-[#6C7B7B]">
            {{ itineraryLegs.length }} {{ itineraryLegs.length === 1 ? 'leg' : 'legs' }}
          </span>
        </div>

        <ol class="space-y-2">
          <li
            v-for="(leg, idx) in itineraryLegs"
            :key="leg.name || idx"
            class="rounded-[6px] border border-[#E5ECEA] bg-[#F7FAF9] px-3 py-2"
          >
            <div class="flex items-start justify-between gap-2">
              <p class="text-[12px] font-semibold text-[#1D2C2C]">
                {{ idx + 1 }}. {{ leg.travel_from || '—' }} → {{ leg.travel_to || '—' }}
              </p>
              <span class="shrink-0 rounded bg-[#EAF2F1] px-1.5 py-0.5 text-[10px] font-medium text-[#3B7374]">
                {{ leg.mode_of_travel || '—' }}
              </span>
            </div>

            <div class="mt-1 flex flex-wrap items-center justify-between gap-2 text-[11px] text-[#6C7B7B]">
              <span>
                {{ formatRange(leg.departure_date, leg.arrival_date) }}
              </span>
              <span v-if="Number(leg.estimated_cost) > 0" class="font-medium text-[#1D2C2C]">
                {{ formatCurrency(leg.estimated_cost) }}
              </span>
            </div>

            <p
              v-if="leg.lodging_required"
              class="mt-1.5 inline-flex flex-wrap items-center gap-1 rounded bg-[#E9F7EF] px-2 py-0.5 text-[10px] font-medium text-[#217344]"
            >
              <span>Hotel: {{ leg.preferred_area_for_lodging || 'Required' }}</span>
              <span v-if="leg.check_in_date || leg.check_out_date">
                · {{ formatRange(leg.check_in_date, leg.check_out_date) }}
              </span>
            </p>

            <p v-if="leg.other_details" class="mt-1 text-[10px] text-[#6C7B7B]">
              {{ leg.other_details }}
            </p>
          </li>
        </ol>
      </div>

      <div v-else class="mt-4">
        <p class="text-[9px] font-semibold uppercase tracking-[0.08em] text-[#6C7B7B]">
          Mode of travel
        </p>
        <p class="mt-1 text-[12px] font-medium text-[#1D2C2C]">
          {{ request.mode_of_travel || '—' }}
        </p>
      </div>

      <div class="my-3.5 h-px bg-[#E5ECEA]" />

      <div class="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-[6px] border-l-[3px] border-[#3B7374] bg-[#EAF2F1] py-2 pl-3 pr-3">
        <span class="text-[9px] font-semibold uppercase leading-[11px] tracking-[0.08em] text-[#6C7B7B]">
          Reporting manager
        </span>
        <span class="text-[12px] font-semibold leading-[15px] text-[#1D2C2C]">
          {{
            toTitleCase(travelStore.managerNames[request.reporting_manager || '']) ||
            request.reporting_manager ||
            '—'
          }}
        </span>
      </div>
      <p v-if="request.approver_remarks" class="mt-2 text-[11px] leading-[16px] text-[#6C7B7B]">
        {{ request.approver_remarks }}
      </p>
    </div>

    <div
      class="px-5 pb-4"
      :class="bounded ? 'shrink-0 border-t border-[#E5ECEA] bg-white pt-3' : ''"
    >
      <div v-if="availableActions.length" class="mb-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <label
            for="desktop-approver-note"
            class="text-[9px] font-semibold uppercase leading-[11px] tracking-[0.08em] text-[#6C7B7B]"
          >
            Approver note
            <span class="font-normal normal-case tracking-normal text-[#6C7B7B]">(optional)</span>
          </label>
          <span
            v-if="awaitingMyApproval"
            class="inline-flex items-center gap-1 rounded-full bg-[#FFF6DD] px-2 py-0.5 text-[10px] font-medium leading-[14px] text-[#8D620C]"
          >
            <span class="h-[5px] w-[5px] shrink-0 rounded-full bg-[#8D620C]" />
            Awaiting your approval
          </span>
        </div>
        <textarea
          id="desktop-approver-note"
          v-model="remarks"
          rows="2"
          placeholder="Add a note (reason required to reject)"
          class="mt-1.5 w-full resize-none rounded-[6px] border border-[#E5ECEA] bg-white px-3 py-2 text-[12px] leading-[16px] text-[#1D2C2C] placeholder:text-[#6C7B7B] focus:border-[#3B7374] focus:outline-none"
        />
        <p v-if="actionError" class="mt-2 text-[11px] leading-[14px] text-[#B43930]">
          {{ actionError }}
        </p>
        <div class="mt-2.5 flex flex-wrap gap-2">
          <button
            v-for="action in availableActions"
            :key="action.action"
            type="button"
            :disabled="acting"
            class="inline-flex min-h-[40px] items-center justify-center rounded-[6px] border px-4 text-[12px] font-medium leading-[13px] disabled:opacity-50 sm:min-h-0 sm:h-[34px] sm:px-3 sm:text-[11px]"
            :class="actionTone(action.tone)"
            @click="runAction(action.action)"
          >
            {{ action.label }}
          </button>
        </div>
      </div>

      <RouterLink
        v-if="request.workflow_state === 'Draft'"
        :to="`/requests/${request.name}/edit`"
        class="mb-2 flex h-10 items-center justify-center gap-2 rounded-[6px] border border-[#E5ECEA] bg-white text-[12px] font-medium leading-[15px] text-[#1D2C2C] hover:bg-[#F5F8F7] sm:h-[36px]"
      >
        Edit draft <span aria-hidden="true">→</span>
      </RouterLink>
      <a
        :href="deskUrl"
        class="flex h-10 items-center justify-center gap-2 rounded-[6px] bg-[#3B7374] text-[12px] font-medium leading-[15px] text-white hover:bg-[#356C6D] sm:h-[36px]"
      >
        View travel request <span aria-hidden="true">→</span>
      </a>
    </div>

    <Teleport to="body">
      <div
        v-if="confirmOpen"
        class="fixed inset-0 z-[60] flex items-end justify-center bg-black/40 p-4 sm:items-center"
        role="dialog"
        aria-modal="true"
        aria-labelledby="reject-confirm-title"
      >
        <div class="w-full max-w-sm rounded-xl bg-white p-5 shadow-xl">
          <p
            id="reject-confirm-title"
            class="text-[15px] font-semibold leading-[19px] text-[#1D2C2C]"
          >
            Reject travel request?
          </p>
          <p class="mt-2 text-[12px] leading-[17px] text-[#6C7B7B]">
            {{ request.name }} will be rejected and the employee will need to
            resubmit. Your reason will be saved in the timeline.
          </p>
          <p
            class="mt-4 rounded-[6px] bg-[#F5F8F7] px-3 py-2 text-[12px] leading-[17px] text-[#1D2C2C]"
          >
            “{{ remarks.trim() }}”
          </p>
          <div class="mt-5 flex justify-end gap-2">
            <button
              type="button"
              class="inline-flex h-10 items-center rounded-[6px] border border-[#E5ECEA] bg-white px-4 text-[12px] font-medium leading-[15px] text-[#1D2C2C] hover:bg-[#F5F8F7]"
              @click="cancelReject"
            >
              Cancel
            </button>
            <button
              type="button"
              :disabled="acting"
              class="inline-flex h-10 items-center rounded-[6px] bg-[#B43930] px-4 text-[12px] font-medium leading-[15px] text-white hover:bg-[#9a1c13] disabled:opacity-50"
              @click="confirmReject"
            >
              Reject request
            </button>
          </div>
        </div>
      </div>
    </Teleport>
  </div>
</template>
