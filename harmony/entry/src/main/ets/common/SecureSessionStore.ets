import { asset } from '@kit.AssetStoreKit';
import { util } from '@kit.ArkTS';

// 仅服务登录恢复的系统关键资产存储（Asset Store Kit）。
// 只保存一条“规范化服务 origin + 会话 Cookie”的关键资产；不保存密码，
// 不写入 Preferences/PersistentStorage 明文，也不用硬编码密钥“加密”。
// 安全存储失败时返回明确结果，由 AppStore 降级为“仅本次会话有效”，绝不回退明文。
//
// 关键资产属性（API 11 起可用，API 12 起另有同步接口，本模块只用 Promise 版）：
// - ACCESSIBILITY = DEVICE_UNLOCKED：解锁状态时才可访问（未设锁屏密码时等同开机可访问）。
// - AUTH_TYPE = NONE：不额外索要生物识别/PIN。
// - SYNC_TYPE = NEVER：不跨设备同步。
// - 不设置 IS_PERSISTENT：默认卸载即清除，也不需要 ohos.permission.STORE_PERSISTENT_DATA。
// - CONFLICT_RESOLUTION = OVERWRITE：同一别名原子覆盖，避免“先删后写”中间态。

export interface StoredSession {
  origin: string;
  cookie: string;
}

export interface LoadSessionResult {
  state: string; // ok | absent | unavailable | corrupt
  session?: StoredSession;
  detail: string;
}

export interface SaveSessionResult {
  persisted: boolean;
  detail: string;
}

export interface ClearSessionResult {
  cleared: boolean;
  detail: string;
}

export class SecureStoreError extends Error {
  code: number = 0;
  kind: string = 'unavailable';

  constructor(message: string, kind: string, code: number) {
    super(message);
    this.kind = kind;
    this.code = code;
  }
}

export interface SecureAssetBackend {
  writePayload(payload: string): Promise<void>;
  readPayload(): Promise<string | undefined>;
  erasePayload(): Promise<void>;
}

interface AssetError {
  code?: number;
  message?: string;
}

const ALIAS_TEXT: string = 'nengkao.session.v1';
const MAX_PAYLOAD_CHARS: number = 2048;

export function stringToBytes(text: string): Uint8Array {
  const encoder = new util.TextEncoder();
  return encoder.encodeInto(text);
}

// 会话 Cookie、origin 与 JSON 均为 ASCII；遇到非 ASCII 视为损坏，
// 不依赖不同 API 版本间略有差异的解码器接口。
function bytesToAscii(bytes: Uint8Array): string {
  let out: string = '';
  for (let i = 0; i < bytes.length; i++) {
    const b = bytes[i];
    if (b > 127) {
      throw new SecureStoreError('payload is not ascii', 'corrupt', 24000007);
    }
    out = out + String.fromCharCode(b);
  }
  return out;
}

