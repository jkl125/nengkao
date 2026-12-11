import { readonly, ref } from 'vue'

const STORAGE_KEY = 'nengkao.learning-encouragement.enabled'

function readPreference(): boolean {
  try {
    return typeof window === 'undefined' || window.localStorage.getItem(STORAGE_KEY) !== 'false'
  } catch {
    return true
  }
}

// Only a display preference is stored; no mood, answer or account data is saved.
const enabled = ref(readPreference())

export function useLearningEncouragement() {
  function toggleEncouragement() {
    enabled.value = !enabled.value
    try {
      window.localStorage.setItem(STORAGE_KEY, String(enabled.value))
    } catch {
      // Storage may be unavailable; the preference still works for this page.
    }
  }
  return { encouragementEnabled: readonly(enabled), toggleEncouragement }
}
