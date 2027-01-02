<script setup lang="ts">
import { DatePicker } from 'frappe-ui'

const props = withDefaults(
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
  }>(),
  // Boolean props without a default cast to `false` in Vue, which would make
  // frappe-ui's DatePicker inject today's date for an empty value. Default
  // to clearable so empty pickers stay empty (placeholder only).
  { clearable: true },
)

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
    :clearable="props.clearable"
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
  height: 2.5rem;
  width: 100%;
  border-radius: 10px;
  border: 1px solid #E6E6E6;
  background-color: #fff;
  padding-top: 0;
  padding-bottom: 0;
  padding-left: 0.75rem;
  padding-right: 2rem;
  font-size: 0.8125rem;
  line-height: 18px;
  color: #171717;
  transition: border-color 150ms ease, box-shadow 150ms ease;
}
.app-date-picker-mobile input {
  height: 2.5rem;
  width: 100%;
  border-radius: 0.5rem;
  border: 1px solid #E5ECEA;
  background-color: #fff;
  padding-top: 0;
  padding-bottom: 0;
  padding-left: 0.75rem;
  padding-right: 2rem;
  color: #1D2C2C;
  font-size: 0.875rem;
  line-height: 20px;
}
.app-date-picker-mobile input::placeholder,
.app-date-picker input::placeholder {
  color: #8A9797;
}
.app-date-picker-compact input::placeholder {
  color: #9A9A9A;
}
.app-date-picker input:hover {
  border-color: #C7D2D0;
}
.app-date-picker input:focus {
  border-color: #D8E2E1;
  outline: none;
  box-shadow: 0 0 0 1px #D8E2E1;
}
.app-date-picker-compact input:hover {
  border-color: #D4D4D4;
}
.app-date-picker-compact input:focus {
  border-color: #A3A3A3;
  box-shadow: 0 0 0 3px rgba(0,0,0, 0.12);
}

/* Keep the calendar popover inside the viewport on narrow screens. */
[data-panel] {
  max-width: calc(100vw - 16px);
}

/* Dark mode: ensure date trigger is readable (overrides hardcoded light colors). */
.dark .app-date-picker-compact input,
.dark .app-date-picker-mobile input,
.dark .app-date-picker input[data-slot='control'] {
  background-color: #1f2828 !important;
  border-color: #344040 !important;
  color: #e7ecec !important;
  -webkit-text-fill-color: #e7ecec;
}
.dark .app-date-picker [data-slot='chevron'],
.dark .app-date-picker .lucide-chevron-down,
.dark .app-date-picker .lucide-calendar-days,
.dark .app-date-picker svg {
  color: #a8b7b7 !important;
  opacity: 1 !important;
}
.dark .app-date-picker input::placeholder {
  color: #8fa0a0 !important;
  -webkit-text-fill-color: #8fa0a0;
}
</style>
