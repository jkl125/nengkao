// A request id belongs to one creation intent. Uncertain failures keep it across reloads;
// confirmed success or a different configuration starts a new intent. No credentials stored.
export interface IntentStorage {
  getItem(key: string): string | null
  setItem(key: string, value: string): void
  removeItem(key: string): void
}
interface PendingIntent { signature: string; id: string }
const STORAGE_KEY = 'nengkao:simulation-create-intent'
export class SimulationCreationIntent {
  private pending: PendingIntent | null = null
  private restored = false
  constructor(private storage?: IntentStorage, private newId: () => string = () => {
    const bytes = new Uint8Array(16)
    crypto.getRandomValues(bytes)
    return Array.from(bytes, b => b.toString(16).padStart(2, '0')).join('')
  }) {}
  begin(signature: string): string {
    if (!this.restored) {
      this.restored = true
      try {
        const saved = JSON.parse(this.storage?.getItem(STORAGE_KEY) || 'null')
        if (saved && typeof saved.signature === 'string' && typeof saved.id === 'string' && /^[A-Za-z0-9_-]{1,64}$/.test(saved.id)) this.pending = saved
      } catch { /* A damaged/unavailable UI store must not prevent creation. */ }
    }
    if (this.pending?.signature === signature) return this.pending.id
    this.pending = { signature, id: this.newId() }
    try { this.storage?.setItem(STORAGE_KEY, JSON.stringify(this.pending)) } catch { /* In-memory retries still share the id. */ }
    return this.pending.id
  }
  complete(id: string): void {
    if (this.pending?.id === id) this.clear()
  }
  clear(): void {
    this.pending = null
    try { this.storage?.removeItem(STORAGE_KEY) } catch { /* Storage may be unavailable. */ }
  }
}
