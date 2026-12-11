import { http } from '@kit.NetworkKit';

// ============ 数据模型（与后端 FastAPI 响应字段保持一致） ============

export interface Material { id: string; filename: string; page_count: number; extraction_method?: string; is_real_ai?: boolean; node_count: number; is_current?: boolean; }
export interface MaterialsResponse { materials: Material[]; }

export interface Course { id: string; name: string; description?: string; confirmed_material_count?: number; node_count?: number; }
export interface CoursesResponse { courses: Course[]; }

export interface Exam { id: string; name: string; }
export interface ExamDetail { id: string; name: string; description?: string; exam_date?: string | null; daily_minutes?: number | null; course_ids: string[]; scope_titles: string[]; is_public?: boolean; editable?: boolean; }
export interface ExamsResponse { exams: Exam[]; current_exam_id: string | null; }

export interface Task { review?: boolean; key: string; title: string; pointName: string; minutes: number; nodeId: string; materialId: string; available: boolean; reason?: string; }
export interface Plan { fitted: Task[]; total: number; budget: number; note?: string; }
export interface PlanResponse { plan: Plan; exam?: Exam; }

export interface Node { id: string; title: string; material_id?: string; material_filename?: string; ability_goal?: string; page_no: number; evidence_quote: string; status: string; evidence?: string; legacy_point_id?: string; last_practiced_at?: string; independent_correct?: number; questions_count?: number; }
export interface Edge { id: string; from_node_id: string; to_node_id: string; fromTitle?: string; toTitle?: string; suggested?: boolean; confirmed?: boolean; }

export interface MaterialState { nodes: Node[]; edges: Edge[]; }

// 课程详情（/api/courses/{cid}）
export interface CourseMaterial { id: string; filename: string; page_count: number; submitter_label?: string; share_status?: string; is_owner?: boolean; }
export interface CourseDetail { course: Course; materials: CourseMaterial[]; nodes: Node[]; edges: Edge[]; plan?: Plan; plan_note?: string; budget?: number; days?: number; exam?: Exam; }
export interface CourseDetailResponse extends CourseDetail {}

// 考试地图（/api/exams/{eid}/map）真实节点与边
export interface MapMaterial { id: string; filename: string; page_count: number; course_id?: string | null; is_personal?: boolean; }
export interface MapNode { id: string; title: string; status: string; page_no: number; evidence_quote: string; ability_goal?: string; material_id: string; material_filename?: string; course_id?: string | null; course_name?: string | null; legacy_point_id?: string; in_scope?: boolean; evidence?: string; }
export interface ExamMap { exam: Exam; courses: Course[]; materials: MapMaterial[]; nodes: MapNode[]; edges: Edge[]; }
export interface ExamMapResponse extends ExamMap {}

export interface Question { answered?: boolean; selected_index?: number; correct?: boolean; correct_index?: number; explanation?: string; id: string; stem: string; options: string[]; page_no: number; evidence_quote: string; page_text?: string; quality_status?: string; quality_note?: string; source?: string; model?: string | null; node_id?: string; material_id?: string; created_at?: string; }
export interface QuestionResponse { question: Question; saved?: boolean; state?: MaterialState; }
export interface QuestionsResponse { node_id: string; node_title?: string; page_no?: number; questions: Question[]; }

export interface Answer { saved?: boolean; duplicate?: boolean; correct: boolean; correct_index: number; explanation: string; page_no: number; evidence_quote: string; page_text?: string; node_id?: string; material_id?: string; state?: MaterialState; }
export interface Auth { authenticated: boolean; username: string | null; data_counts?: Object; can_migrate?: boolean; migrated?: boolean; message?: string; }
export interface Hint { hint?: string; answer?: string; }
export interface Citation { page_no: number; quote: string; }
export interface AssistantFeedback { answer?: string; hint?: string; summary?: string; correct_points?: string[]; missing_points?: string[]; correction_points?: string[]; supported?: boolean; citations?: Citation[]; }
export interface AssistantResponse { answer: AssistantFeedback; }
export interface AssistantHistoryMessage { id: string; role: string; mode: string; content: string; citations: Citation[]; supported?: boolean | null; model?: string | null; created_at?: string | null; }
export interface AssistantHistoryResponse { node_id: string; node_title?: string; messages: AssistantHistoryMessage[]; }

