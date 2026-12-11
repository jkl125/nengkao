// 无设备受控验收：真实转译并执行 AppStore / StudyApi / SecureSessionStore，
// 注入 Asset Store Kit、NetworkKit(http) 与 Preferences 的受控实现，验证登录恢复时序与安全属性。
// 运行：node scripts/acceptance/secure-login/run.mjs
// 说明：这是“受控行为”验证（按接口契约实现的假服务端与假安全存储），
//       不代表真机、ArkUI 编译、真实 Asset Store Kit 或真实后端验收。
import fs from 'node:fs';
import path from 'node:path';
import crypto from 'node:crypto';
import ts from 'typescript';

const ROOT = process.cwd();
const ETS = path.join(ROOT, 'harmony', 'entry', 'src', 'main', 'ets');
const OUT_JSON = path.join(ROOT, 'docs', 'collaboration', 'Claude-安全登录恢复-验证结果.json');

const results = [];
function check(name, cond, detail) {
  results.push({ name, result: cond ? 'PASS' : 'FAIL', detail: detail || '' });
  console.log(`[${cond ? 'PASS' : 'FAIL'}] ${name} :: ${detail || ''}`);
}
function sleep(ms) { return new Promise((r) => setTimeout(r, ms)); }
const sha = (p) => crypto.createHash('sha256').update(fs.readFileSync(p)).digest('hex');

// ---------- 转译 ----------
const SOURCE = {
  StudyApi: path.join(ETS, 'common', 'StudyApi.ets'),
  SecureSessionStore: path.join(ETS, 'common', 'SecureSessionStore.ets'),
  AppStore: path.join(ETS, 'common', 'AppStore.ets')
};
const compiled = {};
const syntaxErrors = {};
for (const [name, file] of Object.entries(SOURCE)) {
  const src = fs.readFileSync(file, 'utf8');
  const out = ts.transpileModule(src, {
    fileName: file,
    reportDiagnostics: true,
    compilerOptions: { module: ts.ModuleKind.CommonJS, target: ts.ScriptTarget.ES2020, strict: true }
  });
  const errs = (out.diagnostics || []).filter((d) => d.category === ts.DiagnosticCategory.Error);
  syntaxErrors[name] = errs.map((d) => ts.flattenDiagnosticMessageText(d.messageText, ' '));
  compiled[name] = out.outputText;
}
check('三个原生模块可被 TypeScript 转译（0 语法错误）',
  Object.values(syntaxErrors).every((e) => e.length === 0),
  JSON.stringify(syntaxErrors));

// ---------- 受控平台实现 ----------
const utilStub = {
  TextEncoder: class {
    encodeInto(text) { return new Uint8Array(Buffer.from(text, 'utf8')); }
  }
};

function makeTagEnums() {
  const BOOL = 0x01000000;
  const NUMBER = 0x02000000;
  const BYTES = 0x03000000;
  return {
    Tag: {
      SECRET: BYTES | 0x01, ALIAS: BYTES | 0x02, ACCESSIBILITY: NUMBER | 0x03,
      AUTH_TYPE: NUMBER | 0x05, SYNC_TYPE: NUMBER | 0x10, IS_PERSISTENT: BOOL | 0x11,
      DATA_LABEL_NORMAL_1: BYTES | 0x30, RETURN_TYPE: NUMBER | 0x40, CONFLICT_RESOLUTION: NUMBER | 0x44
    },
    Accessibility: { DEVICE_POWERED_ON: 0, DEVICE_FIRST_UNLOCKED: 1, DEVICE_UNLOCKED: 2 },
    AuthType: { NONE: 0, ANY: 0xFF },
    SyncType: { NEVER: 0, THIS_DEVICE: 1, TRUSTED_DEVICE: 2 },
    ConflictResolution: { OVERWRITE: 0, THROW_ERROR: 1 },
    ReturnType: { ALL: 0, ATTRIBUTES: 1 }
  };
}

function makeAssetService() {
  const enums = makeTagEnums();
  const records = new Map();
  const decode = (v) => Buffer.from(v).toString('utf8');
  const service = {
    enums, records, failAdd: false, failQuery: false, failRemove: false, delayAddMs: 0,
    lastAttrs: null, addCalls: 0, queryCalls: 0, removeCalls: 0
  };
  service.api = {
    Tag: enums.Tag,
    Accessibility: enums.Accessibility,
    AuthType: enums.AuthType,
    SyncType: enums.SyncType,
    ConflictResolution: enums.ConflictResolution,
    ReturnType: enums.ReturnType,
    async add(attrs) {
      service.addCalls++;
      if (service.failAdd) { throw Object.assign(new Error('asset service unavailable'), { code: 24000001 }); }
      if (service.delayAddMs > 0) { await sleep(service.delayAddMs); }
      const alias = decode(attrs.get(enums.Tag.ALIAS));
      const conflict = attrs.get(enums.Tag.CONFLICT_RESOLUTION);
      if (records.has(alias) && conflict !== enums.ConflictResolution.OVERWRITE) {
        throw Object.assign(new Error('duplicated'), { code: 24000003 });
      }
      records.set(alias, new Map(attrs));
      service.lastAttrs = new Map(attrs);
    },
    async update(query, attrs) {
      const alias = decode(query.get(enums.Tag.ALIAS));
      if (!records.has(alias)) { throw Object.assign(new Error('not found'), { code: 24000002 }); }
      const merged = new Map(records.get(alias));
      for (const [k, v] of attrs) { merged.set(k, v); }
      records.set(alias, merged);
      service.lastAttrs = merged;
    },
    async query(query) {
      service.queryCalls++;
      if (service.failQuery) { throw Object.assign(new Error('asset service unavailable'), { code: 24000001 }); }
      const alias = decode(query.get(enums.Tag.ALIAS));
      if (!records.has(alias)) { throw Object.assign(new Error('not found'), { code: 24000002 }); }
      return [new Map(records.get(alias))];
    },
    async remove(query) {
      service.removeCalls++;
      if (service.failRemove) { throw Object.assign(new Error('asset service unavailable'), { code: 24000001 }); }
      const alias = decode(query.get(enums.Tag.ALIAS));
      if (!records.has(alias)) { throw Object.assign(new Error('not found'), { code: 24000002 }); }
      records.delete(alias);
    }
  };
  return service;
}
function storedSecret(service) {
  const enums = service.enums;
  for (const attrs of service.records.values()) {
    const bytes = attrs.get(enums.Tag.SECRET);
    if (bytes) { return Buffer.from(bytes).toString('utf8'); }
  }
  return '';
}

