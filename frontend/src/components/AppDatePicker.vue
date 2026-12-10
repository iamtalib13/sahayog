<script setup lang="ts">
import { DatePicker } from 'frappe-ui'

defineProps<{
  modelValue?: string
  min?: string
  max?: string
  placeholder?: string
  clearable?: boolean
}>()

const emit = defineEmits<{
  'update:modelValue': [value: string]
}>()
</script>

<template>
  <DatePicker
    class="app-date-picker w-full"
    :modelValue="modelValue || ''"
    :min="min || undefined"
    :max="max || undefined"
    :placeholder="placeholder"
    :clearable="clearable ?? true"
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

/* Keep the calendar popover inside the viewport on narrow screens. */
[data-panel] {
  max-width: calc(100vw - 16px);
}
</style>