export interface SimItem { id: string; position: number; stem: string; options: string[]; node_title: string; page_no: number; evidence_quote: string; selected_index: number | null; answered: boolean; correct?: boolean; correct_index?: number; explanation?: string; }
export interface Paper { id: string; title: string; status: string; target_count: number; question_count: number; missing_count: number; duration_minutes: number; remaining_seconds: number; score?: number; items: SimItem[]; }
export interface PapersResponse { simulations: Paper[]; }
export interface PaperResponse { paper: Paper; }

export interface Mistake { id: string; question_id: string; material_id: string; node_id: string; stem: string; node_title: string; page_no: number; evidence_quote: string; }
export interface MistakesResponse { mistakes: Mistake[]; resolved: Mistake[]; }

// ---- Prompt B：学习记录 / 笔记 / 伙伴 ----
export interface LearningNode { node_id: string; node_title: string; material_id: string; material_filename: string; page_no: number; }
export interface LearningStats { attempts: number; questions: number; independent_attempts: number; independent_questions: number; independent_correct: number; hint_attempts: number; hint_correct: number; redo_attempts: number; redo_correct: number; legacy_attempts: number; legacy_correct: number; wrong: number; resolved: number; nodes?: LearningNode[]; }
export interface LearningDay { date: string; attempts: number; questions: number; independent_attempts?: number; independent_questions: number; independent_correct: number; hint_attempts: number; hint_correct: number; redo_attempts: number; redo_correct: number; legacy_attempts: number; legacy_correct: number; wrong: number; resolved: number; nodes?: LearningNode[]; }
export interface LearningRecords { timezone: string; today: LearningStats; days: LearningDay[]; note: string; today_date?: string; range_start?: string; range_end?: string; as_of?: string; period?: LearningStats; summary_state?: string; latest_summary?: EndSummary | null; }
export interface EndSummary { window_id?: string | null; started_at?: string | null; ended_at?: string | null; period?: LearningStats; today?: LearningStats; planned_minutes?: number; next_tasks?: NextTask[]; note?: string; already_ended?: boolean; summary_state?: string; snapshot_available?: boolean; }
export interface NextTask { pointName?: string; minutes?: number; reason?: string; nodeId?: string; materialId?: string; }

export interface NoteVM { id: string; material_id: string; node_id: string; material_filename?: string; node_title?: string; page_no: number; quote: string; body: string; kind: string; ref_type?: string; created_at?: string; updated_at?: string; source_available?: boolean; source_warning?: string; }
export interface NotesResponse { notes: NoteVM[]; count?: number; }

export interface CompanionMilestone { type: string; dedupe_key: string; meta?: Object; created_at?: string; }
export interface CompanionFeed { node_id?: string; material_id?: string; title?: string; page_no?: number; evidence_quote?: string; material_filename?: string; fed_at?: string; }
export interface CompanionKnowledgeItem { node_id: string; material_id: string; title: string; page_no: number; evidence_quote: string; material_filename: string; evidence_verified: boolean; fed_today: boolean; }
export interface CompanionKnowledgeResponse { exam_id: string; items: CompanionKnowledgeItem[]; fed_today_count: number; note: string; }
export interface CompanionFeedResponse { created: boolean; item: CompanionKnowledgeItem; fed_today_count: number; note: string; }
export interface CompanionAppearance { theme?: string; tone?: string; }
export interface CompanionPrefs { motion?: string; placement?: string; }
export interface CompanionVM { nickname: string; appearance?: CompanionAppearance; prefs?: CompanionPrefs; quiet: boolean; hidden: boolean; milestones?: CompanionMilestone[]; feeds?: CompanionFeed[]; fed_today_count?: number; note?: string; }
export interface CompanionUpdate { nickname: string; appearance: CompanionAppearance; prefs: CompanionPrefs; quiet: boolean; hidden: boolean; }

