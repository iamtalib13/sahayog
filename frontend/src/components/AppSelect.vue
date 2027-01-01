<script setup lang="ts">
import { Combobox } from 'frappe-ui'
import { computed, useAttrs } from 'vue'

defineOptions({ inheritAttrs: false })

export interface AppSelectOption {
  label: string
  value: string
}

const props = defineProps<{
  modelValue: string
  options: Array<string | AppSelectOption>
  placeholder?: string
  /** Extra classes merged onto the trigger button. */
  triggerClass?: string
  /** `mobile` = touch field, default = compact bordered field. */
  triggerVariant?: 'compact' | 'mobile'
  disabled?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
}>()

const normalizedOptions = computed(() =>
  props.options.map((option) =>
    typeof option === 'string' ? { label: option, value: option } : option,
  ),
)

const innerValue = computed(() => (props.modelValue === '' ? null : props.modelValue))

const selectedLabel = computed(() => {
  const match = normalizedOptions.value.find((option) => option.value === props.modelValue)
  return match?.label || props.modelValue || ''
})

const compactTriggerClass =
  'relative flex h-10 w-full items-center gap-2 rounded-[10px] border border-[#E6E6E6] bg-white px-3 pr-8 text-left text-[13px] leading-[18px] text-[#171717] transition-colors duration-150 hover:border-[#D4D4D4] focus:border-[#A3A3A3] focus:outline-none focus:ring-[3px] focus:ring-[#262626]/12 disabled:cursor-not-allowed disabled:opacity-50'

const mobileTriggerClass =
  'relative flex h-10 w-full items-center gap-2 rounded-lg border border-[#E5ECEA] bg-white px-3 pr-9 text-left text-sm font-medium text-[#1D2C2C] focus:outline-none focus:ring-1 focus:ring-[#D8E2E1]'

function onUpdate(value: string | number | null | undefined) {
  emit('update:modelValue', value == null ? '' : String(value))
}

const attrs = useAttrs()
</script>

<template>
  <Combobox
    class="app-select w-full"
    trigger="button"
    align="start"
    :modelValue="innerValue"
    :options="normalizedOptions"
    :placeholder="placeholder || 'Select option'"
    :disabled="disabled"
    @update:modelValue="onUpdate"
  >
    <template #trigger>
      <button
        type="button"
        :disabled="disabled"
        class="app-select-trigger"
        :class="[
          props.triggerVariant === 'mobile' ? mobileTriggerClass : compactTriggerClass,
          props.triggerClass,
          attrs.class,
        ]"
      >
        <span class="min-w-0 flex-1 truncate">
          <span
            v-if="selectedLabel"
            class="app-select-value"
          >{{ selectedLabel }}</span>
          <span
            v-else
            class="app-select-placeholder"
            :class="triggerVariant === 'mobile' ? 'text-[#8A9797]' : 'text-[#9A9A9A]'"
          >{{ placeholder || 'Select option' }}</span>
        </span>
        <span
          v-if="triggerVariant === 'mobile'"
          class="app-select-chevron pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-[11px] text-[#6C7B7B]"
        >
          ⌄
        </span>
        <span
          v-else
          class="app-select-chevron pointer-events-none absolute right-3 top-1/2 -translate-y-1/2 text-[#737373]"
        >
          <svg viewBox="0 0 16 16" class="h-3.5 w-3.5" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="m4 6 4 4 4-4" /></svg>
        </span>
      </button>
    </template>
  </Combobox>
</template>

<style>
/*
 * Match the popover panel width to the trigger field width.
 * Frappe-UI only applies trigger-width matching in its input trigger mode;
 * here we match its rendered `[data-slot="content"][data-selection]` panel.
 * `--reka-combobox-trigger-width` is exposed by reka-ui on the content.
 */
[data-slot="content"][data-selection] {
  width: var(--reka-combobox-trigger-width, auto);
  max-width: calc(100vw - 16px);
}
</style>
