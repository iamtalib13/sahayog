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
  'relative flex h-9 w-full items-center gap-2 rounded-[6px] border border-[#E5ECEA] bg-white px-2.5 pr-7 text-left text-[12px] leading-[15px] text-[#1D2C2C] transition-colors duration-150 hover:border-[#C7D2D0] focus:border-[#3B7374] focus:outline-none focus:ring-1 focus:ring-[#3B7374] disabled:cursor-not-allowed disabled:opacity-50'

const mobileTriggerClass =
  'relative flex h-12 w-full items-center gap-2 rounded-[12px] border border-[#E5ECEA] bg-[#F5F8F7] px-3.5 pr-9 text-left text-[14px] font-medium text-[#1D2C2C] focus:outline-none focus:ring-1 focus:ring-[#478384]'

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
            class="app-select-placeholder text-[#8A9797]"
          >{{ placeholder || 'Select option' }}</span>
        </span>
        <span
          class="app-select-chevron pointer-events-none absolute right-2.5 top-1/2 -translate-y-1/2 text-[11px] text-[#6C7B7B]"
        >
          ⌄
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
