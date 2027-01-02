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
  if (tone === 'green')
    return 'border-[#9FD3B5] bg-[#E9F7EF] text-[#186B42] hover:bg-[#DCEFE6]'
  if (tone === 'amber')
    return 'border-[#E8CF98] bg-[#FEF4E2] text-[#8A5C00] hover:bg-[#FDEFD6]'
  if (tone === 'red')
    return 'border-[#EDB9B4] bg-[#FDECEA] text-[#B42318] hover:bg-[#FAD9D9]'
  return 'border-[#D4D4D4] bg-[#F2F2F2] text-[#262626] hover:bg-[#E8E8E8]'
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
      plain ? '' : 'overflow-hidden rounded-[16px] border border-[#E6E6E6] bg-white shadow-[0_2px_8px_rgba(0,0,0,0.035)]',
      bounded ? 'max-h-[calc(100dvh_-_12.5rem)]' : '',
    ]"
  >
    <div
      v-if="!plain || closable"
      class="flex items-center justify-between border-b border-[#E6E6E6] px-5 py-3"
    >
      <p class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.08em] text-[#737373]">
        Travel request details
      </p>
      <button
        v-if="closable"
        type="button"
        class="flex h-8 w-8 items-center justify-center rounded-full text-[#737373] transition hover:bg-[#F7F7F7] hover:text-[#171717]"
        aria-label="Close details"
        @click="$emit('close')"
      >
        <svg
          viewBox="0 0 24 24"
          class="h-4 w-4"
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
      class="flex-1 px-5 pb-4 pt-4"
      :class="bounded ? 'min-h-0 overflow-y-auto panel-scroll' : ''"
    >
      <div class="flex flex-wrap items-center justify-between gap-2">
        <StatusBadge :state="request.workflow_state" :full="true" pill />
        <span class="text-[11px] font-medium text-[#737373]">
          {{ request.name }} · {{ request.travel_type || 'Domestic' }}
        </span>
      </div>

      <div class="mt-3 flex items-start gap-3">
        <span
          class="mt-0.5 flex h-10 w-10 shrink-0 items-center justify-center rounded-[12px] bg-[#F2F2F2] text-[#262626]"
        >
          <svg
            viewBox="0 0 20 20"
            class="h-[18px] w-[18px]"
            fill="none"
            stroke="currentColor"
            stroke-width="1.6"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <path d="M17.2 2.8 9.6 10.4" />
            <path d="m17.2 2.8-4.8 14.4-2.8-6.4-6.4-2.8 14-5.2Z" />
          </svg>
        </span>
        <div class="min-w-0">
          <p class="text-[19px] font-semibold leading-[24px] tracking-[-0.01em] text-[#171717]">
            {{ routeTitle }}
          </p>
          <p class="mt-0.5 text-[11.5px] leading-[16px] text-[#737373]">
            {{ formatDuration(request.departure_date, request.return_date) }}
          </p>
        </div>
      </div>

      <!-- Key facts -->
      <dl class="mt-4 grid grid-cols-2 gap-2.5">
        <div class="rounded-[12px] border border-[#E6E6E6] bg-[#FAFAFA] px-3 py-2.5">
          <dt class="text-[9.5px] font-semibold uppercase tracking-[0.07em] text-[#8A8A8A]">
            Employee
          </dt>
          <dd class="mt-1 truncate text-[12.5px] font-semibold leading-[17px] text-[#171717]">
            {{ toTitleCase(request.employee_name) || '—' }}
          </dd>
          <dd class="text-[10.5px] leading-[14px] text-[#737373]">
            {{ request.employee || '—' }}
          </dd>
        </div>

        <div class="rounded-[12px] border border-[#E6E6E6] bg-[#FAFAFA] px-3 py-2.5">
          <dt class="text-[9.5px] font-semibold uppercase tracking-[0.07em] text-[#8A8A8A]">
            Travel window
          </dt>
          <dd class="mt-1 text-[12px] font-semibold leading-[17px] text-[#171717]">
            {{ formatLongRange(request.departure_date, request.return_date) }}
          </dd>
          <dd class="text-[10.5px] leading-[14px] text-[#737373]">
            {{ formatDuration(request.departure_date, request.return_date) }}
          </dd>
        </div>

        <div class="rounded-[12px] border border-[#E6E6E6] bg-[#FAFAFA] px-3 py-2.5">
          <dt class="text-[9.5px] font-semibold uppercase tracking-[0.07em] text-[#8A8A8A]">
            Purpose
          </dt>
          <dd class="mt-1 text-[12.5px] font-semibold leading-[17px] text-[#171717]">
            {{ request.purpose_of_travel || '—' }}
          </dd>
        </div>

        <div class="rounded-[12px] border border-[#E6E6E6] bg-[#FAFAFA] px-3 py-2.5">
          <dt class="text-[9.5px] font-semibold uppercase tracking-[0.07em] text-[#8A8A8A]">
            Estimated cost
          </dt>
          <dd class="mt-1 text-[13px] font-semibold leading-[17px] text-[#171717]">
            {{ formatCurrency(request.estimated_travel_cost) }}
          </dd>
        </div>

        <div
          v-if="request.advance_required"
          class="col-span-2 rounded-[12px] border border-[#E6E6E6] bg-[#FAFAFA] px-3 py-2.5"
        >
          <dt class="text-[9.5px] font-semibold uppercase tracking-[0.07em] text-[#8A8A8A]">
            Advance requested
          </dt>
          <dd class="mt-1 text-[12px] font-medium leading-[17px] text-[#171717]">
            {{ formatCurrency(request.advance_amount) }}
            <span v-if="request.advance_justification" class="font-normal text-[#737373]">
              · {{ request.advance_justification }}
            </span>
          </dd>
        </div>

        <div
          v-if="request.deviation_requested"
          class="col-span-2 rounded-[12px] border border-[#F0DDB8] bg-[#FEF9EF] px-3 py-2.5"
        >
          <dt class="text-[9.5px] font-semibold uppercase tracking-[0.07em] text-[#9A6700]">
            Policy deviation
          </dt>
          <dd class="mt-1 text-[12px] leading-[17px] text-[#8A5C00]">
            {{ request.deviation_reason || 'Requested' }}
          </dd>
        </div>
      </dl>

      <!-- Multi-leg itinerary timeline -->
      <div v-if="itineraryLegs.length" class="mt-4">
        <div class="mb-2 flex items-center justify-between">
          <p class="text-[10px] font-semibold uppercase tracking-[0.08em] text-[#8A8A8A]">
            Travel itinerary
          </p>
          <span class="rounded-full bg-[#F3F3F3] px-2 py-0.5 text-[10px] font-semibold text-[#666666]">
            {{ itineraryLegs.length }} {{ itineraryLegs.length === 1 ? 'leg' : 'legs' }}
          </span>
        </div>

        <ol class="space-y-2">
          <li
            v-for="(leg, idx) in itineraryLegs"
            :key="leg.name || idx"
            class="rounded-[12px] border border-[#E6E6E6] bg-white px-3 py-2.5"
          >
            <div class="flex items-start justify-between gap-2">
              <p class="text-[12.5px] font-semibold leading-[17px] text-[#171717]">
                <span class="mr-1.5 inline-flex h-5 w-5 items-center justify-center rounded-full bg-[#F2F2F2] text-[10px] font-semibold text-[#262626]">
                  {{ idx + 1 }}
                </span>
                {{ leg.travel_from || '—' }} → {{ leg.travel_to || '—' }}
              </p>
              <span class="shrink-0 rounded-full bg-[#F2F2F2] px-2 py-0.5 text-[10px] font-semibold text-[#262626]">
                {{ leg.mode_of_travel || '—' }}
              </span>
            </div>

            <div class="mt-1.5 flex flex-wrap items-center justify-between gap-2 pl-6 text-[11px] text-[#737373]">
              <span>{{ formatRange(leg.departure_date, leg.arrival_date) }}</span>
              <span v-if="Number(leg.estimated_cost) > 0" class="font-semibold text-[#171717]">
                {{ formatCurrency(leg.estimated_cost) }}
              </span>
            </div>

            <p
              v-if="leg.lodging_required"
              class="ml-6 mt-1.5 inline-flex flex-wrap items-center gap-1 rounded-full bg-[#E9F7EF] px-2.5 py-0.5 text-[10px] font-semibold text-[#186B42]"
            >
              <span>Hotel: {{ leg.preferred_area_for_lodging || 'Required' }}</span>
              <span v-if="leg.check_in_date || leg.check_out_date" class="font-medium">
                · {{ formatRange(leg.check_in_date, leg.check_out_date) }}
              </span>
            </p>

            <p v-if="leg.other_details" class="ml-6 mt-1 text-[10.5px] leading-[15px] text-[#737373]">
              {{ leg.other_details }}
            </p>
          </li>
        </ol>
      </div>

      <div v-else class="mt-4 rounded-[12px] border border-[#E6E6E6] bg-[#FAFAFA] px-3 py-2.5">
        <p class="text-[9.5px] font-semibold uppercase tracking-[0.07em] text-[#8A8A8A]">
          Mode of travel
        </p>
        <p class="mt-1 text-[12.5px] font-semibold text-[#171717]">
          {{ request.mode_of_travel || '—' }}
        </p>
      </div>

      <!-- Reporting manager -->
      <div class="mt-3.5 flex items-center gap-2.5 rounded-[12px] border border-[#E6E6E6] bg-[#F7F7F7] px-3 py-2.5">
        <span class="flex h-7 w-7 shrink-0 items-center justify-center rounded-full bg-white text-[#262626]">
          <svg
            viewBox="0 0 20 20"
            class="h-3.5 w-3.5"
            fill="none"
            stroke="currentColor"
            stroke-width="1.7"
            stroke-linecap="round"
            stroke-linejoin="round"
            aria-hidden="true"
          >
            <circle cx="10" cy="7" r="3.2" />
            <path d="M4 16.5a6 6 0 0 1 12 0" />
          </svg>
        </span>
        <div class="min-w-0">
          <p class="text-[9.5px] font-semibold uppercase leading-[12px] tracking-[0.07em] text-[#8A8A8A]">
            Reporting manager
          </p>
          <p class="mt-0.5 truncate text-[12px] font-semibold leading-[16px] text-[#171717]">
            {{
              toTitleCase(travelStore.managerNames[request.reporting_manager || '']) ||
              request.reporting_manager ||
              '—'
            }}
          </p>
        </div>
      </div>

      <p
        v-if="request.approver_remarks"
        class="mt-2.5 rounded-[12px] border border-[#E6E6E6] bg-white px-3 py-2.5 text-[11.5px] leading-[17px] text-[#404040]"
      >
        <span class="mb-0.5 block text-[9.5px] font-semibold uppercase tracking-[0.07em] text-[#8A8A8A]">
          Approver remarks
        </span>
        {{ request.approver_remarks }}
      </p>
    </div>

    <div
      class="px-5 pb-4"
      :class="bounded ? 'shrink-0 border-t border-[#E6E6E6] bg-white pt-3' : 'pt-1'"
    >
      <div v-if="availableActions.length" class="mb-3">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <label
            for="desktop-approver-note"
            class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.08em] text-[#8A8A8A]"
          >
            Approver note
            <span class="font-normal normal-case tracking-normal text-[#9A9A9A]">(optional)</span>
          </label>
          <span
            v-if="awaitingMyApproval"
            class="inline-flex items-center gap-1.5 rounded-full bg-[#FEF4E2] px-2.5 py-1 text-[10px] font-semibold leading-[13px] text-[#8A5C00]"
          >
            <span class="h-[5px] w-[5px] shrink-0 rounded-full bg-[#C58A1C]" />
            Awaiting your approval
          </span>
        </div>
        <textarea
          id="desktop-approver-note"
          v-model="remarks"
          rows="2"
          placeholder="Add a note (reason required to reject)"
          class="mt-1.5 w-full resize-none rounded-[10px] border border-[#E6E6E6] bg-white px-3 py-2 text-[12px] leading-[17px] text-[#171717] placeholder:text-[#9A9A9A] transition focus:border-[#A3A3A3] focus:outline-none focus:ring-[3px] focus:ring-[#262626]/12"
        />
        <p v-if="actionError" class="mt-2 text-[11px] leading-[15px] text-[#B42318]">
          {{ actionError }}
        </p>
        <div class="mt-2.5 flex flex-wrap gap-2">
          <button
            v-for="action in availableActions"
            :key="action.action"
            type="button"
            :disabled="acting"
            class="inline-flex h-9 items-center justify-center rounded-[9px] border px-3.5 text-[11.5px] font-semibold leading-[14px] transition disabled:opacity-50"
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
        class="mb-2 flex h-10 items-center justify-center gap-2 rounded-[10px] border border-[#E6E6E6] bg-white text-[12px] font-semibold leading-[15px] text-[#171717] transition hover:bg-[#FAFAFA]"
      >
        Edit draft <span aria-hidden="true">→</span>
      </RouterLink>
      <a
        :href="deskUrl"
        class="flex h-10 items-center justify-center gap-2 rounded-[10px] bg-[#262626] text-[12px] font-semibold leading-[15px] text-white transition hover:bg-[#171717]"
      >
        Open in Desk <span aria-hidden="true">→</span>
      </a>
    </div>

    <Teleport to="body">
      <div
        v-if="confirmOpen"
        class="fixed inset-0 z-[60] flex items-end justify-center bg-[#000000]/45 p-4 backdrop-blur-[2px] sm:items-center"
        role="dialog"
        aria-modal="true"
        aria-labelledby="reject-confirm-title"
      >
        <div class="w-full max-w-sm rounded-[16px] border border-[#E6E6E6] bg-white p-5 shadow-[0_24px_60px_-20px_rgba(0,0,0,0.4)]">
          <div class="flex items-center gap-2.5">
            <span class="flex h-9 w-9 items-center justify-center rounded-full bg-[#FDECEA] text-[#B42318]">
              <svg viewBox="0 0 20 20" class="h-4 w-4" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" aria-hidden="true">
                <path d="M10 5v6M10 14v.2" />
              </svg>
            </span>
            <p
              id="reject-confirm-title"
              class="text-[15px] font-semibold leading-[20px] text-[#171717]"
            >
              Reject travel request?
            </p>
          </div>
          <p class="mt-2.5 text-[12px] leading-[18px] text-[#737373]">
            {{ request.name }} will be rejected and the employee will need to
            resubmit. Your reason will be saved in the timeline.
          </p>
          <p class="mt-3 rounded-[10px] border border-[#E6E6E6] bg-[#FAFAFA] px-3 py-2 text-[12px] leading-[17px] text-[#171717]">
            “{{ remarks.trim() }}”
          </p>
          <div class="mt-4 flex justify-end gap-2">
            <button
              type="button"
              class="inline-flex h-9 items-center rounded-[9px] border border-[#E6E6E6] bg-white px-3.5 text-[12px] font-semibold text-[#171717] transition hover:bg-[#FAFAFA]"
              @click="cancelReject"
            >
              Cancel
            </button>
            <button
              type="button"
              :disabled="acting"
              class="inline-flex h-9 items-center rounded-[9px] bg-[#B42318] px-3.5 text-[12px] font-semibold text-white transition hover:bg-[#961B12] disabled:opacity-50"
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