// ---- D：专注任务 / 服务端计时 / 统计 / 考试倒计时 ----
export interface FocusCategory { id: string; name: string; color: string; sort: number; archived: boolean; task_count: number; }
export interface FocusCategoriesResponse { categories: FocusCategory[]; }
export interface FocusTask { id: string; title: string; category_id: string | null; category_name: string; category_color: string; target_minutes: number; exam_id: string | null; material_id: string | null; node_id: string | null; status: string; today_seconds: number; total_seconds: number; }
export interface FocusTasksResponse { tasks: FocusTask[]; }
export interface FocusSession { id: string; task_id: string | null; task_title: string; category_id: string | null; category_name: string; category_color: string; mode: string; target_seconds: number; started_at: string; finished_at: string | null; status: string; actual_seconds: number; remaining_seconds: number; paused: boolean; server_now: string; period_seconds?: number; }
export interface FocusCurrent { active: FocusSession | null; last_finished: FocusSession | null; server_now: string; }
export interface FocusStartResponse { created: boolean; session: FocusSession; }
export interface FocusFinishResponse { already_finished: boolean; session: FocusSession; }
export interface FocusCategoryStat { name: string; color: string; seconds: number; sessions: number; }
export interface FocusDayStat { date: string; seconds: number; sessions: number; }
export interface FocusTaskCounts { active: number; completed: number; archived: number; }
export interface FocusStats { timezone: string; week_start: string; today_seconds: number; week_seconds: number; today_sessions: number; week_sessions: number; planned_minutes: number; categories: FocusCategoryStat[]; days: FocusDayStat[]; sessions: FocusSession[]; tasks: FocusTaskCounts; note: string; today_date?: string; week_end?: string; as_of?: string; }
export interface CountdownExam { id: string; name: string; exam_date: string | null; days: number | null; status: string; current: boolean; }
export interface CountdownResponse { today: string; timezone: string; exams: CountdownExam[]; }

interface ApiErrorBody { detail?: string; }
interface NativeNetworkError { code?: number | string; }

// 带类型的请求错误：kind=network 表示连接未恢复（不能据此清除登录凭据）；
// kind=auth 表示服务端明确 401（会话过期或被撤销）；kind=http 为其它服务端错误。
export class ApiError extends Error {
  kind: string = 'http';
  status: number = 0;

  constructor(message: string, kind: string, status: number) {
    super(message);
    this.kind = kind;
    this.status = status;
  }
}

export class StudyApi {
  base: string = '';
  private cookie: string = '';
  private cookieObserver: ((cookie: string) => void) | undefined = undefined;
  constructor(base: string) { this.base = base.trim().replace(/\/$/, ''); }

  // 登录恢复/续期用：禁止把任意字符串塞进 Cookie 头。
  sessionCookie(): string { return this.cookie; }

  restoreSessionCookie(cookie: string): boolean {
    if (!/^nengkao_sid=[A-Za-z0-9._~%-]{1,512}$/.test(cookie)) { return false; }
    this.cookie = cookie;
    return true;
  }

  // 服务端换发 Cookie 时通知持有者（AppStore 仅在自己仍是当前登录会话时安全保存）。
  setCookieObserver(observer: ((cookie: string) => void) | undefined): void {
    this.cookieObserver = observer;
  }

  private applyCookie(raw: string | string[] | undefined): void {
    if (!raw) { return; }
    let text: string = '';
    if (typeof raw === 'string') {
      text = raw;
    } else {
      text = raw.join(String.fromCharCode(10));
    }
    const eq = text.match(/nengkao_sid=([^;,\s]+)/i);
    const tab = text.match(/nengkao_sid\s+([^;,\s]+)/i);
    const value: string | undefined = eq ? eq[1] : (tab ? tab[1] : undefined);
    if (value) {
      const next = 'nengkao_sid=' + value;
      const changed = next !== this.cookie;
      this.cookie = next;
      if (changed && this.cookieObserver !== undefined) {
        try {
          this.cookieObserver(next);
        } catch (e) {
          // 观察者异常不能影响正常请求
        }
      }
    }
  }

  // 仅解析明确的大小写不敏感 Set-Cookie 头（兼容 string/数组），再兼容原 cookies 返回；
  // 不把其他 headers 当 Cookie，不打印 Cookie 或原始 headers。
  private applyResponseCookie(response: http.HttpResponse): void {
    this.applyCookie(response.cookies as string | string[] | undefined);
    const headers = response.header as Record<string, string | string[] | undefined>;
    const keys = Object.keys(headers);
    for (let i = 0; i < keys.length; i++) {
      if (keys[i].toLowerCase() === 'set-cookie') {
        this.applyCookie(headers[keys[i]]);
      }
    }
  }