function makePrefsData() { return new Map(); }
function makePreferences(data) {
  return {
    async getPreferences(ctx, name) {
      if (!data.has(name)) { data.set(name, new Map()); }
      const store = data.get(name);
      return {
        getSync(key, def) { return store.has(key) ? store.get(key) : def; },
        putSync(key, value) { store.set(key, value); },
        async flush() {}
      };
    }
  };
}
function prefsOf(data) { return data.get('nengkao-native') || new Map(); }

function makeHttp(backend) {
  return {
    RequestMethod: { GET: 'GET', POST: 'POST', PUT: 'PUT', DELETE: 'DELETE' },
    createHttp() {
      return {
        async request(url, options) { return backend.request(url, options); },
        destroy() {}
      };
    }
  };
}

function makeBackend() {
  const b = {
    sessions: new Map(),
    users: new Map([['alice', 'pw-alice'], ['bob', 'pw-bob']]),
    seq: 1,
    networkDown: false,
    delays: new Map(),
    rotateOnExams: true,
    authStatus401: false,
    authStatusOverrideOnce: null,
    authStatusFalseSids: new Set(),
    firstAuthStatusDelayOnce: 0,
    guestCalls: 0, loginCalls: 0, registerCalls: 0, authStatusCalls: 0, examsCalls: 0, logoutCalls: 0,
    authStatusSids: []
  };
  b.reply = (code, obj) => ({ responseCode: code, result: JSON.stringify(obj), header: {}, cookies: undefined });
  b.makeSid = (p) => p + (b.seq++);
  b.okSession = (user) => {
    const sid = b.makeSid(user ? 'u' : 'g');
    b.sessions.set(sid, { user });
    const r = b.reply(200, { authenticated: !!user, username: user });
    r.header['Set-Cookie'] = 'nengkao_sid=' + sid + '; Path=/';
    return r;
  };
  b.request = async (url, options) => {
    const u = new URL(url);
    const route = u.pathname;
    const method = options.method || 'GET';
    // 覆盖值在请求到达时捕获，避免延迟期间被后续请求消费。
    let statusOverride = null;
    if (method === 'GET' && route === '/api/auth/status' && b.authStatusOverrideOnce !== null) {
      statusOverride = b.authStatusOverrideOnce;
      b.authStatusOverrideOnce = null;
    }
    let extraDelay = 0;
    if (method === 'GET' && route === '/api/auth/status' && b.firstAuthStatusDelayOnce > 0) {
      extraDelay = b.firstAuthStatusDelayOnce;
      b.firstAuthStatusDelayOnce = 0;
    }
    const delay = (b.delays.get(route) || 0) + extraDelay;
    if (delay > 0) { await sleep(delay); }
    if (b.networkDown) { throw new Error('network down'); }
    const header = options.header || {};
    const cookieText = header.Cookie || '';
    const m = /nengkao_sid=([^;,\s]+)/.exec(cookieText);
    const sid = m ? m[1] : '';
    const bodyText = options.extraData || '';
    const body = bodyText ? JSON.parse(bodyText) : {};
    if (method === 'POST' && route === '/api/session') {
      b.guestCalls++;
      return b.okSession(null);
    }
    if (method === 'POST' && route === '/api/auth/login') {
      b.loginCalls++;
      if (b.users.get(body.username) !== body.password) { return b.reply(401, { detail: '用户名或密码错误' }); }
      return b.okSession(body.username);
    }
    if (method === 'POST' && route === '/api/auth/register') {
      b.registerCalls++;
      if (b.users.has(body.username)) { return b.reply(409, { detail: '账号已存在' }); }
      b.users.set(body.username, body.password);
      return b.okSession(body.username);
    }
    if (method === 'GET' && route === '/api/auth/status') {
      b.authStatusCalls++;
      b.authStatusSids.push(sid);
      if (b.authStatus401) { return b.reply(401, { detail: '登录已过期' }); }
      if (statusOverride === 'false') { return b.reply(200, { authenticated: false, username: null }); }
      if (b.authStatusFalseSids.has(sid)) { return b.reply(200, { authenticated: false, username: null }); }
      const s = b.sessions.get(sid);
      if (s && s.user) { return b.reply(200, { authenticated: true, username: s.user }); }
      return b.reply(200, { authenticated: false, username: null });
    }
    if (method === 'GET' && route === '/api/exams') {
      b.examsCalls++;
      const s = b.sessions.get(sid);
      if (!s) { return b.reply(401, { detail: '登录已过期或尚未连接' }); }
      let rotated = '';
      if (b.rotateOnExams && s.user) {
        rotated = b.makeSid('u');
        b.sessions.set(rotated, s);
        b.sessions.delete(sid);
      }
      const r = b.reply(200, { exams: [], current_exam_id: null });
      if (rotated) { r.header['Set-Cookie'] = 'nengkao_sid=' + rotated + '; Path=/'; }
      return r;
    }
    if (method === 'POST' && route === '/api/auth/logout') {
      b.logoutCalls++;
      if (sid.length > 0) { b.sessions.delete(sid); }
      return b.okSession(null);
    }
    return b.reply(404, { detail: 'not found' });
  };
  return b;
}