// 规范化到 scheme://host[:port]：去路径/查询/片段，scheme 与 host 小写，去默认端口，拒绝内嵌凭据。
export function normalizeHttpOrigin(input: string): string {
  const text = input.trim();
  const m = text.match(/^([A-Za-z][A-Za-z0-9+.-]*):\/\/([^\/?#]+)(?:[\/?#].*)?$/);
  if (!m) {
    return '';
  }
  const scheme: string = m[1].toLowerCase();
  if (scheme !== 'http' && scheme !== 'https') {
    return '';
  }
  const authority: string = m[2];
  if (authority.indexOf('@') >= 0) {
    return '';
  }
  let host: string = '';
  let port: string = '';
  if (authority.charAt(0) === '[') {
    const close = authority.indexOf(']');
    if (close < 0) {
      return '';
    }
    host = authority.substring(0, close + 1);
    const rest = authority.substring(close + 1);
    if (rest.length > 0) {
      if (rest.charAt(0) !== ':') {
        return '';
      }
      port = rest.substring(1);
    }
  } else {
    const colon = authority.lastIndexOf(':');
    if (colon > 0 && authority.indexOf(':') === colon) {
      host = authority.substring(0, colon);
      port = authority.substring(colon + 1);
    } else {
      host = authority;
    }
    if (host.indexOf(':') >= 0) {
      return '';
    }
  }
  if (host.length === 0) {
    return '';
  }
  if (port.length > 0) {
    if (!/^[0-9]{1,5}$/.test(port)) {
      return '';
    }
    const p = parseInt(port, 10);
    if (p < 1 || p > 65535) {
      return '';
    }
    if ((scheme === 'http' && p === 80) || (scheme === 'https' && p === 443)) {
      port = '';
    }
  }
  return scheme + '://' + host.toLowerCase() + (port.length > 0 ? ':' + port : '');
}

export function isValidSessionCookie(cookie: string): boolean {
  return /^nengkao_sid=[A-Za-z0-9._~%-]{1,512}$/.test(cookie);
}

function errorDetail(e: Error): string {
  const err = e as SecureStoreError;
  if (err.code > 0) {
    return 'asset-' + err.code.toString();
  }
  return 'asset-error';
}

export class AssetKitBackend implements SecureAssetBackend {
  private attributes(withSecret: string): asset.AssetMap {
    const attrs: asset.AssetMap = new Map();
    attrs.set(asset.Tag.ALIAS, stringToBytes(ALIAS_TEXT));
    attrs.set(asset.Tag.ACCESSIBILITY, asset.Accessibility.DEVICE_UNLOCKED);
    attrs.set(asset.Tag.AUTH_TYPE, asset.AuthType.NONE);
    attrs.set(asset.Tag.SYNC_TYPE, asset.SyncType.NEVER);
    if (withSecret.length > 0) {
      attrs.set(asset.Tag.SECRET, stringToBytes(withSecret));
      attrs.set(asset.Tag.CONFLICT_RESOLUTION, asset.ConflictResolution.OVERWRITE);
    }
    return attrs;
  }

  async writePayload(payload: string): Promise<void> {
    if (payload.length > MAX_PAYLOAD_CHARS) {
      throw new SecureStoreError('payload too large', 'unavailable', 401);
    }
    try {
      await asset.add(this.attributes(payload));
    } catch (e) {
      const err = e as AssetError;
      throw new SecureStoreError('asset add failed', 'unavailable', err.code ? err.code : 0);
    }
  }

  async readPayload(): Promise<string | undefined> {
    // 只按别名查询，避免未来调整访问属性后旧资产查询不到。
    const query: asset.AssetMap = new Map();
    query.set(asset.Tag.ALIAS, stringToBytes(ALIAS_TEXT));
    query.set(asset.Tag.RETURN_TYPE, asset.ReturnType.ALL);
    try {
      const rows = await asset.query(query);
      if (!rows || rows.length === 0) {
        return undefined;
      }
      const secret = rows[0].get(asset.Tag.SECRET) as Uint8Array;
      if (!secret) {
        throw new SecureStoreError('asset secret missing', 'corrupt', 24000007);
      }
      return bytesToAscii(secret);
    } catch (e) {
      if (e instanceof SecureStoreError) {
        throw e as SecureStoreError;
      }
      const err = e as AssetError;
      if (err.code === 24000002) {
        return undefined;
      }
      const kind = err.code === 24000007 ? 'corrupt' : 'unavailable';
      throw new SecureStoreError('asset query failed', kind, err.code ? err.code : 0);
    }
  }

  async erasePayload(): Promise<void> {
    // 只按别名删除，确保退出/切服能清掉本应用保存的那一条会话资产。
    const query: asset.AssetMap = new Map();
    query.set(asset.Tag.ALIAS, stringToBytes(ALIAS_TEXT));
    try {
      await asset.remove(query);
    } catch (e) {
      const err = e as AssetError;
      if (err.code === 24000002) {
        return;
      }
      throw new SecureStoreError('asset remove failed', 'unavailable', err.code ? err.code : 0);
    }
  }
}

// 所有读写在同一条队列上串行；clear() 立即推进 epoch，使此前发起但尚未执行的保存失效，
// 因此“退出/切服”和“在途 Cookie 安全保存”不会互相复活。
export class SecureSessionStore {
  private backend: SecureAssetBackend;
  private epoch: number = 0;
  private tail: Promise<void> = Promise.resolve();

  constructor(backend: SecureAssetBackend) {
    this.backend = backend;
  }

  currentEpoch(): number {
    return this.epoch;
  }

  whenIdle(): Promise<void> {
    return this.tail;
  }

  save(origin: string, cookie: string, epochAtIssue: number): Promise<SaveSessionResult> {
    const op = async (): Promise<SaveSessionResult> => {
      if (epochAtIssue !== this.epoch) {
        return { persisted: false, detail: 'stale' };
      }
      const normalized = normalizeHttpOrigin(origin);
      if (normalized.length === 0 || normalized !== origin) {
        return { persisted: false, detail: 'origin' };
      }
      if (!isValidSessionCookie(cookie)) {
        return { persisted: false, detail: 'cookie' };
      }
      const session: StoredSession = { origin: normalized, cookie: cookie };
      try {
        await this.backend.writePayload(JSON.stringify(session));
        return { persisted: true, detail: '' };
      } catch (e) {
        return { persisted: false, detail: errorDetail(e as Error) };
      }
    };
    const run = (): Promise<SaveSessionResult> => op();
    const result = this.tail.then(run, run);
    this.tail = result.then((): void => {}, (): void => {});
    return result;
  }

  load(): Promise<LoadSessionResult> {
    const op = async (): Promise<LoadSessionResult> => {
      let payload: string | undefined = undefined;
      try {
        payload = await this.backend.readPayload();
      } catch (e) {
        const err = e as SecureStoreError;
        return {
          state: err.kind === 'corrupt' ? 'corrupt' : 'unavailable',
          detail: errorDetail(e as Error)
        };
      }
      if (payload === undefined) {
        return { state: 'absent', detail: '' };
      }
      try {
        const obj = JSON.parse(payload) as StoredSession;
        const origin = normalizeHttpOrigin(obj.origin ? obj.origin : '');
        const cookie = obj.cookie ? obj.cookie : '';
        if (origin.length === 0 || origin !== obj.origin || !isValidSessionCookie(cookie)) {
          try {
            await this.backend.erasePayload();
          } catch (e2) {
            // 损坏数据清除失败时仍返回 corrupt，由调用方提示重新登录
          }
          return { state: 'corrupt', detail: 'format' };
        }
        const session: StoredSession = { origin: origin, cookie: cookie };
        return { state: 'ok', session: session, detail: '' };
      } catch (e) {
        try {
          await this.backend.erasePayload();
        } catch (e2) {
          // 解析失败时尽力清除，失败不影响返回 corrupt
        }
        return { state: 'corrupt', detail: 'parse' };
      }
    };
    const run = (): Promise<LoadSessionResult> => op();
    const result = this.tail.then(run, run);
    this.tail = result.then((): void => {}, (): void => {});
    return result;
  }

  clear(): Promise<ClearSessionResult> {
    this.epoch = this.epoch + 1;
    const op = async (): Promise<ClearSessionResult> => {
      try {
        await this.backend.erasePayload();
        return { cleared: true, detail: '' };
      } catch (e) {
        return { cleared: false, detail: errorDetail(e as Error) };
      }
    };
    const run = (): Promise<ClearSessionResult> => op();
    const result = this.tail.then(run, run);
    this.tail = result.then((): void => {}, (): void => {});
    return result;
  }
}
