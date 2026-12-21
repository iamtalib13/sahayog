<script setup lang="ts">
import { computed, onMounted, ref, watch } from 'vue'
import { Avatar } from 'frappe-ui'
import { toTitleCase } from '../lib/format'
import { getEmployee, loadTravel, travelStore } from '../lib/travel'

onMounted(() => loadTravel())

const managerName = ref('')

const employeeName = computed(() => {
  if (travelStore.employee?.employee_name) {
    return toTitleCase(travelStore.employee.employee_name)
  }
  return travelStore.user || 'Employee'
})

const designation = computed(
  () => travelStore.employee?.designation || 'Sahayog Employee',
)

const managerId = computed(() => travelStore.employee?.reports_to || '')

const branch = computed(
  () =>
    travelStore.employee?.branch ||
    travelStore.employee?.sahayog_branch ||
    '',
)

const zone = computed(() => travelStore.employee?.custom_zone || '')

const region = computed(() => travelStore.employee?.custom_region || '')

const mobile = computed(() => travelStore.employee?.cell_number || '')

const email = computed(
  () =>
    travelStore.employee?.company_email ||
    travelStore.employee?.personal_email ||
    travelStore.employee?.prefered_email ||
    '',
)

watch(
  managerId,
  async (id) => {
    if (!id) {
      managerName.value = ''
      return
    }
    const manager = await getEmployee(id)
    managerName.value = toTitleCase(manager?.employee_name) || id
  },
  { immediate: true },
)
</script>

<template>
  <div class="mx-auto w-full max-w-[1220px] px-5 pb-24 pt-3 md:py-6 sm:px-6 lg:px-8">
    <!-- Profile Card -->
    <section class="rounded-[16px] border border-[#E5ECEA] bg-white p-5">
      <div class="flex items-center gap-4">
        <Avatar
          :image="travelStore.employee?.image || ''"
          :label="employeeName"
          size="2xl"
        />
        <div class="min-w-0 flex-1">
          <h2 class="truncate text-[18px] font-semibold text-[#1D2C2C]">
            {{ employeeName }}
          </h2>
          <p class="mt-0.5 truncate text-[13px] text-[#6C7B7B]">
            {{ designation }}
          </p>
          <p v-if="travelStore.employee?.name" class="mt-1 text-[11px] font-medium text-ink-gray-7">
            {{ travelStore.employee.name }}
          </p>
        </div>
      </div>

      <div class="my-4 h-px bg-[#E5ECEA]" />

      <dl class="grid grid-cols-2 gap-x-3 gap-y-4 text-[12px]">
        <div>
          <dt class="text-[11px] font-medium text-[#6C7B7B]">Department</dt>
          <dd class="mt-0.5 font-medium text-[#1D2C2C]">
            {{ travelStore.employee?.department || '—' }}
          </dd>
        </div>
        <div>
          <dt class="text-[11px] font-medium text-[#6C7B7B]">Reporting manager</dt>
          <dd class="mt-0.5 font-medium text-[#1D2C2C]">
            {{ managerName || 'Not mapped' }}
          </dd>
        </div>
        <div>
          <dt class="text-[11px] font-medium text-[#6C7B7B]">Branch</dt>
          <dd class="mt-0.5 font-medium text-[#1D2C2C]">
            {{ branch || '—' }}
          </dd>
        </div>
        <div>
          <dt class="text-[11px] font-medium text-[#6C7B7B]">Zone</dt>
          <dd class="mt-0.5 font-medium text-[#1D2C2C]">
            {{ zone || '—' }}
          </dd>
        </div>
        <div>
          <dt class="text-[11px] font-medium text-[#6C7B7B]">Region</dt>
          <dd class="mt-0.5 font-medium text-[#1D2C2C]">
            {{ region || '—' }}
          </dd>
        </div>
        <div>
          <dt class="text-[11px] font-medium text-[#6C7B7B]">Company</dt>
          <dd class="mt-0.5 font-medium text-[#1D2C2C]">
            {{ travelStore.employee?.company || '—' }}
          </dd>
        </div>
        <div>
          <dt class="text-[11px] font-medium text-[#6C7B7B]">Mobile</dt>
          <dd class="mt-0.5 font-medium text-[#1D2C2C]">
            <a
              v-if="mobile"
              :href="`tel:${mobile}`"
              class="text-ink-gray-7 active:underline dark:text-white"
            >
              {{ mobile }}
            </a>
            <span v-else>—</span>
          </dd>
        </div>
        <div class="min-w-0">
          <dt class="text-[11px] font-medium text-[#6C7B7B]">Email</dt>
          <dd class="mt-0.5 break-all font-medium text-[#1D2C2C]">
            <a
              v-if="email"
              :href="`mailto:${email}`"
              class="text-ink-gray-7 active:underline dark:text-white"
            >
              {{ email }}
            </a>
            <span v-else>—</span>
          </dd>
        </div>
      </dl>
    </section>
  </div>
</template>
