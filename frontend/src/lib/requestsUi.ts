import { ref } from 'vue'

// Shared UI state for the mobile Requests header controls.
// AppHeader shows search/filter icons on the requests route; TravelRequests
// renders the corresponding controls.
export const mobileRequestsSearchOpen = ref(false)
export const mobileRequestsFilterOpen = ref(false)
export const mobileRequestsFilterActive = ref(false)