function makeRuntime(backend, assetService, prefsData) {
  const appStorage = { values: new Map(), setOrCreate(k, v) { this.values.set(k, v); } };
  const httpStub = makeHttp(backend);
  const prefsStub = makePreferences(prefsData);
  const cache = new Map();
  function exec(name) {
    if (cache.has(name)) { return cache.get(name).exports; }
    const module = { exports: {} };
    cache.set(name, module);
    const factory = new Function('exports', 'module', 'require', 'AppStorage', compiled[name] + '\n//# sourceURL=' + name + '.js');
    const req = (id) => {
      if (id === '@kit.NetworkKit') { return { http: httpStub }; }
      if (id === '@kit.AssetStoreKit') { return { asset: assetService.api }; }
      if (id === '@kit.ArkTS') { return { util: utilStub }; }
      if (id === '@kit.AbilityKit') { return { common: {} }; }
      if (id === '@kit.ArkData') { return { preferences: prefsStub }; }
      if (id === './StudyApi') { return exec('StudyApi'); }
      if (id === './SecureSessionStore') { return exec('SecureSessionStore'); }
      throw new Error('unexpected import ' + id);
    };
    factory(module.exports, module, req, appStorage);
    return module.exports;
  }
  const storeModule = exec('SecureSessionStore');
  const appModule = exec('AppStore');
  return { app: appModule.AppStore, storeModule, exec, appStorage };
}

const SERVER_A = 'http://127.0.0.1:18080';
const SERVER_B = 'http://127.0.0.1:18081';

async function seedLoggedIn(assetService, prefsData, backend, username) {
  const user = username || 'alice';
  const rt = makeRuntime(backend, assetService, prefsData);
  const ctx = { name: 'seed-context' };
  await rt.app.loadServer(ctx);
  const c = await rt.app.connect(ctx, SERVER_A);
  if (c.mode !== 'guest') { throw new Error('seed connect mode=' + c.mode); }
  const api = rt.app.ensureApi();
  const a = await api.login(user, 'pw-' + user);
  await rt.app.markLoggedIn(a.username);
  await rt.app.secure.whenIdle();
  return { rt, ctx, app: rt.app, api };
}
async function restart(assetService, prefsData, backend) {
  const rt = makeRuntime(backend, assetService, prefsData);
  const ctx = { name: 'restart-context' };
  await rt.app.loadServer(ctx);
  return { rt, ctx, app: rt.app };
}
function resetCounters(backend) {
  backend.guestCalls = 0;
  backend.loginCalls = 0;
  backend.registerCalls = 0;
  backend.authStatusCalls = 0;
  backend.examsCalls = 0;
  backend.logoutCalls = 0;
  backend.authStatusSids = [];
}
async function expectThrow(fn) {
  try { await fn(); return ''; } catch (e) { return (e && e.message) || 'error'; }
}

// ---------- 1. origin 规范化与 Cookie 校验（真实模块导出） ----------
{
  const rt = makeRuntime(makeBackend(), makeAssetService(), makePrefsData());
  const { normalizeHttpOrigin, isValidSessionCookie } = rt.storeModule;
  check('origin 规范化：scheme/host 小写、去默认端口与路径',
    normalizeHttpOrigin('HTTP://Example.COM:80/a/b?q=1#x') === 'http://example.com' &&
    normalizeHttpOrigin('https://Example.com:443/') === 'https://example.com',
    normalizeHttpOrigin('HTTP://Example.COM:80/a/b?q=1#x'));
  check('origin 规范化：保留非默认端口与 IPv6',
    normalizeHttpOrigin('http://127.0.0.1:18080/x') === 'http://127.0.0.1:18080' &&
    normalizeHttpOrigin('http://[::1]:18080/x') === 'http://[::1]:18080',
    normalizeHttpOrigin('http://[::1]:18080/x'));
  check('origin 规范化：拒绝内嵌凭据/非法协议/非法端口',
    normalizeHttpOrigin('http://user:pw@host:80') === '' &&
    normalizeHttpOrigin('ftp://host') === '' &&
    normalizeHttpOrigin('http://host:99999') === '',
    'reject rules');
  check('Cookie 校验只接受 nengkao_sid 且字符受限',
    isValidSessionCookie('nengkao_sid=abc-123') === true &&
    isValidSessionCookie('nengkao_sid=a; b') === false &&
    isValidSessionCookie('other=abc') === false,
    'cookie rule');
}

// ---------- 2. 安全存储模块：注入后端、属性、时序 ----------
{
  const rt = makeRuntime(makeBackend(), makeAssetService(), makePrefsData());
  const { SecureSessionStore } = rt.storeModule;
  // 独立实例验证保存/读取往返。
  let stored = '';
  const simple = new SecureSessionStore({
    async writePayload(payload) { stored = payload; },
    async readPayload() { return stored.length > 0 ? stored : undefined; },
    async erasePayload() { stored = ''; }
  });
  const saved = await simple.save('http://x:1', 'nengkao_sid=abc', simple.currentEpoch());
  const loaded = await simple.load();
  check('可注入安全存储：保存后 load 可读回同一 origin/cookie',
    saved.persisted === true && loaded.state === 'ok' && loaded.session.origin === 'http://x:1' &&
    loaded.session.cookie === 'nengkao_sid=abc',
    JSON.stringify(loaded.session));
  // 队列时序：clear 使在途保存失效。
  let erased = 0;
  let gateRelease = null;
  const gate = new Promise((resolve) => { gateRelease = resolve; });
  const backend = {
    async writePayload(payload) { await gate; stored = payload; },
    async readPayload() { return stored.length > 0 ? stored : undefined; },
    async erasePayload() { erased++; stored = ''; }
  };
  const store = new SecureSessionStore(backend);
  const savePromise = store.save('http://x:1', 'nengkao_sid=abc', store.currentEpoch());
  const clearPromise = store.clear();
  gateRelease();
  const saveResult = await savePromise;
  const clearResult = await clearPromise;
  check('clear 会使在途保存失效（不复活旧登录）', saveResult.persisted === false && saveResult.detail === 'stale', saveResult.detail);
  check('clear 成功执行删除', clearResult.cleared === true && erased >= 1, 'erased=' + erased);
  const afterClear = await store.load();
  check('clear 后 load 为 absent', afterClear.state === 'absent', afterClear.state);
}

