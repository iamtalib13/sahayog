<script setup lang="ts">
import { computed } from 'vue'
import {
  layoutWeekEvents,
  monthWeeks,
  isSameDay,
  isSameMonth,
  toISODate,
  toTitleCase,
  weekDays,
} from '../lib/format'
import {
  stateLabel,
  stateTone,
  type CalendarEvent,
  type StatusTone,
} from '../lib/travel'

const props = withDefaults(
  defineProps<{
    cursor: Date
    events: CalendarEvent[]
    selected?: string
    /** 'month' renders the full month grid, 'week' a single tall week. */
    mode?: 'month' | 'week'
  }>(),
  { selected: '', mode: 'month' },
)

const emit = defineEmits<{ select: [event: CalendarEvent] }>()

const WEEKDAYS = ['SUN', 'MON', 'TUE', 'WED', 'THU', 'FRI', 'SAT']
const BAR_TOP = 36
const BAR_HEIGHT = 42
const LANE_STEP = 46

const TODAY = new Date()

const barTone: Record<StatusTone, string> = {
  green: 'bg-[#E9F7EF] text-[#1B7A4B] border-[#1B7A4B]',
  amber: 'bg-[#FEF4E2] text-[#9A6700] border-[#C58A1C]',
  gray: 'bg-[#F3F3F3] text-[#666666] border-[#7C8C8C]',
  blue: 'bg-[#F2F2F2] text-[#262626] border-[#262626]',
  red: 'bg-[#FDECEA] text-[#B42318] border-[#B42318]',
}

const dotTone: Record<StatusTone, string> = {
  green: 'bg-[#217344]',
  amber: 'bg-[#8D620C]',
  gray: 'bg-[#758484]',
  blue: 'bg-[#3B7374]',
  red: 'bg-[#B43930]',
}

// Phones get a compact month calendar: day numbers plus status dots, tapping a
// day opens the first request of that day. Full bars stay on md+ screens.
const mobileDays = computed(() =>
  monthWeeks(props.cursor)
    .flat()
    .map((day) => {
      const iso = toISODate(day)
      const dayEvents = props.events.filter(
        (event) => event.start <= iso && iso <= event.end,
      )
      return {
        date: day,
        iso,
        inMonth: isSameMonth(day, props.cursor),
        isToday: isSameDay(day, TODAY),
        events: dayEvents,
      }
    }),
)

const weeks = computed(() => {
  const rows =
    props.mode === 'week' ? [weekDays(props.cursor)] : monthWeeks(props.cursor)
  const minHeight = props.mode === 'week' ? 360 : 118
  return rows.map((days) => {
    const layout = layoutWeekEvents(days, props.events)
    return {
      key: toISODate(days[0]),
      days,
      ...layout,
      height: Math.max(
        minHeight,
        BAR_TOP + layout.laneCount * LANE_STEP + 8,
      ),
    }
  })
})

function barClasses(event: CalendarEvent): string {
  if (props.selected === event.id) {
    return 'bg-white text-[#262626] border-[#262626] ring-2 ring-[#262626]/25'
  }
  return barTone[stateTone(event.workflow_state)]
}
</script>

