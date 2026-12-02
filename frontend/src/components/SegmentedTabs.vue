<script setup lang="ts">
export interface SegmentedOption {
  key: string
  label: string
  count?: number
}

defineProps<{
  options: SegmentedOption[]
  modelValue: string
}>()

defineEmits<{
  'update:modelValue': [value: string]
}>()
</script>

<template>
  <div class="flex rounded-lg bg-gray-200 p-1">
    <button
      v-for="option in options"
      :key="option.key"
      type="button"
      class="flex flex-1 items-center justify-center gap-1.5 rounded-[7px] px-3 py-2 text-[13px] font-medium transition-all"
      :class="
        modelValue === option.key
          ? 'bg-white text-gray-900 shadow-sm'
          : 'text-gray-600'
      "
      @click="$emit('update:modelValue', option.key)"
    >
      <span class="truncate">{{ option.label }}</span>
      <span
        v-if="typeof option.count === 'number'"
        class="inline-flex min-w-[18px] items-center justify-center rounded-full px-1.5 py-0.5 text-[10px] font-semibold leading-none"
        :class="
          modelValue === option.key
            ? 'bg-gray-100 text-gray-800'
            : 'bg-gray-300/60 text-gray-600'
        "
      >
        {{ option.count }}
      </span>
    </button>
  </div>
</template>