// ---------- 3. 登录保存：只存 Cookie + origin，属性符合安全要求 ----------
const assetService = makeAssetService();
const prefsData = makePrefsData();
const backend = makeBackend();
const seeded = await seedLoggedIn(assetService, prefsData, backend);
{
  const secret = storedSecret(assetService);
  const payload = secret ? JSON.parse(secret) : {};
  const attrs = assetService.lastAttrs;
  const Tag = assetService.enums.Tag;
  const enums = assetService.enums;
  check('登录成功后安全存储恰有一条会话资产', assetService.records.size === 1, 'records=' + assetService.records.size);
  check('安全资产绑定规范化 origin 与当前 Cookie',
    payload.origin === SERVER_A && payload.cookie === seeded.app.api.sessionCookie(),
    payload.origin + ' / ' + (payload.cookie || '').slice(0, 16) + '…');
  check('安全属性：解锁可访问 / 不认证 / 不跨设备同步 / 卸载不保留',
    attrs.get(Tag.ACCESSIBILITY) === enums.Accessibility.DEVICE_UNLOCKED &&
    attrs.get(Tag.AUTH_TYPE) === enums.AuthType.NONE &&
    attrs.get(Tag.SYNC_TYPE) === enums.SyncType.NEVER &&
    attrs.get(Tag.IS_PERSISTENT) === undefined,
    'accessibility=' + attrs.get(Tag.ACCESSIBILITY));
  check('安全属性：同一别名原子覆盖（OVERWRITE）',
    attrs.get(Tag.CONFLICT_RESOLUTION) === enums.ConflictResolution.OVERWRITE,
    'conflict=' + attrs.get(Tag.CONFLICT_RESOLUTION));
  check('安全存储不含密码，Preferences 不含 Cookie',
    secret.indexOf('pw-alice') < 0 &&
    JSON.stringify([...prefsOf(prefsData).entries()]).indexOf('nengkao_sid') < 0 &&
    !prefsOf(prefsData).has('sessionCookie'),
    'no plaintext credential');
  check('AppStore 身份只在服务端确认后公布', seeded.app.identity === 'alice' && seeded.app.loggedIn === true, seeded.app.identity);
}

// ---------- 4. 启动恢复成功 + 换发 Cookie 安全更新 ----------
{
  resetCounters(backend);
  const rt = await restart(assetService, prefsData, backend);
  const storedBefore = JSON.parse(storedSecret(assetService)).cookie;
  await rt.app.restoreSession(rt.ctx);
  await rt.app.secure.whenIdle();
  await sleep(5);
  const storedAfter = JSON.parse(storedSecret(assetService)).cookie;
  check('启动恢复：身份来自 auth/status 与服务端接口核验',
    rt.app.identity === 'alice' && rt.app.loggedIn === true && rt.app.restoreState === 'restored',
    rt.app.identity + '/' + rt.app.restoreState);
  check('恢复核验先使用保存的 Cookie', backend.authStatusSids.length > 0 && backend.authStatusSids[0] === storedBefore.replace('nengkao_sid=', ''),
    backend.authStatusSids.join(','));
  check('服务端换发 Cookie 后安全存储随之更新', storedAfter === rt.app.api.sessionCookie() && storedAfter !== storedBefore,
    storedAfter.slice(0, 16) + '…');
  check('恢复过程未当作访客连接覆盖会话语义', backend.guestCalls === 0, 'guestCalls=' + backend.guestCalls);
}

// ---------- 5. 断网恢复保留凭据并可重试 ----------
{
  resetCounters(backend);
  const rt = await restart(assetService, prefsData, backend);
  backend.networkDown = true;
  await rt.app.restoreSession(rt.ctx);
  const kept = assetService.records.size;
  const state = rt.app.restoreState;
  const identity = rt.app.identity;
  const logged = rt.app.loggedIn;
  check('断网恢复：不公布登录身份、不误删凭据', identity === '访客' && logged === false && kept === 1, identity + '/' + state);
  check('断网恢复：状态为连接未恢复并可重试', state === 'offline', state);
  backend.networkDown = false;
  await rt.app.restoreSession(rt.ctx);
  check('网络恢复后重试可恢复登录', rt.app.loggedIn === true && rt.app.identity === 'alice', rt.app.identity);
}

// ---------- 6. 过期/撤销确证后清除 ----------
{
  resetCounters(backend);
  const rt = await restart(assetService, prefsData, backend);
  backend.sessions.clear(); // 服务端会话已失效：auth/status 返回 authenticated=false
  await rt.app.restoreSession(rt.ctx);
  check('确证过期：清除本机安全凭据', assetService.records.size === 0, 'records=' + assetService.records.size);
  check('确证过期：不公布登录身份并提示重新登录',
    rt.app.loggedIn === false && rt.app.restoreState === 'expired' && rt.app.identity === '访客',
    rt.app.restoreState);
}
{
  // 401 分支
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  await seedLoggedIn(assets, prefs, be);
  be.authStatus401 = true;
  const rt = await restart(assets, prefs, be);
  await rt.app.restoreSession(rt.ctx);
  check('服务端 401 与断网区分：401 清除凭据', assets.records.size === 0 && rt.app.loggedIn === false, rt.app.restoreState);
}

