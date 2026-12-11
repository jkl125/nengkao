import { common } from '@kit.AbilityKit';
import { preferences } from '@kit.ArkData';
import { util } from '@kit.ArkTS';

interface PendingCreation { signature: string; id: string; }
export interface CreationIntentResult { requestId: string; persisted: boolean; }
let tail: Promise<void> = Promise.resolve();
const KEY: string = 'pendingSimulationCreation';

// Non-secret UI intent metadata only. Never contains a Cookie, password or model key.
// Serialized across page instances; an older completion cannot erase a newer intent.
export class SimulationCreateIntent {
  private pending: PendingCreation | undefined = undefined;

  begin(ctx: common.UIAbilityContext, signature: string): Promise<CreationIntentResult> {
    const run = async (): Promise<CreationIntentResult> => {
      let store: preferences.Preferences | undefined = undefined;
      try {
        store = await preferences.getPreferences(ctx, 'nengkao-simulation-intent');
        const raw = store.getSync(KEY, '') as string;
        if (raw) {
          const saved = JSON.parse(raw) as PendingCreation;
          if (typeof saved.signature === 'string' && typeof saved.id === 'string' && /^[A-Za-z0-9_-]{1,64}$/.test(saved.id)) {
            this.pending = saved;
          }
        }
      } catch (e) { /* Memory retries remain available if UI preferences fail. */ }
      if (!this.pending || this.pending.signature !== signature) {
        this.pending = { signature: signature, id: util.generateRandomUUID() };
      }
      const current = this.pending;
      let saved = false;
      if (store) {
        try { store.putSync(KEY, JSON.stringify(current)); await store.flush(); saved = true; }
        catch (e) { /* No secret material is involved and no alternative store is used. */ }
      }
      return { requestId: current.id, persisted: saved };
    };
    const result = tail.then(run, run);
    tail = result.then((): void => {}, (): void => {});
    return result;
  }

  finish(ctx: common.UIAbilityContext, requestId: string): Promise<void> {
    const run = async (): Promise<void> => {
      if (this.pending && this.pending.id === requestId) { this.pending = undefined; }
      try {
        const store = await preferences.getPreferences(ctx, 'nengkao-simulation-intent');
        const raw = store.getSync(KEY, '') as string;
        if (raw) {
          const current = JSON.parse(raw) as PendingCreation;
          if (current.id === requestId) { store.deleteSync(KEY); await store.flush(); }
        }
      } catch (e) { /* Failed cleanup can only replay the same owned paper on a later retry. */ }
    };
    const result = tail.then(run, run);
    tail = result.then((): void => {}, (): void => {});
    return result;
  }
}
