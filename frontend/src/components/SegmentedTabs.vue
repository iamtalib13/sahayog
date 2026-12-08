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
  <div class="flex h-[44px] rounded-[12px] bg-[#EFF3F2] p-[3px]">
    <button
      v-for="option in options"
      :key="option.key"
      type="button"
      class="flex flex-1 items-center justify-center gap-1.5 rounded-[10px] px-3 text-[14px] leading-[17px] transition-all"
      :class="
        modelValue === option.key
          ? 'bg-white font-semibold text-[#356C6D] shadow-[0_1px_2px_rgba(29,44,44,0.06)]'
          : 'font-medium text-[#6C7B7B]'
      "
      @click="$emit('update:modelValue', option.key)"
    >
      <span class="truncate">{{ option.label }}</span>
      <span
        v-if="typeof option.count === 'number'"
        class="inline-flex min-w-[20px] items-center justify-center rounded-full px-1.5 py-0.5 text-[10px] font-semibold leading-none"
        :class="
          modelValue === option.key
            ? 'bg-[#EAF2F1] text-[#356C6D]'
            : 'bg-white/60 text-[#6C7B7B]'
        "
      >
        {{ option.count }}
      </span>
    </button>
  </div>
</template>