// ---------- 7. 退出：在线/离线都清凭据，重启不自动登录 ----------
{
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  const s = await seedLoggedIn(assets, prefs, be);
  await s.app.logout();
  check('在线退出清安全凭据与身份', assets.records.size === 0 && s.app.loggedIn === false && s.app.identity === '访客', 'cleared');
  resetCounters(be);
  const rt = await restart(assets, prefs, be);
  await rt.app.restoreSession(rt.ctx);
  check('退出后重启不会自动登录', rt.app.loggedIn === false && rt.app.identity === '访客' && be.authStatusCalls === 0,
    'authStatusCalls=' + be.authStatusCalls);
}
{
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  const s = await seedLoggedIn(assets, prefs, be);
  resetCounters(be);
  be.networkDown = true;
  const err = await expectThrow(() => s.app.logout());
  check('离线退出：服务端撤销失败明确报错', err.indexOf('服务端撤销登录未得到确认') >= 0, err.slice(0, 24) + '…');
  check('离线退出：本机安全凭据与个人状态仍被清除',
    assets.records.size === 0 && s.app.loggedIn === false && s.app.identity === '访客' && s.app.api === undefined,
    'cleared');
  be.networkDown = false;
  const rt = await restart(assets, prefs, be);
  be.authStatusCalls = 0;
  await rt.app.restoreSession(rt.ctx);
  check('离线退出后重启不会自动登录回旧账号',
    rt.app.loggedIn === false && be.authStatusCalls === 0 && assets.records.size === 0,
    'authStatusCalls=' + be.authStatusCalls);
}
{
  // 退出时安全存储删除失败：标记必须阻止下次启动自动恢复，并在恢复时补清。
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  const s = await seedLoggedIn(assets, prefs, be);
  assets.failRemove = true;
  await s.app.logout();
  check('安全存储删除失败时退出仍清除个人状态并保留退出标记',
    s.app.loggedIn === false && s.app.identity === '访客' && prefsOf(prefs).get('sessionRevoked') === true &&
    assets.records.size === 1,
    'mark=' + prefsOf(prefs).get('sessionRevoked'));
  assets.failRemove = false;
  const rt = await restart(assets, prefs, be);
  resetCounters(be);
  await rt.app.restoreSession(rt.ctx);
  await rt.app.secure.whenIdle();
  check('删除失败后重启：不自动登录且补清残留凭据',
    rt.app.loggedIn === false && be.authStatusCalls === 0 && assets.records.size === 0,
    'authStatusCalls=' + be.authStatusCalls + '/records=' + assets.records.size);
}

// ---------- 8. 切换服务地址：旧登录不能在新/旧地址复活 ----------
{
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  const s = await seedLoggedIn(assets, prefs, be);
  resetCounters(be);
  const c = await s.app.connect(s.ctx, SERVER_B);
  check('切换地址：旧安全凭据被清除，按访客连接新地址',
    c.mode === 'guest' && assets.records.size === 0 && s.app.identity === '访客',
    c.mode + '/records=' + assets.records.size);
  const rt = await restart(assets, prefs, be);
  resetCounters(be);
  await rt.app.restoreSession(rt.ctx);
  check('切换地址后重启不会恢复旧地址登录', rt.app.loggedIn === false && be.authStatusCalls === 0,
    'authStatusCalls=' + be.authStatusCalls);
  // 新地址上显式登录后，凭据绑定新 origin
  const api = rt.app.ensureApi();
  if (!api) {
    await rt.app.connect(rt.ctx, SERVER_B);
  }
  const api2 = rt.app.ensureApi();
  const a = await api2.login('bob', 'pw-bob');
  await rt.app.markLoggedIn(a.username);
  const payload = JSON.parse(storedSecret(assets));
  check('新地址显式登录后凭据绑定新 origin', payload.origin === SERVER_B && rt.app.identity === 'bob', payload.origin);
}

// ---------- 9. 迟到响应 / 迟到保存不得复活登录 ----------
{
  // 9a. 退出时在途的安全保存不得把 Cookie 写回
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  const s = await seedLoggedIn(assets, prefs, be);
  assets.delayAddMs = 40;
  const p = s.api.exams(); // 触发服务端换发 Cookie → 观察者排队安全保存
  await sleep(5);
  await s.app.logout();
  await p.catch(() => {});
  await sleep(80);
  await s.app.secure.whenIdle();
  check('退出期间在途的 Cookie 保存不会复活登录', assets.records.size === 0 && s.app.loggedIn === false,
    'records=' + assets.records.size);
}
{
  // 9b. 切服后旧地址的迟到响应不得写回
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  const s = await seedLoggedIn(assets, prefs, be);
  const oldCookie = s.app.api.sessionCookie();
  be.delays.set('/api/exams', 40);
  const p = s.api.exams();
  await sleep(5);
  await s.app.connect(s.ctx, SERVER_B);
  await p.catch(() => {});
  await sleep(60);
  await s.app.secure.whenIdle();
  check('切服后旧地址迟到响应不写回安全凭据',
    assets.records.size === 0 && s.app.api.sessionCookie() !== oldCookie,
    'records=' + assets.records.size);
}
{
  // 9c. 恢复在途时切服，旧恢复结果不得公布
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  await seedLoggedIn(assets, prefs, be);
  const rt = await restart(assets, prefs, be);
  be.delays.set('/api/auth/status', 40);
  const restorePromise = rt.app.restoreSession(rt.ctx);
  await sleep(5);
  rt.app.setServer(SERVER_B);
  await restorePromise;
  await sleep(60);
  await rt.app.secure.whenIdle();
  check('恢复在途时切服：旧恢复结果不复活登录',
    rt.app.loggedIn === false && rt.app.identity === '访客' && rt.app.api === undefined && assets.records.size === 0,
    rt.app.identity + '/records=' + assets.records.size);
}