  private networkError(stage: string, err: Error): ApiError {
    let codeText: string = '';
    try {
      const be = err as NativeNetworkError;
      if (be.code !== undefined) { codeText = String(be.code); }
    } catch (e) { codeText = ''; }
    const codePart = codeText ? ('，错误码：' + codeText) : '';
    if (codeText === '401') {
      // 这是 NetworkKit 参数错误码 401，不是服务端 HTTP 401 登录失效；两者必须分开提示。
      return new ApiError('原生请求参数错误（阶段：' + stage + '，NetworkKit 错误码 401，不是登录失效）。请检查请求参数后重试。', 'network', 0);
    }
    return new ApiError('网络不可用（阶段：' + stage + codePart + '）。请检查 USB 转发/服务地址与网络后重试。', 'network', 0);
  }

  private async request<T>(path: string, method: http.RequestMethod = http.RequestMethod.GET, body: string = ''): Promise<T> {
    const client = http.createHttp();
    let response: http.HttpResponse;
    try {
      const options: http.HttpRequestOptions = {
        method: method,
        header: { 'Content-Type': 'application/json', 'Cookie': this.cookie },
        connectTimeout: 15000,
        readTimeout: 360000
      };
      // 官方约定：无额外数据时不要传 extraData；空字符串也会触发 NetworkKit 参数错误 401。
      if (body !== '') {
        options.extraData = body;
      }
      response = await client.request(this.base + path, options);
    } catch (e) {
      const stage = (method === http.RequestMethod.POST ? 'POST ' : 'GET ') + path.split('?')[0];
      client.destroy();
      throw this.networkError(stage, e as Error);
    }
    try {
      this.applyResponseCookie(response);
      const code = response.responseCode;
      if (code < 200 || code >= 300) {
        let detail = '';
        try { detail = (JSON.parse(response.result.toString()) as ApiErrorBody).detail || ''; } catch (e) { detail = ''; }
        if (code === 401) { throw new ApiError('登录已过期或尚未连接，请回到“我的”重新连接/登录后重试。', 'auth', 401); }
        throw new ApiError(detail ? detail : ('请求失败（' + code + '）'), 'http', code);
      }
      return JSON.parse(response.result.toString()) as T;
    } finally {
      client.destroy();
    }
  }

  // ---- 会话 / 鉴权 ----
  async guest(): Promise<Auth> { return this.request<Auth>('/api/session', http.RequestMethod.POST); }
  async authStatus(): Promise<Auth> { return this.request<Auth>('/api/auth/status'); }
  async login(username: string, password: string, migrate: boolean = false): Promise<Auth> { return this.request<Auth>('/api/auth/login', http.RequestMethod.POST, JSON.stringify({ username: username, password: password, migrate_guest: migrate })); }
  async register(username: string, password: string, migrate: boolean = false): Promise<Auth> { return this.request<Auth>('/api/auth/register', http.RequestMethod.POST, JSON.stringify({ username: username, password: password, migrate_guest: migrate })); }
  // 退出：成功时服务端已换发新访客 Cookie（request 已应用）；失败时清除本机凭据，
  // 使当前实例不能继续携带旧账号 Cookie 发起请求（独立逻辑测试会校验 lastCookieSent）。
  async logout(): Promise<void> {
    try {
      await this.request<Auth>('/api/auth/logout', http.RequestMethod.POST);
    } catch (e) {
      this.cookie = '';
      throw e as Error;
    }
  }

