<script setup lang="ts">
import { computed, ref } from 'vue'
import {
  Avatar,
  Badge,
  Button,
  MobileNav,
  MobileNavItem,
  MobileShell,
  PageHeaderMobile,
  TabButtons,
} from 'frappe-ui'
import { List, ListCell, ListRow } from 'frappe-ui/list'

type TravelStatus =
  | 'Draft'
  | 'Pending manager'
  | 'Pending F&A'
  | 'Pending COO'
  | 'Approved'
  | 'Rejected'

interface TravelRequest {
  id: string
  employee: string
  from: string
  to: string
  dates: string
  departure: string
  returnDate: string
  duration: string
  purpose: string
  mode: 'Air' | 'Train' | 'Bus' | 'Car'
  cost: number
  status: TravelStatus
  mine: boolean
  description: string
  advance?: number
  deviation?: string
}

const statusIcon: Record<TravelStatus, string> = {
  Draft: 'lucide-file-pen-line',
  'Pending manager': 'lucide-clock',
  'Pending F&A': 'lucide-clock',
  'Pending COO': 'lucide-clock',
  Approved: 'lucide-circle-check',
  Rejected: 'lucide-circle-x',
}

const statusTone: Record<
  TravelStatus,
  { theme: 'gray' | 'amber' | 'green' | 'red'; icon: string }
> = {
  Draft: { theme: 'gray', icon: 'text-ink-gray-5' },
  'Pending manager': { theme: 'amber', icon: 'text-ink-amber-6' },
  'Pending F&A': { theme: 'amber', icon: 'text-ink-amber-6' },
  'Pending COO': { theme: 'amber', icon: 'text-ink-amber-6' },
  Approved: { theme: 'green', icon: 'text-ink-green-6' },
  Rejected: { theme: 'red', icon: 'text-ink-red-6' },
}

const modeIcon: Record<TravelRequest['mode'], string> = {
  Air: 'lucide-plane',
  Train: 'lucide-train-front',
  Bus: 'lucide-bus',
  Car: 'lucide-car',
}

const me = 'Suraiyya Rafik Sutriya'

// Static preview data — this screen is design-first, the API comes later.
const requests = ref<TravelRequest[]>([
  {
    id: 'HR-TRQ-2026-00011',
    employee: 'Shreyash Sunil Thantharate',
    from: 'Gondia',
    to: 'Nagpur',
    dates: '3–4 Dec 2026',
    departure: '3 Dec 2026',
    returnDate: '4 Dec 2026',
    duration: '2 days · 1 night',
    purpose: 'Official Work',
    mode: 'Train',
    cost: 500,
    status: 'Pending manager',
    mine: true,
    description:
      'Visit the Nagpur branch for the quarterly audit kick-off and hand over the revised vendor documentation.',
  },
  {
    id: 'HR-TRQ-2026-00007',
    employee: 'Suraiyya Rafik Sutriya',
    from: 'Nagpur',
    to: 'Mumbai',
    dates: '8–10 Dec 2026',
    departure: '8 Dec 2026',
    returnDate: '10 Dec 2026',
    duration: '3 days · 2 nights',
    purpose: 'Client visit',
    mode: 'Air',
    cost: 10000,
    status: 'Pending COO',
    mine: true,
    description:
      'Client onboarding workshop with the Mumbai team. The fare is above the usual band, so a policy deviation is requested.',
    deviation: 'Fare is above the economy band for this route.',
  },
  {
    id: 'HR-TRQ-2026-00009',
    employee: 'Suraiyya Rafik Sutriya',
    from: 'Nagpur',
    to: 'Pune',
    dates: '15–16 Dec 2026',
    departure: '15 Dec 2026',
    returnDate: '16 Dec 2026',
    duration: '2 days · 1 night',
    purpose: 'Training / Workshop',
    mode: 'Bus',
    cost: 1200,
    status: 'Approved',
    mine: true,
    description:
      'Attend the two-day finance process workshop at the Pune office.',
  },
  {
    id: 'HR-TRQ-2026-00006',
    employee: 'Suraiyya Rafik Sutriya',
    from: 'Nagpur',
    to: 'Delhi',
    dates: '22–24 Dec 2026',
    departure: '22 Dec 2026',
    returnDate: '24 Dec 2026',
    duration: '3 days · 2 nights',
    purpose: 'Vendor meeting',
    mode: 'Air',
    cost: 18500,
    status: 'Rejected',
    mine: true,
    description:
      'Vendor negotiation for the annual print contract. The dates clash with the finance closing week.',
  },
  {
    id: 'HR-TRQ-2026-00014',
    employee: 'Talib Kalam Sheikh',
    from: 'Mumbai',
    to: 'Bengaluru',
    dates: '5–7 Dec 2026',
    departure: '5 Dec 2026',
    returnDate: '7 Dec 2026',
    duration: '3 days · 2 nights',
    purpose: 'Client visit',
    mode: 'Air',
    cost: 14000,
    status: 'Pending F&A',
    mine: false,
    description:
      'Quarterly review with the Bengaluru client. Advance is requested for local travel and stay.',
    advance: 5000,
  },
  {
    id: 'HR-TRQ-2026-00015',
    employee: 'Rohit Anil Deshmukh',
    from: 'Gondia',
    to: 'Nagpur',
    dates: '9–10 Dec 2026',
    departure: '9 Dec 2026',
    returnDate: '10 Dec 2026',
    duration: '2 days · 1 night',
    purpose: 'Official Work',
    mode: 'Train',
    cost: 450,
    status: 'Pending manager',
    mine: false,
    description:
      'Collect signed agreements from the Nagpur branch and hand over the new stationery stock.',
  },
  {
    id: 'HR-TRQ-2026-00016',
    employee: 'Priya Nair',
    from: 'Pune',
    to: 'Hyderabad',
    dates: '12–13 Dec 2026',
    departure: '12 Dec 2026',
    returnDate: '13 Dec 2026',
    duration: '2 days · 1 night',
    purpose: 'Conference',
    mode: 'Train',
    cost: 2300,
    status: 'Approved',
    mine: false,
    description:
      'Attend the HR tech conference and bring back notes for the internal tools review.',
  },
  {
    id: 'HR-TRQ-2026-00017',
    employee: 'Aarav Sharma',
    from: 'Nagpur',
    to: 'Indore',
    dates: '18–19 Dec 2026',
    departure: '18 Dec 2026',
    returnDate: '19 Dec 2026',
    duration: '2 days · 1 night',
    purpose: 'Site visit',
    mode: 'Car',
    cost: 3200,
    status: 'Draft',
    mine: false,
    description:
      'Inspect the new warehouse site and confirm the layout before the lease is signed.',
  },
])