// ---------- 10. 同源连接遇断网不得改走访客 ----------
{
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  await seedLoggedIn(assets, prefs, be);
  const rt = await restart(assets, prefs, be);
  resetCounters(be);
  be.networkDown = true;
  const c = await rt.app.connect(rt.ctx, SERVER_A);
  check('同源连接遇断网：返回连接未恢复而非访客', c.mode === 'offline' && be.guestCalls === 0, c.mode + '/guest=' + be.guestCalls);
  check('同源连接遇断网：保留安全凭据', assets.records.size === 1 && rt.app.loggedIn === false, 'records=' + assets.records.size);
}

// ---------- 10b. 同源连接：200/authenticated=false 必须按过期处理 ----------
{
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  const s = await seedLoggedIn(assets, prefs, be);
  resetCounters(be);
  be.authStatusOverrideOnce = 'false';
  const c = await s.app.connect(s.ctx, SERVER_A);
  check('同源连接遇 200/false：不得标为已恢复',
    c.mode === 'guest' && s.app.loggedIn === false && s.app.identity === '访客',
    c.mode + '/' + s.app.identity);
  check('同源连接遇 200/false：清除凭据并按访客重新连接',
    assets.records.size === 0 && be.guestCalls === 1,
    'records=' + assets.records.size + '/guest=' + be.guestCalls);
}

// ---------- 10c. 同源重连成功：按新代次重绑 Cookie 观察者 ----------
{
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  const s = await seedLoggedIn(assets, prefs, be);
  resetCounters(be);
  const before = JSON.parse(storedSecret(assets)).cookie;
  const c = await s.app.connect(s.ctx, SERVER_A);
  await s.app.secure.whenIdle();
  await sleep(5);
  const after = JSON.parse(storedSecret(assets)).cookie;
  check('同源重连核验 authenticated 并调用受保护接口',
    c.mode === 'restored' && be.authStatusCalls >= 1 && be.examsCalls >= 1,
    c.mode + '/auth=' + be.authStatusCalls + '/exams=' + be.examsCalls);
  check('同源重连后换发 Cookie 仍被安全保存（观察者按新代次重绑）',
    after === s.app.api.sessionCookie() && after !== before,
    after.slice(0, 16) + '…');
}

// ---------- 10d. 旧恢复迟到的 authenticated=false 不得清掉新登录凭据 ----------
{
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  await seedLoggedIn(assets, prefs, be);
  const rt = await restart(assets, prefs, be);
  resetCounters(be);
  const storedSid = JSON.parse(storedSecret(assets)).cookie.replace('nengkao_sid=', '');
  be.authStatusFalseSids.add(storedSid);
  be.firstAuthStatusDelayOnce = 40; // 旧恢复的 authStatus 延迟返回 false
  const restorePromise = rt.app.restoreSession(rt.ctx);
  await sleep(5);
  const c = await rt.app.connect(rt.ctx, SERVER_A); // 快速路径：false → 访客连接
  const bobApi = rt.app.ensureApi();
  const a = await bobApi.login('bob', 'pw-bob');
  await rt.app.markLoggedIn(a.username);
  await restorePromise;
  await sleep(60);
  await rt.app.secure.whenIdle();
  const payload = assets.records.size === 1 ? JSON.parse(storedSecret(assets)) : {};
  check('旧恢复迟到的 false 不清除刚登录的新凭据',
    rt.app.loggedIn === true && rt.app.identity === 'bob' &&
    assets.records.size === 1 && payload.cookie === rt.app.api.sessionCookie(),
    rt.app.identity + '/records=' + assets.records.size);
  check('旧恢复迟到的 false 不改写新会话状态', rt.app.restoreState !== 'expired', rt.app.restoreState);
}

// ---------- 10e. 退出期间建立新登录：旧退出不得撤销/清除新账号 ----------
{
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  const s = await seedLoggedIn(assets, prefs, be);
  const aliceSid = s.app.api.sessionCookie().replace('nengkao_sid=', '');
  resetCounters(be);
  const logoutPromise = s.app.logout();
  await sleep(1);
  const c = await s.app.connect(s.ctx, SERVER_A);
  const bobApi = s.app.ensureApi();
  const a = await bobApi.login('bob', 'pw-bob');
  await s.app.markLoggedIn(a.username);
  await logoutPromise;
  await s.app.secure.whenIdle();
  await sleep(5);
  const payload = assets.records.size === 1 ? JSON.parse(storedSecret(assets)) : {};
  check('退出期间的新登录不被旧退出的网络结果改回访客',
    s.app.loggedIn === true && s.app.identity === 'bob' && c.mode === 'guest',
    s.app.identity + '/' + c.mode);
  check('旧退出只撤销旧账号会话且保留新账号安全凭据',
    !be.sessions.has(aliceSid) && assets.records.size === 1 && payload.cookie === s.app.api.sessionCookie(),
    'records=' + assets.records.size);
}

// ---------- 10f. sessionStill：页面请求返回守卫 ----------
{
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  const s = await seedLoggedIn(assets, prefs, be);
  const oldApi = s.app.api;
  const oldEpoch = s.app.sessionEpoch;
  check('sessionStill：当前会话仍匹配', s.app.sessionStill(oldApi, oldEpoch) === true, 'current');
  await s.app.connect(s.ctx, SERVER_B);
  check('sessionStill：换服后旧请求不再匹配', s.app.sessionStill(oldApi, oldEpoch) === false, 'stale');
}

