<script setup lang="ts">
import { DatePicker } from 'frappe-ui'

defineProps<{
  modelValue?: string
  min?: string
  max?: string
  placeholder?: string
  clearable?: boolean
  /** `mobile` = touch field matching mobile app forms. */
  triggerVariant?: 'compact' | 'mobile'
  /** Display format for the input text (value stays `YYYY-MM-DD`). */
  format?: string
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
}>()
</script>

<template>
  <DatePicker
    :class="[
      'app-date-picker w-full',
      triggerVariant === 'mobile' ? 'app-date-picker-mobile' : 'app-date-picker-compact',
    ]"
    :modelValue="modelValue || ''"
    :min="min || undefined"
    :max="max || undefined"
    :placeholder="placeholder"
    :clearable="clearable ?? true"
    :format="format || 'DD-MM-YYYY'"
    variant="outline"
    size="sm"
    align="start"
    side="bottom"
    :offset="4"
    @update:modelValue="emit('update:modelValue', String($event || ''))"
  />
</template>

<style>
.app-date-picker,
.app-date-picker :where(input) {
  width: 100%;
}

/* Match app compact field styling (border, height, radius, text). */
.app-date-picker-compact input {
  height: 2.25rem;
  width: 100%;
  border-radius: 6px;
  border: 1px solid #e5eaf1;
  background-color: #fff;
  padding-top: 0;
  padding-bottom: 0;
  padding-left: 0.625rem;
  padding-right: 1.75rem;
  font-size: 0.75rem;
  line-height: 15px;
  color: #172b4d;
}
.app-date-picker-mobile input {
  height: 3rem;
  width: 100%;
  border-radius: 12px;
  border: 1px solid #e5ecea;
  background-color: #f5f8f7;
  padding-top: 0;
  padding-bottom: 0;
  padding-left: 14px;
  padding-right: 32px;
  color: #1d2c2c;
  line-height: 20px;
}
.app-date-picker-mobile input::placeholder,
.app-date-picker-compact input::placeholder,
.app-date-picker input::placeholder {
  color: #8a97a8;
}
.app-date-picker input:hover {
  border-color: #c9d3e0;
}
.app-date-picker input:focus {
  border-color: #478384;
  outline: none;
  box-shadow: 0 0 0 1px #478384;
}
.app-date-picker-compact input:focus {
  border-color: #2563eb;
  box-shadow: 0 0 0 1px #2563eb;
}

/* Keep the calendar popover inside the viewport on narrow screens. */
[data-panel] {
  max-width: calc(100vw - 16px);
}
</style>