  // ---- A：目录 / 课程 / 考试地图 ----
  async materials(): Promise<MaterialsResponse> { return this.request<MaterialsResponse>('/api/materials'); }
  async materialState(mid: string): Promise<MaterialState> { return this.request<MaterialState>('/api/materials/' + mid + '/state'); }
  async courses(): Promise<CoursesResponse> { return this.request<CoursesResponse>('/api/courses'); }
  async course(cid: string): Promise<CourseDetailResponse> { return this.request<CourseDetailResponse>('/api/courses/' + cid); }
  async exams(): Promise<ExamsResponse> { return this.request<ExamsResponse>('/api/exams'); }
  async selectExam(eid: string): Promise<ExamsResponse> { return this.request<ExamsResponse>('/api/exams/' + eid + '/select', http.RequestMethod.POST, '{}'); }
  async examMap(eid: string): Promise<ExamMapResponse> { return this.request<ExamMapResponse>('/api/exams/' + eid + '/map'); }
  async plan(eid: string): Promise<PlanResponse> { return this.request<PlanResponse>('/api/exams/' + eid + '/plan'); }
  async enroll(mid: string, eid: string): Promise<MaterialState> { return this.request<MaterialState>('/api/materials/' + mid + '/exam', http.RequestMethod.POST, JSON.stringify({ exam_id: eid })); }
  async unenroll(mid: string, eid: string): Promise<MaterialState> { return this.request<MaterialState>('/api/materials/' + mid + '/exam/' + eid, http.RequestMethod.DELETE); }
  async createExam(name: string, date: string, minutes: number, courseId: string): Promise<ExamsResponse> { return this.createExamMulti(name, date, minutes, [courseId], []); }
  async createExamMulti(name: string, date: string, minutes: number, courseIds: string[], scopeTitles: string[]): Promise<ExamsResponse> { return this.request<ExamsResponse>('/api/exams', http.RequestMethod.POST, JSON.stringify({ name: name, exam_date: date ? date : null, daily_minutes: minutes, course_ids: courseIds, scope_titles: scopeTitles })); }
  async examDetail(eid: string): Promise<ExamDetail> { return this.request<ExamDetail>('/api/exams/' + eid + '/detail'); }
  async updateExam(eid: string, name: string, date: string, minutes: number, courseIds: string[], scopeTitles: string[]): Promise<ExamsResponse> { return this.request<ExamsResponse>('/api/exams/' + eid, http.RequestMethod.PUT, JSON.stringify({ name: name, exam_date: date ? date : null, daily_minutes: minutes, course_ids: courseIds, scope_titles: scopeTitles })); }

  // ---- 练习：先列已有题（不生成），点“生成一题”才 POST ----
  async listQuestions(mid: string, nid: string): Promise<QuestionsResponse> { return this.request<QuestionsResponse>('/api/materials/' + mid + '/nodes/' + nid + '/questions'); }
  async generateQuestion(mid: string, nid: string): Promise<QuestionResponse> { return this.request<QuestionResponse>('/api/materials/' + mid + '/nodes/' + nid + '/questions', http.RequestMethod.POST, ''); }
  async answer(qid: string, index: number, hintUsed: boolean = false): Promise<Answer> { return this.request<Answer>('/api/questions/' + qid + '/answer', http.RequestMethod.POST, JSON.stringify({ selectedIndex: index, submissionId: 'harmony-' + Date.now().toString() + '-' + Math.floor(Math.random() * 100000).toString(), hint_used: hintUsed })); }
  async hint(mid: string, nid: string, qid: string, level: number = 1): Promise<AssistantResponse> { return this.request<AssistantResponse>('/api/materials/' + mid + '/nodes/' + nid + '/assistant', http.RequestMethod.POST, JSON.stringify({ question: '', mode: 'hint', hint_level: level, question_id: qid })); }
  async askAssistant(mid: string, nid: string, question: string, mode: string): Promise<AssistantResponse> { return this.request<AssistantResponse>('/api/materials/' + mid + '/nodes/' + nid + '/assistant', http.RequestMethod.POST, JSON.stringify({ question: question, mode: mode })); }
  async assistantHistory(mid: string, nid: string): Promise<AssistantHistoryResponse> { return this.request<AssistantHistoryResponse>('/api/materials/' + mid + '/nodes/' + nid + '/assistant'); }

  // ---- 原文预览（共享页范围由后端校验） ----
  async preview(mid: string, page: number): Promise<ArrayBuffer> {
    const client = http.createHttp();
    try {
      const r = await client.request(this.base + '/api/materials/' + mid + '/pages/' + page + '/preview.png', { header: { 'Cookie': this.cookie }, expectDataType: http.HttpDataType.ARRAY_BUFFER, connectTimeout: 15000, readTimeout: 60000 });
      this.applyResponseCookie(r);
      if (r.responseCode !== 200) { throw new Error('原页不可用或不在共享范围（' + r.responseCode + '）'); }
      return r.result as ArrayBuffer;
    } catch (e) {
      if (e instanceof Error && e.message.indexOf('原页不可用') >= 0) { throw e; }
      throw this.networkError('GET /api/materials/{id}/pages/{n}/preview.png', e as Error);
    } finally {
      client.destroy();
    }
  }