// ---------- 11. 安全存储不可用：仅本次会话，不降级明文 ----------
{
  const assets = makeAssetService();
  assets.failAdd = true;
  const prefs = makePrefsData();
  const be = makeBackend();
  const rt = makeRuntime(be, assets, prefs);
  const ctx = {};
  await rt.app.loadServer(ctx);
  await rt.app.connect(ctx, SERVER_A);
  const api = rt.app.ensureApi();
  const a = await api.login('alice', 'pw-alice');
  await rt.app.markLoggedIn(a.username);
  check('安全存储不可用时登录仅本次会话有效并明确提示',
    rt.app.loggedIn === true && rt.app.restoreState === 'unavailable' &&
    rt.app.restoreMessage.indexOf('仅本次会话有效') >= 0,
    rt.app.restoreState);
  check('安全存储不可用时不写 Preferences 明文',
    assets.records.size === 0 && JSON.stringify([...prefsOf(prefs).entries()]).indexOf('nengkao_sid') < 0,
    'records=' + assets.records.size);
  assets.failAdd = false;
  const rt2 = await restart(assets, prefs, be);
  resetCounters(be);
  await rt2.app.restoreSession(rt2.ctx);
  check('安全存储不可用时的登录在重启后不再出现', rt2.app.loggedIn === false && be.authStatusCalls === 0,
    'authStatusCalls=' + be.authStatusCalls);
}

// ---------- 12. 启动恢复去重 ----------
{
  const assets = makeAssetService();
  const prefs = makePrefsData();
  const be = makeBackend();
  await seedLoggedIn(assets, prefs, be);
  const rt = await restart(assets, prefs, be);
  resetCounters(be);
  be.delays.set('/api/auth/status', 30);
  const p1 = rt.app.restoreSession(rt.ctx);
  const p2 = rt.app.restoreSession(rt.ctx);
  check('并行恢复复用同一任务', p1 === p2, 'same promise=' + (p1 === p2));
  await Promise.all([p1, p2]);
  check('并行恢复只向服务端核验一次', be.authStatusCalls === 1, 'authStatusCalls=' + be.authStatusCalls);
}

// ---------- 13. 源码接线与安全属性静态断言 ----------
const src = (rel) => fs.readFileSync(path.join(ETS, rel), 'utf8');
const appSrc = src('common/AppStore.ets');
const apiSrc = src('common/StudyApi.ets');
const secureSrc = src('common/SecureSessionStore.ets');
const entrySrc = src('entryability/EntryAbility.ets');
const accountSrc = src('view/AccountPage.ets');
const moduleJson = fs.readFileSync(path.join(ROOT, 'harmony', 'entry', 'src', 'main', 'module.json5'), 'utf8');

check('EntryAbility 启动加载地址后尝试恢复', entrySrc.indexOf('loadServer') >= 0 && entrySrc.indexOf('restoreSession') >= 0, 'entry wiring');
check('AccountPage 使用 AppStore.connect 与恢复重试入口',
  accountSrc.indexOf('AppStore.connect(') >= 0 && accountSrc.indexOf('retryRestore') >= 0 &&
  accountSrc.indexOf("@StorageLink('sessionRestore')") >= 0,
  'account wiring');
check('AccountPage 登录后等待安全保存完成', accountSrc.indexOf('await AppStore.markLoggedIn(') >= 0, 'await markLoggedIn');
check('AccountPage.doAuth 有 api/epoch 返回守卫与 authenticated 校验',
  accountSrc.indexOf('const epoch = AppStore.sessionEpoch;') >= 0 &&
  accountSrc.indexOf('AppStore.sessionStill(api, epoch)') >= 0 &&
  accountSrc.indexOf('!a.authenticated') >= 0,
  'doAuth guard');
check('logout 进入时同步捕获旧 API/代次并立即摘除旧会话',
  /const oldApi = this\.api;\s*const epoch = this\.sessionEpoch \+ 1;\s*this\.sessionEpoch = epoch;\s*this\.logoutMark = true;\s*this\.api = undefined;/.test(appSrc),
  'logout capture');
