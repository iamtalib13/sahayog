<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { RouterLink } from 'vue-router'
import {
  formatCurrency,
  formatDuration,
  formatLongRange,
  toTitleCase,
} from '../lib/format'
import {
  applyTravelWorkflow,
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

const availableActions = computed(() => {
  const request = props.request
  if (!request) return []
  const state = request.workflow_state || STATES.draft
  const deviation = !!request.deviation_requested
  const actions: { label: string; action: string; tone: string }[] = []

  if (state === STATES.manager) {
    if (roles.value.includes('HR Manager')) {
      actions.push({
        label: 'HR approve',
        action: deviation ? 'HR Approve with Deviation' : 'HR Approve',
        tone: 'green',
      })
      actions.push({ label: 'HR reject', action: 'HR Reject', tone: 'red' })
    } else if (roles.value.includes('Employee') && currentEmployee.value && currentEmployee.value === request.reporting_manager) {
      if (deviation) {
        actions.push({
          label: 'Approve with deviation',
          action: 'Approve with Deviation',
          tone: 'amber',
        })
      } else {
        actions.push({ label: 'Approve', action: 'Approve', tone: 'green' })
      }
      actions.push({ label: 'Reject', action: 'Reject', tone: 'red' })
    }
  } else if (state === STATES.fna && roles.value.includes('Accounts Manager')) {
    actions.push({ label: 'Approve', action: 'Approve', tone: 'green' })
    actions.push({ label: 'Reject', action: 'Reject', tone: 'red' })
  } else if (state === STATES.coo && roles.value.includes('Travel Policy Approver')) {
    actions.push({
      label: 'Approve deviation',
      action: 'Approve Deviation',
      tone: 'green',
    })
    actions.push({ label: 'Reject deviation', action: 'Reject Deviation', tone: 'red' })
  } else if (state === STATES.rejected && request.owner === currentUser.value) {
    actions.push({ label: 'Resubmit', action: 'Resubmit', tone: 'blue' })
  }

  return actions
})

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
    return 'border-[#227453] bg-[#EDF8F3] text-[#227453] hover:bg-[#DCEFE6]'
  if (tone === 'amber')
    return 'border-[#B17A1E] bg-[#FFF7E8] text-[#936416] hover:bg-[#FDEFD6]'
  if (tone === 'red')
    return 'border-[#B42318] bg-[#FDECEC] text-[#B42318] hover:bg-[#FAD9D9]'
  return 'border-[#2563EB] bg-[#EFF5FF] text-[#2563EB] hover:bg-[#DCE8FF]'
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
</script>

<template>
  <div
    v-if="request"
    class="flex flex-col"
    :class="plain ? '' : 'h-full rounded-lg border border-[#E5EAF1] bg-white'"
  >
    <div class="flex items-center justify-between px-[22px] pt-[22px]">
      <p class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.08em] text-[#68778D]">
        Travel details
      </p>
      <button
        v-if="closable"
        type="button"
        class="-mr-1 flex h-9 w-9 items-center justify-center rounded-md text-[19px] leading-none text-[#68778D] hover:bg-[#F8FAFC] sm:h-7 sm:w-7"
        aria-label="Close details"
        @click="$emit('close')"
      >
        ×
      </button>
    </div>

    <div class="flex-1 px-[22px] pb-5 pt-4">
      <StatusBadge :state="request.workflow_state" :full="true" />

      <p class="mt-5 text-[22px] font-semibold leading-[27px] text-[#172B4D]">
        {{ request.from_city || '—' }} → {{ request.to_city || '—' }}
      </p>
      <p class="mt-1.5 text-[11px] leading-[13px] text-[#68778D]">
        {{ request.name }} · {{ request.travel_type || 'Domestic' }} travel
      </p>

      <div class="my-5 h-px bg-[#E5EAF1]" />

      <div>
        <p class="text-[9px] font-semibold uppercase leading-[11px] tracking-[0.08em] text-[#68778D]">
          Employee
        </p>
        <p class="mt-2 text-[12px] font-medium leading-[15px] text-[#172B4D]">
          {{ toTitleCase(request.employee_name) || '—' }}
        </p>
        <p class="mt-1 text-[10px] leading-[12px] text-[#68778D]">
          Employee ID {{ request.employee || '—' }}
        </p>
      </div>

      <div class="mt-6">
        <p class="text-[9px] font-semibold uppercase leading-[11px] tracking-[0.08em] text-[#68778D]">
          Travel dates
        </p>
        <p class="mt-2 text-[12px] font-medium leading-[15px] text-[#172B4D]">
          {{ formatLongRange(request.departure_date, request.return_date) }}
        </p>
        <p class="mt-1 text-[10px] leading-[12px] text-[#68778D]">
          {{ formatDuration(request.departure_date, request.return_date) }}
        </p>
      </div>

      <div class="mt-6">
        <p class="text-[9px] font-semibold uppercase leading-[11px] tracking-[0.08em] text-[#68778D]">
          Purpose of travel
        </p>
        <p class="mt-2 text-[12px] font-medium leading-[15px] text-[#172B4D]">
          {{ request.purpose_of_travel || '—' }}
        </p>
      </div>

      <div class="mt-6">
        <p class="text-[9px] font-semibold uppercase leading-[11px] tracking-[0.08em] text-[#68778D]">
          Mode of travel
        </p>
        <p class="mt-2 text-[12px] font-medium leading-[15px] text-[#172B4D]">
          {{ request.mode_of_travel || '—' }}
        </p>
      </div>

      <div class="mt-6">
        <p class="text-[9px] font-semibold uppercase leading-[11px] tracking-[0.08em] text-[#68778D]">
          Estimated cost
        </p>
        <p class="mt-2 text-[12px] font-medium leading-[15px] text-[#172B4D]">
          {{ formatCurrency(request.estimated_travel_cost) }}
        </p>
        <p class="mt-1 text-[10px] leading-[12px] text-[#68778D]">
          Estimated, subject to approval
        </p>
      </div>

      <div v-if="request.advance_required" class="mt-6">
        <p class="text-[9px] font-semibold uppercase leading-[11px] tracking-[0.08em] text-[#68778D]">
          Advance requested
        </p>
        <p class="mt-2 text-[12px] font-medium leading-[15px] text-[#172B4D]">
          {{ formatCurrency(request.advance_amount) }}
        </p>
        <p
          v-if="request.advance_justification"
          class="mt-1 text-[10px] leading-[14px] text-[#68778D]"
        >
          {{ request.advance_justification }}
        </p>
      </div>

      <div v-if="request.deviation_requested" class="mt-6">
        <p class="text-[9px] font-semibold uppercase leading-[11px] tracking-[0.08em] text-[#68778D]">
          Policy deviation
        </p>
        <p class="mt-2 text-[12px] leading-[16px] text-[#172B4D]">
          {{ request.deviation_reason || 'Requested' }}
        </p>
      </div>

      <div class="my-5 h-px bg-[#E5EAF1]" />

      <div class="flex flex-wrap items-center gap-x-2 gap-y-1 rounded-[6px] border-l-[3px] border-[#2563EB] bg-[#EDF3FF] py-2 pl-3 pr-3">
        <span class="text-[9px] font-semibold uppercase leading-[11px] tracking-[0.08em] text-[#68778D]">
          Reporting manager
        </span>
        <span class="text-[12px] font-semibold leading-[15px] text-[#172B4D]">
          {{
            toTitleCase(travelStore.managerNames[request.reporting_manager || '']) ||
            request.reporting_manager ||
            '—'
          }}
        </span>
      </div>
      <p v-if="request.approver_remarks" class="mt-2 text-[11px] leading-[16px] text-[#68778D]">
        {{ request.approver_remarks }}
      </p>

      <div v-if="availableActions.length" class="mt-6">
        <div class="flex flex-wrap items-center justify-between gap-2">
          <p class="text-[9px] font-semibold uppercase leading-[11px] tracking-[0.08em] text-[#68778D]">
            Approval action
          </p>
          <span
            v-if="awaitingMyApproval"
            class="inline-flex items-center gap-1 rounded-full bg-[#FFF7E8] px-2 py-0.5 text-[10px] font-medium leading-[14px] text-[#936416]"
          >
            <span class="h-[5px] w-[5px] shrink-0 rounded-full bg-[#B17A1E]" />
            Awaiting your approval
          </span>
        </div>
        <textarea
          v-model="remarks"
          rows="2"
          placeholder="Approver remarks (required to reject)"
          class="mt-2 w-full rounded-[6px] border border-[#E5EAF1] bg-white px-3 py-2 text-[12px] leading-[16px] text-[#172B4D] placeholder:text-[#68778D] focus:border-[#2563EB] focus:outline-none"
        />
        <p v-if="actionError" class="mt-2 text-[11px] leading-[14px] text-[#B42318]">
          {{ actionError }}
        </p>
        <div class="mt-3 flex flex-wrap gap-2">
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
    </div>

    <div class="px-[22px] pb-[22px]">
      <RouterLink
        v-if="request.workflow_state === 'Draft'"
        :to="`/requests/${request.name}/edit`"
        class="mb-2 flex h-11 items-center justify-center gap-2 rounded-[6px] border border-[#E5EAF1] bg-white text-[12px] font-medium leading-[15px] text-[#172B4D] hover:bg-[#F8FAFC] sm:h-[38px]"
      >
        Edit draft <span aria-hidden="true">→</span>
      </RouterLink>
      <a
        :href="deskUrl"
        class="flex h-11 items-center justify-center gap-2 rounded-[6px] bg-[#2563EB] text-[12px] font-medium leading-[15px] text-white hover:bg-[#1d4fd8] sm:h-[38px]"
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
            class="text-[15px] font-semibold leading-[19px] text-[#172B4D]"
          >
            Reject travel request?
          </p>
          <p class="mt-2 text-[12px] leading-[17px] text-[#68778D]">
            {{ request.name }} will be rejected and the employee will need to
            resubmit. Your reason will be saved in the timeline.
          </p>
          <p
            class="mt-4 rounded-[6px] bg-[#F8FAFC] px-3 py-2 text-[12px] leading-[17px] text-[#172B4D]"
          >
            “{{ remarks.trim() }}”
          </p>
          <div class="mt-5 flex justify-end gap-2">
            <button
              type="button"
              class="inline-flex h-10 items-center rounded-[6px] border border-[#E5EAF1] bg-white px-4 text-[12px] font-medium leading-[15px] text-[#172B4D] hover:bg-[#F8FAFC]"
              @click="cancelReject"
            >
              Cancel
            </button>
            <button
              type="button"
              :disabled="acting"
              class="inline-flex h-10 items-center rounded-[6px] bg-[#B42318] px-4 text-[12px] font-medium leading-[15px] text-white hover:bg-[#9a1c13] disabled:opacity-50"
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