  // ---- 上传 PDF（真实 AI 单次最多 20 页；mode=maas，不自带 MaaS Key） ----
  async upload(data: ArrayBuffer, name: string, start: string, end: string): Promise<MaterialState> {
    const client = http.createHttp();
    const form: http.MultiFormData[] = [
      { name: 'file', contentType: 'application/pdf', remoteFileName: name, data: data },
      { name: 'mode', contentType: 'text/plain', data: 'maas' }
    ];
    if (start) { form.push({ name: 'start_page', contentType: 'text/plain', data: start }); }
    if (end) { form.push({ name: 'end_page', contentType: 'text/plain', data: end }); }
    try {
      const r = await client.request(this.base + '/api/materials/upload', { method: http.RequestMethod.POST, header: { 'Content-Type': 'multipart/form-data', 'Cookie': this.cookie }, multiFormDataList: form, readTimeout: 360000 });
      this.applyResponseCookie(r);
      if (r.responseCode !== 200) {
        let detail = '';
        try { detail = (JSON.parse(r.result.toString()) as ApiErrorBody).detail || ''; } catch (e) { detail = ''; }
        throw new Error(detail ? detail : ('导入失败（' + r.responseCode + '）'));
      }
      return JSON.parse(r.result.toString()) as MaterialState;
    } catch (e) {
      if (e instanceof Error && e.message.indexOf('导入失败') >= 0) { throw e; }
      throw this.networkError('POST /api/materials/upload', e as Error);
    } finally {
      client.destroy();
    }
  }

  // ---- 模拟卷 ----
  async papers(): Promise<PapersResponse> { return this.request<PapersResponse>('/api/simulations'); }
  async paper(id: string): Promise<Paper> { return this.request<Paper>('/api/simulations/' + id); }
  async createPaper(eid: string, count: number, duration: number = 10, requestId?: string): Promise<Paper> { return this.request<Paper>('/api/simulations', http.RequestMethod.POST, JSON.stringify({ exam_id: eid, question_count: count, duration_minutes: duration, title: '鸿蒙端模拟考试', request_id: requestId })); }
  async fillPaper(id: string): Promise<PaperResponse> { return this.request<PaperResponse>('/api/simulations/' + id + '/fill', http.RequestMethod.POST, JSON.stringify({ max_new: 1 })); }
  async startPaper(id: string): Promise<Paper> { return this.request<Paper>('/api/simulations/' + id + '/start', http.RequestMethod.POST); }
  async savePaperAnswer(id: string, item: string, index: number): Promise<PaperResponse> { return this.request<PaperResponse>('/api/simulations/' + id + '/answers', http.RequestMethod.POST, JSON.stringify({ item_id: item, selected_index: index })); }
  async submitPaper(id: string): Promise<Paper> { return this.request<Paper>('/api/simulations/' + id + '/submit', http.RequestMethod.POST); }
  async mistakes(): Promise<MistakesResponse> { return this.request<MistakesResponse>('/api/mistakes'); }

  // ---- B：学习记录 / 小结 ----
  async records(days: number = 7): Promise<LearningRecords> { return this.request<LearningRecords>('/api/learning/records?days=' + days.toString()); }
  async startSession(): Promise<Object> { return this.request<Object>('/api/learning/session/start', http.RequestMethod.POST); }
  async endSession(): Promise<EndSummary> { return this.request<EndSummary>('/api/learning/session/end', http.RequestMethod.POST); }
  async endSummary(): Promise<EndSummary> { return this.request<EndSummary>('/api/learning/end-summary'); }

  // ---- B：笔记与收藏 ----
  async listNotes(q: string = '', kind: string = ''): Promise<NotesResponse> { let p = '/api/notes'; const parts: string[] = []; if (q) { parts.push('q=' + encodeURIComponent(q)); } if (kind) { parts.push('kind=' + kind); } if (parts.length) { p += '?' + parts.join('&'); } return this.request<NotesResponse>(p); }
  async notesContext(mid: string, nid: string): Promise<NotesResponse> { return this.request<NotesResponse>('/api/notes/context?materialId=' + encodeURIComponent(mid) + '&nodeId=' + encodeURIComponent(nid)); }
  async createNote(mid: string, nid: string, pageNo: number, quote: string, body: string, kind: string, refType: string): Promise<Object> { return this.request<Object>('/api/notes', http.RequestMethod.POST, JSON.stringify({ material_id: mid, node_id: nid, page_no: pageNo, quote: quote, body: body, kind: kind, ref_type: refType })); }

  // 原位更新同一笔记 id（保留创建时间/来源）。使用 PUT 兼容别名，避免 API17 下使用 since26 的 PATCH 枚举。
  async updateNote(id: string, body: string, quote: string, pageNo: number): Promise<Object> { return this.request<Object>('/api/notes/' + id, http.RequestMethod.PUT, JSON.stringify({ body: body, quote: quote, page_no: pageNo })); }