const filterTab = ref('mine')
const visibleRequests = computed(() =>
  requests.value.filter((row) =>
    filterTab.value === 'mine' ? row.mine : !row.mine,
  ),
)

// List ↔ detail are two screens of the same page, as in the reference design.
const selectedId = ref<string | null>(null)
const selectedRequest = computed(
  () => requests.value.find((row) => row.id === selectedId.value) || null,
)

const navTab = ref('request')

function formatCost(value: number): string {
  return new Intl.NumberFormat('en-IN', {
    style: 'currency',
    currency: 'INR',
    maximumFractionDigits: 0,
  }).format(value)
}
</script>

<template>
  <MobileShell>
    <!-- Screen 1: request list -->
    <template v-if="!selectedRequest">
      <PageHeaderMobile title="Travel requests">
        <template #suffix>
          <Button variant="ghost" icon="lucide-plus" label="New" />
        </template>
      </PageHeaderMobile>

      <div class="pb-6 pt-3">
        <div class="mb-3 px-4">
          <TabButtons
            v-model="filterTab"
            fluid
            :options="[
              { label: 'My Request', value: 'mine' },
              { label: 'Team Request', value: 'team' },
            ]"
          />
        </div>

        <List>
          <ListRow
            v-for="row in visibleRequests"
            :key="row.id"
            class="py-3"
            @click="selectedId = row.id"
          >
            <ListCell>
              <span
                :class="[statusIcon[row.status], statusTone[row.status].icon]"
                class="size-5 shrink-0"
                :aria-label="row.status"
              />
            </ListCell>
            <ListCell>
              <div class="min-w-0 flex-1">
                <div class="truncate text-lg text-ink-gray-8">
                  {{ row.from }} → {{ row.to }}
                </div>
                <div
                  class="mt-1 flex min-w-0 items-center gap-2 text-md text-ink-gray-5"
                >
                  <span class="truncate">{{ row.employee }}</span>
                  <span class="truncate whitespace-nowrap">{{ row.dates }}</span>
                </div>
              </div>
            </ListCell>
            <ListCell class="justify-end">
              <Badge
                variant="subtle"
                :theme="statusTone[row.status].theme"
                :label="row.status"
                class="shrink-0"
              />
            </ListCell>
          </ListRow>
        </List>

        <p
          v-if="!visibleRequests.length"
          class="px-4 py-10 text-center text-md text-ink-gray-5"
        >
          No travel requests here yet.
        </p>
      </div>
    </template>

    <!-- Screen 2: request detail -->
    <template v-else>
      <PageHeaderMobile :title="selectedRequest.id">
        <template #prefix>
          <Button
            variant="ghost"
            icon="lucide-chevron-left"
            label="Back"
            @click="selectedId = null"
          />
        </template>
      </PageHeaderMobile>

      <div class="px-4 pb-6 pt-4">
        <div class="flex items-start justify-between gap-3">
          <div class="min-w-0">
            <h1 class="text-xl-semibold text-ink-gray-8">
              {{ selectedRequest.from }} → {{ selectedRequest.to }}
            </h1>
            <p class="mt-1 text-md text-ink-gray-5">
              {{ selectedRequest.id }} · {{ selectedRequest.purpose }}
            </p>
          </div>
          <Badge
            variant="subtle"
            :theme="statusTone[selectedRequest.status].theme"
            :label="selectedRequest.status"
            class="shrink-0"
          />
        </div>

        <p class="mt-3 text-p-base text-ink-gray-7">
          {{ selectedRequest.description }}
        </p>

        <!-- Meta chips: the same controls as the list, laid out as a
             wrapping row instead of a side panel. -->
        <div class="mt-6 flex flex-wrap items-center gap-2">
          <Button icon-left="lucide-calendar">
            {{ selectedRequest.dates }}
          </Button>
          <Button :icon-left="modeIcon[selectedRequest.mode]">
            {{ selectedRequest.mode }}
          </Button>
          <Button icon-left="lucide-banknote">
            {{ formatCost(selectedRequest.cost) }}
          </Button>
          <Button>
            <template #prefix>
              <Avatar :label="selectedRequest.employee" size="xs" />
            </template>
            {{ selectedRequest.employee }}
          </Button>
        </div>

        <div class="mt-8 border-t pt-5">
          <h2 class="text-base-semibold text-ink-gray-8">Trip details</h2>

          <div class="mt-4 space-y-4">
            <div class="flex items-start justify-between gap-4">
              <span class="text-md text-ink-gray-5">Departure</span>
              <span class="text-md-medium text-ink-gray-8">
                {{ selectedRequest.departure }}
              </span>
            </div>
            <div class="flex items-start justify-between gap-4">
              <span class="text-md text-ink-gray-5">Return</span>
              <span class="text-md-medium text-ink-gray-8">
                {{ selectedRequest.returnDate }}
              </span>
            </div>
            <div class="flex items-start justify-between gap-4">
              <span class="text-md text-ink-gray-5">Duration</span>
              <span class="text-md-medium text-ink-gray-8">
                {{ selectedRequest.duration }}
              </span>
            </div>
            <div
              v-if="selectedRequest.advance"
              class="flex items-start justify-between gap-4"
            >
              <span class="text-md text-ink-gray-5">Advance</span>
              <span class="text-md-medium text-ink-gray-8">
                {{ formatCost(selectedRequest.advance) }}
              </span>
            </div>
          </div>

          <div
            v-if="selectedRequest.deviation"
            class="mt-5 rounded-lg bg-surface-amber-1 p-3"
          >
            <p class="text-sm-medium text-ink-amber-7">Policy deviation</p>
            <p class="mt-1 text-md text-ink-gray-7">
              {{ selectedRequest.deviation }}
            </p>
          </div>
        </div>
      </div>
    </template>

    <template #nav>
      <MobileNav>
        <MobileNavItem
          label="Home"
          icon="lucide-house"
          :active="navTab === 'home'"
          @click="navTab = 'home'"
        />
        <MobileNavItem
          label="Request"
          icon="lucide-plane"
          :active="navTab === 'request'"
          @click="navTab = 'request'"
        />
        <MobileNavItem
          label="You"
          :active="navTab === 'you'"
          @click="navTab = 'you'"
        >
          <template #default="{ active }">
            <Avatar
              :label="me"
              size="md"
              :class="active ? 'ring-2 ring-outline-gray-4' : ''"
            />
          </template>
        </MobileNavItem>
      </MobileNav>
    </template>
  </MobileShell>
</template>