<template>
  <div
    class="rounded-lg border border-[#E5ECEA] bg-white md:overflow-hidden md:rounded-[16px] md:border-[#E6E6E6] md:shadow-[0_2px_8px_rgba(0,0,0,0.035)]"
  >
    <!-- Phone: compact month calendar with status dots -->
    <div class="md:hidden">
      <div class="grid grid-cols-7 border-b border-[#E5ECEA] bg-[#F5F8F7]">
        <div
          v-for="day in WEEKDAYS"
          :key="day"
          class="py-2 text-center text-[9px] font-semibold leading-[11px] tracking-[0.04em] text-[#6C7B7B]"
        >
          {{ day }}
        </div>
      </div>

      <div class="grid grid-cols-7">
        <button
          v-for="day in mobileDays"
          :key="day.iso"
          type="button"
          class="relative flex min-h-[56px] flex-col items-center border-b border-r border-[#E5ECEA] px-1 pb-1 pt-1.5"
          :class="day.inMonth ? 'bg-white' : 'bg-[#FBFCFE]'"
          :disabled="!day.events.length"
          @click="day.events.length && emit('select', day.events[0])"
        >
          <span
            class="flex h-[22px] w-[22px] items-center justify-center rounded-[5px] text-[11px] font-medium leading-[13px]"
            :class="[
              day.isToday ? 'bg-[#3B7374] font-semibold text-white' : '',
              !day.isToday && day.inMonth ? 'text-[#1D2C2C]' : '',
              !day.isToday && !day.inMonth ? 'text-[#AEBAB8]' : '',
            ]"
          >
            {{ day.date.getDate() }}
          </span>
          <span class="mt-1 flex h-[6px] items-center gap-[3px]">
            <span
              v-for="event in day.events.slice(0, 3)"
              :key="event.id"
              class="h-[5px] w-[5px] rounded-full"
              :class="dotTone[stateTone(event.workflow_state)]"
            />
            <span
              v-if="day.events.length > 3"
              class="text-[8px] font-medium leading-none text-[#6C7B7B]"
            >
              +{{ day.events.length - 3 }}
            </span>
          </span>
        </button>
      </div>
    </div>

    <!-- Tablet / desktop: full month or week bars -->
    <div class="hidden overflow-x-auto md:block">
      <div class="min-w-[640px]">
        <div class="grid grid-cols-7 border-b border-[#E6E6E6] bg-[#FAFAFA]">
          <div
            v-for="day in WEEKDAYS"
            :key="day"
            class="px-4 py-3 text-[10px] font-semibold leading-[12px] tracking-[0.06em] text-[#737373]"
          >
            {{ day }}
          </div>
        </div>

        <div
          v-for="week in weeks"
          :key="week.key"
          class="relative border-b border-[#EFEFEF] last:border-b-0"
          :style="{ minHeight: week.height + 'px' }"
        >
          <div class="absolute inset-0 grid grid-cols-7">
            <div
              v-for="day in week.days"
              :key="toISODate(day)"
              class="relative border-r border-[#EFEFEF] last:border-r-0"
              :class="
                !isSameMonth(day, cursor) || day.getDay() === 0 || day.getDay() === 6
                  ? 'bg-[#FAFAFA]'
                  : 'bg-white'
              "
            >
              <span
                v-if="isSameDay(day, TODAY)"
                class="absolute left-4 top-2.5 flex h-[26px] w-[26px] items-center justify-center rounded-full bg-[#262626] text-[11px] font-semibold text-white"
              >
                {{ day.getDate() }}
              </span>
              <span
                v-else
                class="absolute left-4 top-3 text-[11.5px] font-medium leading-[14px]"
                :class="isSameMonth(day, cursor) ? 'text-[#737373]' : 'text-[#B8C4C4]'"
              >
                {{ day.getDate() }}
              </span>
            </div>
          </div>

          <div class="pointer-events-none absolute inset-0">
            <button
              v-for="item in week.items"
              :key="item.event.id"
              type="button"
              class="pointer-events-auto absolute flex flex-col justify-center overflow-hidden rounded-[8px] border-l-[3px] px-2.5 text-left transition-shadow hover:shadow-[0_4px_12px_rgba(0,0,0,0.12)]"
              :class="barClasses(item.event)"
              :style="{
                left: `calc(${(item.startIndex / 7) * 100}% + 6px)`,
                width: `calc(${((item.endIndex - item.startIndex + 1) / 7) * 100}% - 12px)`,
                top: BAR_TOP + item.lane * LANE_STEP + 'px',
                height: BAR_HEIGHT + 'px',
              }"
              :title="`${item.event.from_city} → ${item.event.to_city} · ${item.event.employee_name}`"
              @click.stop="emit('select', item.event)"
            >
              <span class="truncate text-[11.5px] font-semibold leading-[14px]">
                {{ item.event.from_city }} → {{ item.event.to_city }}
              </span>
              <span class="truncate text-[10px] leading-[13px] opacity-85">
                {{ toTitleCase(item.event.employee_name) }} · {{ stateLabel(item.event.workflow_state) }}
              </span>
            </button>
          </div>
        </div>
      </div>
    </div>
  </div>
</template>