  async deleteNote(id: string): Promise<Object> { return this.request<Object>('/api/notes/' + id, http.RequestMethod.DELETE); }

  // ---- B：伙伴（不写入成绩/掌握度） ----
  async getCompanion(): Promise<CompanionVM> { return this.request<CompanionVM>('/api/companion'); }
  async saveCompanion(nickname: string, tone: string, motion: string, quiet: boolean, hidden: boolean, placement: string = ''): Promise<CompanionVM> {
    const prefs: CompanionPrefs = { motion: motion };
    if (placement) { prefs.placement = placement; }
    const body: CompanionUpdate = { nickname: nickname, appearance: { theme: 'whale', tone: tone }, prefs: prefs, quiet: quiet, hidden: hidden };
    return this.request<CompanionVM>('/api/companion', http.RequestMethod.PUT, JSON.stringify(body));
  }
  async companionKnowledge(examId: string): Promise<CompanionKnowledgeResponse> {
    return this.request<CompanionKnowledgeResponse>('/api/companion/knowledge?exam_id=' + encodeURIComponent(examId));
  }
  async feedCompanion(examId: string, nodeId: string): Promise<CompanionFeedResponse> {
    return this.request<CompanionFeedResponse>('/api/companion/feed', http.RequestMethod.POST, JSON.stringify({ exam_id: examId, node_id: nodeId }));
  }
  async companionEvent(type: string, meta: string): Promise<Object> { return this.request<Object>('/api/companion/events', http.RequestMethod.POST, JSON.stringify({ type: type, dedupe_key: 'client', meta: JSON.parse(meta) })); }

  // ---- D：专注（服务端计时为准；暂停不计时；结束幂等） ----
  async focusCategories(): Promise<FocusCategoriesResponse> { return this.request<FocusCategoriesResponse>('/api/focus/categories'); }
  async createFocusCategory(name: string, color: string): Promise<FocusCategory> { return this.request<FocusCategory>('/api/focus/categories', http.RequestMethod.POST, JSON.stringify({ name: name, color: color })); }
  async archiveFocusCategory(id: string): Promise<FocusCategory> { return this.request<FocusCategory>('/api/focus/categories/' + id, http.RequestMethod.PUT, JSON.stringify({ archived: true })); }
  async focusTasks(status: string = ''): Promise<FocusTasksResponse> { const q = status ? ('?status=' + status) : ''; return this.request<FocusTasksResponse>('/api/focus/tasks' + q); }
  async createFocusTask(title: string, minutes: number, categoryId: string): Promise<FocusTask> { return this.request<FocusTask>('/api/focus/tasks', http.RequestMethod.POST, JSON.stringify({ title: title, target_minutes: minutes, category_id: categoryId ? categoryId : null })); }
  async updateFocusTask(id: string, status: string): Promise<FocusTask> { return this.request<FocusTask>('/api/focus/tasks/' + id, http.RequestMethod.PUT, JSON.stringify({ status: status })); }
  async focusCurrent(): Promise<FocusCurrent> { return this.request<FocusCurrent>('/api/focus/current'); }
  async focusStart(taskId: string, mode: string, minutes: number): Promise<FocusStartResponse> { return this.request<FocusStartResponse>('/api/focus/start', http.RequestMethod.POST, JSON.stringify({ task_id: taskId ? taskId : null, mode: mode, target_minutes: minutes })); }
  async focusPause(id: string): Promise<Object> { return this.request<Object>('/api/focus/pause', http.RequestMethod.POST, JSON.stringify({ focus_session_id: id })); }
  async focusResume(id: string): Promise<Object> { return this.request<Object>('/api/focus/resume', http.RequestMethod.POST, JSON.stringify({ focus_session_id: id })); }
  async focusFinish(id: string): Promise<FocusFinishResponse> { return this.request<FocusFinishResponse>('/api/focus/finish', http.RequestMethod.POST, JSON.stringify({ focus_session_id: id })); }
  async focusStats(weekStart: string = ''): Promise<FocusStats> { const q = weekStart ? ('?week_start=' + encodeURIComponent(weekStart)) : ''; return this.request<FocusStats>('/api/focus/stats' + q); }
  async examCountdowns(): Promise<CountdownResponse> { return this.request<CountdownResponse>('/api/exams/countdowns'); }
}