check('markLoggedIn 持久化返回后核对捕获代次',
  /await this\.persistSession\(epoch, origin, api\.sessionCookie\(\)\);\s*if \(epoch !== this\.sessionEpoch\) \{ return; \}/.test(appSrc),
  'markLoggedIn guard');
{
  const mrcStart = appSrc.indexOf('private async markRevokedAndClear');
  const mrcEnd = appSrc.indexOf('private forgetStoredSession', mrcStart);
  const mrc = appSrc.slice(mrcStart, mrcEnd);
  check('切服/过期清理在 clear 前后都校验代次',
    mrc.indexOf('secure.clear') > mrc.indexOf('expectedEpoch !== this.sessionEpoch') &&
    (mrc.match(/expectedEpoch !== this\.sessionEpoch/g) || []).length >= 3,
    'markRevokedAndClear');

  const drStart = appSrc.indexOf('private async doRestore');
  const drEnd = appSrc.indexOf('// 连接/切换服务地址', drStart);
  const dr = appSrc.slice(drStart, drEnd);
  check('恢复遇到 false/401 时 clear 前后都校验代次',
    /if \(!a\.authenticated\) \{\s*await this\.secure\.clear\(\);\s*if \(epoch !== this\.sessionEpoch\)/.test(dr) &&
    /isAuthFailure[\s\S]{0,120}await this\.secure\.clear\(\);\s*if \(epoch !== this\.sessionEpoch\)/.test(dr),
    'doRestore guards');

  const cnStart = appSrc.indexOf('async connect(');
  const cnEnd = appSrc.indexOf('// 切换/新建服务地址', cnStart);
  const cn = appSrc.slice(cnStart, cnEnd);
  check('连接候选会话 false/401 时 clear 前后都校验代次',
    /if \(!a\.authenticated\) \{\s*await this\.secure\.clear\(\);\s*if \(epoch !== this\.sessionEpoch\)/.test(cn) &&
    /isAuthFailure[\s\S]{0,160}await this\.secure\.clear\(\);\s*if \(epoch !== this\.sessionEpoch\)/.test(cn),
    'connect guards');
}
check('StudyApi 区分 auth/network 错误并暴露 Cookie 观察者',
  apiSrc.indexOf('export class ApiError') >= 0 && apiSrc.indexOf("'auth', 401") >= 0 &&
  apiSrc.indexOf("'network', 0") >= 0 && apiSrc.indexOf('setCookieObserver') >= 0 &&
  apiSrc.indexOf('restoreSessionCookie') >= 0,
  'api wiring');
check('AppStore 使用安全存储与 origin 绑定',
  appSrc.indexOf('SecureSessionStore') >= 0 && appSrc.indexOf('normalizeHttpOrigin') >= 0 &&
  appSrc.indexOf('sessionEpoch') >= 0 && appSrc.indexOf('persistSession') >= 0 &&
  appSrc.indexOf('logoutMark') >= 0,
  'app wiring');
check('AppStore 不使用 PersistentStorage 保存登录态', appSrc.indexOf('PersistentStorage') < 0, 'no PersistentStorage');
const prefWrites = appSrc.match(/putSync\([^)]*\)/g) || [];
check('Preferences 只写服务地址与退出标记',
  prefWrites.every((s) => s.indexOf("'server'") >= 0 || s.indexOf("'sessionRevoked'") >= 0),
  prefWrites.join(' '));
check('安全模块使用系统关键资产属性且不启用卸载保留',
  secureSrc.indexOf('asset.Accessibility.DEVICE_UNLOCKED') >= 0 &&
  secureSrc.indexOf('asset.AuthType.NONE') >= 0 &&
  secureSrc.indexOf('asset.SyncType.NEVER') >= 0 &&
  secureSrc.indexOf('asset.ConflictResolution.OVERWRITE') >= 0 &&
  secureSrc.indexOf('Tag.IS_PERSISTENT') < 0,
  'asset attributes');
check('安全模块不依赖 Preferences/明文存储',
  secureSrc.indexOf("from '@kit.ArkData'") < 0 &&
  secureSrc.indexOf('getPreferences') < 0 &&
  secureSrc.indexOf('PersistentStorage.') < 0,
  'no plaintext store');
check('修改文件无敏感日志输出',
  [appSrc, apiSrc, secureSrc, accountSrc, entrySrc].every((t) => t.indexOf('console.') < 0),
  'no console');
check('模块权限未新增生物识别/持久化权限',
  moduleJson.indexOf('USER_AUTH') < 0 && moduleJson.indexOf('STORE_PERSISTENT_DATA') < 0 &&
  (moduleJson.match(/"name":\s*"ohos\.permission\./g) || []).length === 1,
  'permissions');

const protectedFiles = {
  'harmony/entry/src/main/ets/view/HomeTabs.ets': 'e98c0fbc1355cb880f1a4659099dd97b6564fdae92eb801309aafea012094eea',
  'src/components/OceanCompanion.vue': 'ba5cd1bbede93483ad08ec2db06b633586558661f12d3c1cdbe7b84920766484',
  'src/components/StudyCompanion.vue': '6366163b446a51cd7725ddbaa2384294ccf42ebadeab904659683c5436596319',
  'src/App.vue': 'c480af2adb6ac8e2c12a3a8dd9645cef69b80340ffb02ac03af64d08a6b76909',
  'Dockerfile': '46ba87133a168d58a32ab0440a4aa8e7dc4e4c55bc032297e6a863e13937a1e6'
};
for (const [rel, expected] of Object.entries(protectedFiles)) {
  const actual = sha(path.join(ROOT, rel));
  check('未改动其他执行方文件：' + rel, actual === expected, actual === expected ? 'unchanged' : actual);
}
// Root integration adds foreground cleanup; this file is no longer immutable agent scope.
const oceanSrc = fs.readFileSync(path.join(ROOT, 'harmony/entry/src/main/ets/view/OceanCompanion.ets'), 'utf8');
check('协调者整合：海洋伙伴随应用前后台清理交互', oceanSrc.includes("@StorageLink('appForeground') @Watch('onActive')") && oceanSrc.includes('this.active && this.appForeground'), 'foreground wiring; device regression separately recorded');
// 下列文件由其它执行方本轮修改（主协调者模拟卷幂等/文档索引、协调者 MockPage），只记录当前哈希，不作为本任务断言。
const externalState = {};
for (const rel of [
  'harmony/entry/src/main/ets/view/MockPage.ets',
  'harmony/entry/src/main/ets/view/OceanCompanion.ets',
  'backend/app/main.py',
  'docs/当前交付索引.md'
]) {
  externalState[rel] = sha(path.join(ROOT, rel));
}

// ---------- 汇总 ----------
const pass = results.filter((r) => r.result === 'PASS').length;
const fail = results.filter((r) => r.result === 'FAIL').length;
const summary = {
  time: new Date().toISOString(),
  scope: '安全登录恢复：真实转译执行 AppStore/StudyApi/SecureSessionStore，注入受控 Asset Store Kit、NetworkKit 与 Preferences。非真机、非 ArkUI 编译、非真实后端、非真实 Asset 服务。',
  pass,
  fail,
  result: fail === 0 ? 'PASS' : 'FAIL',
  syntaxErrors,
  changedFiles: {
    'harmony/entry/src/main/ets/common/AppStore.ets': sha(SOURCE.AppStore),
    'harmony/entry/src/main/ets/common/StudyApi.ets': sha(SOURCE.StudyApi),
    'harmony/entry/src/main/ets/common/SecureSessionStore.ets': sha(SOURCE.SecureSessionStore),
    'harmony/entry/src/main/ets/entryability/EntryAbility.ets': sha(path.join(ETS, 'entryability', 'EntryAbility.ets')),
    'harmony/entry/src/main/ets/view/AccountPage.ets': sha(path.join(ETS, 'view', 'AccountPage.ets'))
  },
  results
};
summary.externallyChangedByOthers = externalState;
fs.mkdirSync(path.dirname(OUT_JSON), { recursive: true });
fs.writeFileSync(OUT_JSON, JSON.stringify(summary, null, 2) + '\n', 'utf8');
console.log(`\n=== ${pass} PASS / ${fail} FAIL ===`);
console.log('结果文件：' + OUT_JSON);
process.exit(fail === 0 ? 0 : 1);
