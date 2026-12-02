<script setup lang="ts">
import { computed } from 'vue'
import { Badge, Button } from 'frappe-ui'
import { formatRange, toTitleCase } from '../lib/format'
import {
  formatRouteChain,
  stateLabel,
  stateTone,
  STATES,
  type StatusTone,
  type TravelRequestRow,
} from '../lib/travel'

const props = withDefaults(
  defineProps<{
    row: TravelRequestRow
    showEmployee?: boolean
    canApprove?: boolean
    canReject?: boolean
    acting?: boolean
  }>(),
  {
    showEmployee: false,
    canApprove: false,
    canReject: false,
    acting: false,
  },
)

defineEmits<{
  select: [row: TravelRequestRow]
  approve: [row: TravelRequestRow]
  reject: [row: TravelRequestRow]
}>()

const statusIcon = computed(() => {
  const state = props.row.workflow_state
  if (state === STATES.approved) return 'lucide-circle-check'
  if (state === STATES.rejected) return 'lucide-circle-x'
  if (!state || state === STATES.draft) return 'lucide-file-pen-line'
  return 'lucide-clock'
})

const toneClasses: Record<StatusTone, string> = {
  green: 'text-ink-green-6',
  amber: 'text-ink-amber-6',
  gray: 'text-ink-gray-5',
  blue: 'text-ink-blue-6',
  red: 'text-ink-red-6',
}

const tone = computed(() => stateTone(props.row.workflow_state))

// Compact list labels; the detail sheet shows the full workflow state.
const badgeLabel = computed(() => {
  const state = props.row.workflow_state
  if (state === STATES.manager) return 'Manager'
  if (state === STATES.fna) return 'F&A'
  if (state === STATES.coo) return 'COO'
  return stateLabel(state)
})

// Team view leads with who is travelling; own view leads with the route.
const primary = computed(() => {
  if (props.showEmployee) {
    return toTitleCase(props.row.employee_name) || props.row.employee || '—'
  }
  return formatRouteChain(props.row)
})

const secondary = computed(() => {
  const dates = formatRange(props.row.departure_date, props.row.return_date)
  if (props.showEmployee) return `${formatRouteChain(props.row)} · ${dates}`
  return `${props.row.purpose_of_travel || 'Business travel'} · ${dates}`
})

const hasActions = computed(
  () => props.showEmployee && (props.canApprove || props.canReject),
)
</script>

<template>
  <div data-slot="request-row" class="border-b border-outline-gray-1 last:border-b-0">
    <button
      type="button"
      class="flex w-full items-center gap-3 px-5 py-3.5 text-left transition-colors active:bg-surface-gray-2"
      @click="$emit('select', row)"
    >
      <span
        class="flex size-6 shrink-0 items-center justify-center"
        :class="toneClasses[tone]"
      >
        <span :class="statusIcon" class="size-5" :aria-label="row.workflow_state" />
      </span>

      <span class="min-w-0 flex-1">
        <span class="block truncate text-base-medium text-ink-gray-8">
          {{ primary }}
        </span>
        <span class="mt-0.5 block truncate text-sm text-ink-gray-5">
          {{ secondary }}
        </span>
      </span>

      <Badge
        variant="subtle"
        :theme="tone"
        :label="badgeLabel"
        class="shrink-0 self-start"
      />
    </button>

    <div v-if="hasActions" class="flex items-center gap-2 px-5 pb-3 pl-14">
      <Button
        v-if="canReject"
        variant="subtle"
        theme="red"
        size="sm"
        label="Reject"
        :disabled="acting"
        @click="$emit('reject', row)"
      />
      <Button
        v-if="canApprove"
        variant="solid"
        theme="gray"
        size="sm"
        label="Approve"
        :loading="acting"
        @click="$emit('approve', row)"
      />
    </div>
  </div>
</template>
