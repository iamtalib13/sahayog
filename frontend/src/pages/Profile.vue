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
  <!-- Mobile: original profile view -->
  <div class="mx-auto w-full max-w-[1220px] px-5 pb-24 pt-3 md:hidden md:py-6 sm:px-6 lg:px-8">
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

  <!-- Desktop: redesigned profile view -->
  <div class="mx-auto hidden w-full max-w-[1160px] px-4 pb-24 pt-4 sm:px-6 md:block md:py-6 lg:px-8">
    <!-- Hero card -->
    <section
      class="relative overflow-hidden rounded-[18px] bg-gradient-to-br from-[#262626] via-[#333333] to-[#1A1A1A] p-5 text-white shadow-[0_14px_34px_-18px_rgba(0,0,0,0.65)] md:p-6"
    >
      <div
        class="pointer-events-none absolute -right-12 -top-16 h-44 w-44 rounded-full bg-white/10 blur-2xl"
        aria-hidden="true"
      />
      <div
        class="pointer-events-none absolute -bottom-20 right-24 h-40 w-40 rounded-full bg-[#A3A3A3]/15 blur-2xl"
        aria-hidden="true"
      />

      <div class="relative flex items-center gap-4">
        <div
          class="shrink-0 rounded-full bg-white/15 p-1 ring-1 ring-white/25"
        >
          <Avatar
            :image="travelStore.employee?.image || ''"
            :label="employeeName"
            size="2xl"
          />
        </div>
        <div class="min-w-0 flex-1">
          <p class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.1em] text-white/65">
            Employee profile
          </p>
          <h2 class="mt-1 truncate text-[20px] font-semibold leading-[26px] tracking-[-0.01em] text-white md:text-[22px]">
            {{ employeeName }}
          </h2>
          <p class="mt-0.5 truncate text-[12.5px] leading-[17px] text-white/80">
            {{ designation }}
          </p>
          <div class="mt-2.5 flex flex-wrap items-center gap-1.5">
            <span
              v-if="travelStore.employee?.name"
              class="inline-flex items-center gap-1.5 rounded-full bg-white/12 px-2.5 py-1 text-[10.5px] font-semibold leading-[13px] text-white ring-1 ring-inset ring-white/20"
            >
              <span class="h-1.5 w-1.5 rounded-full bg-[#D4D4D4]" aria-hidden="true" />
              {{ travelStore.employee.name }}
            </span>
            <span
              v-if="travelStore.employee?.department"
              class="inline-flex items-center rounded-full bg-white/12 px-2.5 py-1 text-[10.5px] font-semibold leading-[13px] text-white ring-1 ring-inset ring-white/20"
            >
              {{ travelStore.employee.department }}
            </span>
            <span
              v-if="travelStore.employee?.company"
              class="inline-flex items-center rounded-full bg-white/12 px-2.5 py-1 text-[10.5px] font-semibold leading-[13px] text-white ring-1 ring-inset ring-white/20"
            >
              {{ travelStore.employee.company }}
            </span>
          </div>
        </div>
      </div>
    </section>

    <!-- Detail cards -->
    <div class="mt-4 grid gap-4 md:mt-5 md:grid-cols-2">
      <!-- Employment -->
      <section class="rounded-[16px] border border-[#E6E6E6] bg-white p-5 shadow-[0_2px_8px_rgba(0,0,0,0.035)]">
        <div class="flex items-center gap-3">
          <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-[#F2F2F2] text-[#262626]">
            <svg viewBox="0 0 20 20" class="h-[18px] w-[18px]" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M3.5 6.5h13v9h-13zM7 6.5V5a1.5 1.5 0 0 1 1.5-1.5h3A1.5 1.5 0 0 1 13 5v1.5M3.5 10.5h13" />
            </svg>
          </span>
          <div>
            <p class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.07em] text-[#737373]">
              Employment
            </p>
            <h3 class="mt-0.5 text-[14px] font-semibold leading-[18px] text-[#171717]">
              Work details
            </h3>
          </div>
        </div>

        <dl class="mt-4 space-y-3 text-[12px]">
          <div class="flex items-start justify-between gap-4 border-b border-[#EFEFEF] pb-3">
            <dt class="shrink-0 text-[#737373]">Employee ID</dt>
            <dd class="min-w-0 break-words text-right font-semibold text-[#171717]">
              {{ travelStore.employee?.name || '—' }}
            </dd>
          </div>
          <div class="flex items-start justify-between gap-4 border-b border-[#EFEFEF] pb-3">
            <dt class="shrink-0 text-[#737373]">Department</dt>
            <dd class="min-w-0 break-words text-right font-semibold text-[#171717]">
              {{ travelStore.employee?.department || '—' }}
            </dd>
          </div>
          <div class="flex items-start justify-between gap-4 border-b border-[#EFEFEF] pb-3">
            <dt class="shrink-0 text-[#737373]">Designation</dt>
            <dd class="min-w-0 break-words text-right font-semibold text-[#171717]">
              {{ designation }}
            </dd>
          </div>
          <div class="flex items-start justify-between gap-4 border-b border-[#EFEFEF] pb-3">
            <dt class="shrink-0 text-[#737373]">Reporting manager</dt>
            <dd class="min-w-0 break-words text-right font-semibold text-[#171717]">
              {{ managerName || 'Not mapped' }}
            </dd>
          </div>
          <div class="flex items-start justify-between gap-4">
            <dt class="shrink-0 text-[#737373]">Company</dt>
            <dd class="min-w-0 break-words text-right font-semibold text-[#171717]">
              {{ travelStore.employee?.company || '—' }}
            </dd>
          </div>
        </dl>
      </section>

      <!-- Contact -->
      <section class="rounded-[16px] border border-[#E6E6E6] bg-white p-5 shadow-[0_2px_8px_rgba(0,0,0,0.035)]">
        <div class="flex items-center gap-3">
          <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-[#F2F2F2] text-[#262626]">
            <svg viewBox="0 0 20 20" class="h-[18px] w-[18px]" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M4 4.5h4l1.5 3-2 1.5a8 8 0 0 0 3.5 3.5l1.5-2 3 1.5v4a1 1 0 0 1-1.1 1A12.5 12.5 0 0 1 3 5.6 1 1 0 0 1 4 4.5Z" />
            </svg>
          </span>
          <div>
            <p class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.07em] text-[#737373]">
              Contact
            </p>
            <h3 class="mt-0.5 text-[14px] font-semibold leading-[18px] text-[#171717]">
              Reach details
            </h3>
          </div>
        </div>

        <dl class="mt-4 space-y-3 text-[12px]">
          <div class="flex items-start justify-between gap-4 border-b border-[#EFEFEF] pb-3">
            <dt class="shrink-0 text-[#737373]">Mobile</dt>
            <dd class="min-w-0 break-words text-right font-semibold text-[#171717]">
              <a
                v-if="mobile"
                :href="`tel:${mobile}`"
                class="text-[#262626] hover:underline"
              >
                {{ mobile }}
              </a>
              <span v-else>—</span>
            </dd>
          </div>
          <div class="flex items-start justify-between gap-4">
            <dt class="shrink-0 text-[#737373]">Email</dt>
            <dd class="min-w-0 break-all text-right font-semibold text-[#171717]">
              <a
                v-if="email"
                :href="`mailto:${email}`"
                class="text-[#262626] hover:underline"
              >
                {{ email }}
              </a>
              <span v-else>—</span>
            </dd>
          </div>
        </dl>
      </section>

      <!-- Organization -->
      <section class="rounded-[16px] border border-[#E6E6E6] bg-white p-5 shadow-[0_2px_8px_rgba(0,0,0,0.035)] md:col-span-2">
        <div class="flex items-center gap-3">
          <span class="flex h-9 w-9 shrink-0 items-center justify-center rounded-[10px] bg-[#F2F2F2] text-[#262626]">
            <svg viewBox="0 0 20 20" class="h-[18px] w-[18px]" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
              <path d="M10 17.5s5-4 5-8a5 5 0 1 0-10 0c0 4 5 8 5 8Z" />
              <circle cx="10" cy="9.5" r="1.8" />
            </svg>
          </span>
          <div>
            <p class="text-[10px] font-semibold uppercase leading-[12px] tracking-[0.07em] text-[#737373]">
              Organization
            </p>
            <h3 class="mt-0.5 text-[14px] font-semibold leading-[18px] text-[#171717]">
              Location &amp; region
            </h3>
          </div>
        </div>

        <dl class="mt-4 grid gap-2.5 sm:grid-cols-3">
          <div class="rounded-[12px] border border-[#E6E6E6] bg-[#FAFAFA] px-3.5 py-3">
            <dt class="text-[9.5px] font-semibold uppercase tracking-[0.07em] text-[#8A8A8A]">
              Branch
            </dt>
            <dd class="mt-1 text-[12.5px] font-semibold leading-[17px] text-[#171717]">
              {{ branch || '—' }}
            </dd>
          </div>
          <div class="rounded-[12px] border border-[#E6E6E6] bg-[#FAFAFA] px-3.5 py-3">
            <dt class="text-[9.5px] font-semibold uppercase tracking-[0.07em] text-[#8A8A8A]">
              Zone
            </dt>
            <dd class="mt-1 text-[12.5px] font-semibold leading-[17px] text-[#171717]">
              {{ zone || '—' }}
            </dd>
          </div>
          <div class="rounded-[12px] border border-[#E6E6E6] bg-[#FAFAFA] px-3.5 py-3">
            <dt class="text-[9.5px] font-semibold uppercase tracking-[0.07em] text-[#8A8A8A]">
              Region
            </dt>
            <dd class="mt-1 text-[12.5px] font-semibold leading-[17px] text-[#171717]">
              {{ region || '—' }}
            </dd>
          </div>
        </dl>
      </section>
    </div>

    <!-- Footer hint -->
    <div class="mt-4 flex items-start gap-2.5 rounded-[14px] border border-[#E6E6E6] bg-[#F7F7F7] px-4 py-3.5">
      <svg viewBox="0 0 20 20" class="mt-0.5 h-4 w-4 shrink-0 text-[#262626]" fill="none" stroke="currentColor" stroke-width="1.6" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
        <circle cx="10" cy="10" r="7.2" />
        <path d="M10 9v4M10 6.6v.2" />
      </svg>
      <p class="text-[11.5px] leading-[17px] text-[#737373]">
        Need to update your profile details? Please contact your HR team or open
        your employee record in Desk.
      </p>
    </div>
  </div>
</template>
