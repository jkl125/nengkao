// 独立静态验收：鸿蒙学习/复习/模拟七页的语法规整与布局约束。
// 只做源码解析与结构断言；不编译、不签名、不启动设备。
const fs = require('fs');
const ts = require('typescript');

const root = process.cwd();
const files = {
  MockPage: root + '/harmony/entry/src/main/ets/view/MockPage.ets',
  PracticeTab: root + '/harmony/entry/src/main/ets/view/PracticeTab.ets',
  StudyPointPage: root + '/harmony/entry/src/main/ets/view/StudyPointPage.ets',
  AssistantTab: root + '/harmony/entry/src/main/ets/view/AssistantTab.ets',
  SourceTab: root + '/harmony/entry/src/main/ets/view/SourceTab.ets',
  NotesTab: root + '/harmony/entry/src/main/ets/view/NotesTab.ets',
  ReviewPage: root + '/harmony/entry/src/main/ets/view/ReviewPage.ets'
};

const results = [];
function check(name, ok, detail) {
  results.push({ name, ok: !!ok, detail: detail === undefined ? '' : String(detail) });
}
function read(path) { return fs.readFileSync(path, 'utf8'); }
function stripNoise(text) {
  let out = '';
  let i = 0;
  while (i < text.length) {
    const c = text[i];
    const n = text[i + 1];
    if (c === '/' && n === '/') { while (i < text.length && text[i] !== '\n') { i++; } continue; }
    if (c === '/' && n === '*') {
      i += 2;
      while (i < text.length && !(text[i] === '*' && text[i + 1] === '/')) { i++; }
      i += 2;
      continue;
    }
    if (c === "'" || c === '"') {
      const q = c;
      i++;
      while (i < text.length) {
        if (text[i] === '\\') { i += 2; continue; }
        if (text[i] === q) { i++; break; }
        i++;
      }
      out += '""';
      continue;
    }
    out += c;
    i++;
  }
  return out;
}
function balance(text) {
  const clean = stripNoise(text);
  const stack = [];
  const pairs = { ')': '(', ']': '[', '}': '{' };
  let line = 1;
  for (let i = 0; i < clean.length; i++) {
    const c = clean[i];
    if (c === '\n') { line++; continue; }
    if (c === '(' || c === '[' || c === '{') { stack.push({ c, line }); continue; }
    if (c === ')' || c === ']' || c === '}') {
      const top = stack.pop();
      if (!top || top.c !== pairs[c]) { return { ok: false, detail: 'unmatched ' + c + ' line ' + line }; }
    }
  }
  if (stack.length) { return { ok: false, detail: 'unclosed ' + stack[stack.length - 1].c + ' line ' + stack[stack.length - 1].line }; }
  return { ok: true, detail: '' };
}
function cutBlock(text, marker) {
  const idx = text.indexOf(marker);
  if (idx < 0) { return text; }
  const brace = text.indexOf('{', idx);
  if (brace < 0) { return text; }
  let depth = 0;
  let started = false;
  for (let i = brace; i < text.length; i++) {
    if (text[i] === '{') { depth++; started = true; }
    if (text[i] === '}') {
      depth--;
      if (started && depth === 0) {
        return text.slice(0, idx) + text.slice(i + 1);
      }
    }
  }
  return text;
}
function removeBuild(text) {
  let out = text;
  while (out.indexOf('@Builder') >= 0) {
    const next = cutBlock(out, '@Builder');
    if (next === out) { break; }
    out = next;
  }
  out = cutBlock(out, '  build() {');
  return out;
}
function syntax(text, name) {
  let body = removeBuild(text);
  body = body.replace(/export\s+struct\s+/g, 'export class ');
  body = body.replace(/^\s*@Component\s*$/gm, '');
  body = body.replace(/@Watch\(['"][^'"]+['"]\)\s*/g, '');
  const out = ts.transpileModule(body, {
    fileName: name + '.ts',
    compilerOptions: { target: ts.ScriptTarget.ES2020, experimentalDecorators: true },
    reportDiagnostics: true
  });
  const errors = (out.diagnostics || []).filter(d => d.category === ts.DiagnosticCategory.Error);
  return { ok: errors.length === 0, detail: errors.map(d => ts.flattenDiagnosticMessageText(d.messageText, ' ')).join('; ') };
}

const source = {};
for (const name of Object.keys(files)) {
  const text = read(files[name]);
  source[name] = text;
  const b = balance(text);
  check(name + ' balanced', b.ok, b.detail);
  const s = syntax(text, name);
  check(name + ' logic TS syntax (build DSL excluded)', s.ok, s.detail);
}

const practice = source.PracticeTab;
const study = source.StudyPointPage;
const assistant = source.AssistantTab;
const notes = source.NotesTab;
const review = source.ReviewPage;
const mock = source.MockPage;
const sourceTab = source.SourceTab;

check('practice long options use content height',
  /Button\(\{ type: ButtonType\.Normal \}\)[\s\S]{0,900}constraintSize\(\{ minHeight: 46 \}\)/.test(practice));
check('practice no fixed option button height',
  !/Button\(String\.fromCharCode\(65 \+ index\)[\s\S]{0,100}\.height\(46\)/.test(practice));
check('practice load failure has retry', practice.indexOf('重新读取已保存题目') >= 0);
check('practice hint target >=44', /给我一点提示[\s\S]{0,200}\.height\(44\)/.test(practice));

check('study title allows two lines', /Text\(this\.nodeTitle[\s\S]{0,240}maxLines\(2\)/.test(study));
check('study tabs >=44', /tabBtn[\s\S]{0,200}\.height\(44\)/.test(study));
check('study status is plain text', /statusLabel\(this\.nodeStatus\)[\s\S]{0,60}fontColor\(statusColor\(this\.nodeStatus\)\)/.test(study) && !/statusLabel\(this\.nodeStatus\)[\s\S]{0,120}backgroundColor\('#FFFFFF'\)/.test(study));
check('study personal action >=44', /纳入当前考试[\s\S]{0,160}\.height\(44\)/.test(study));

check('assistant input has visible label', assistant.indexOf("'你的问题'") >= 0);
check('assistant mode targets >=44', /modeTab\(label: string,[\s\S]{0,240}\.height\(44\)/.test(assistant));
check('assistant citations stack actions below text',
  /Text\(citationText[\s\S]{0,360}Button\('查看原页', \{ type: ButtonType\.Normal \}\)\.height\(44\)/.test(assistant));
check('assistant citation actions >=44',
  /Button\('查看原页', \{ type: ButtonType\.Normal \}\)\.height\(44\)[\s\S]{0,360}Button\('收藏', \{ type: ButtonType\.Normal \}\)\.height\(44\)/.test(assistant));
check('assistant history retry >=44', assistant.indexOf("Button('重试', { type: ButtonType.Normal }).height(44)") >= 0);
check('assistant secondary actions are transparent', (assistant.match(/backgroundColor\(Color\.Transparent\)/g) || []).length >= 5);

check('notes input has visible label', notes.indexOf("'笔记内容'") >= 0);
check('notes actions >=44',
  /Button\('编辑', \{ type: ButtonType\.Normal \}\)\.height\(44\)[\s\S]{0,280}Button\('删除', \{ type: ButtonType\.Normal \}\)\.height\(44\)/.test(notes));
check('notes secondary actions are transparent', (notes.match(/backgroundColor\(Color\.Transparent\)/g) || []).length >= 4);
check('notes empty not shown while loading/failed',
  notes.indexOf('!this.loading && this.notes.length === 0 && !this.msg') >= 0);

check('review separates no-service from load error',
  review.indexOf('hasService') >= 0 && review.indexOf('正在读取错题与当前考试') >= 0 && review.indexOf('if (!this.connected)') < 0);
check('review shows exam name not id', review.indexOf('this.examName') >= 0 && review.indexOf("'当前考试：' + (this.examName") >= 0);
check('review empty waits for load/error',
  review.indexOf('!this.loading && !this.msg && this.mistakes.length === 0') >= 0);

check('mock current exam uses real name', mock.indexOf('this.examName ? this.examName') >= 0 && /Text\('当前考试：' \+ \(this\.examId/.test(mock) === false);
check('mock long options use content height',
  /Button\(\{ type: ButtonType\.Normal \}\)[\s\S]{0,1000}constraintSize\(\{ minHeight: 46 \}\)/.test(mock));
check('mock no fixed option button height',
  !/Button\(String\.fromCharCode\(65 \+ index\)[\s\S]{0,100}\.height\(46\)/.test(mock));
check('mock remaining time readable', /Text\('剩余时间'\)[\s\S]{0,220}this\.timeText\(\)[\s\S]{0,120}fontSize\(34\)/.test(mock));
check('mock states are distinct',
  ['正在准备试卷', '模拟卷已准备好', '剩余时间', '时间已到', '本次得分', '正确答案：'].every(t => mock.indexOf(t) >= 0));
check('mock result detail stays inside submitted block',
  /status === 'submitted'[\s\S]{0,1200}正确答案：/.test(mock));
check('mock endBusy wiring preserved', (mock.match(/this\.endBusy\(gen\)/g) || []).length === 6,
  (mock.match(/this\.endBusy\(gen\)/g) || []).length + ' calls');
check('mock mutation guard preserved', (mock.match(/guard\.endMutation\(\)/g) || []).length === 6,
  (mock.match(/guard\.endMutation\(\)/g) || []).length + ' calls');
check('mock visibility lifecycle preserved', mock.indexOf('!this.visible') >= 0 && mock.indexOf('.onHidden') >= 0);
check('mock viewGen guard preserved', mock.indexOf('mockViewMatches') >= 0 && mock.indexOf('this.viewGen = this.viewGen + 1') >= 0);
check('source request guard preserved', sourceTab.indexOf('SourceRequestGuard') >= 0 && sourceTab.indexOf('sourceResultCurrent') >= 0);
check('assistant late response guards preserved', assistant.indexOf('samePageIdentity') >= 0);
check('study recovery helper retained', study.indexOf('recoveryText') >= 0);

const allSix = practice + study + assistant + notes + mock + review;
check('no pale pill button background remains', allSix.indexOf("backgroundColor('#E9EEF8')") < 0);
check('secondary text actions use transparent background',
  [study, practice, assistant, notes, mock, review].every(t => t.indexOf('backgroundColor(Color.Transparent)') >= 0));
check('study secondary text actions', (study.match(/backgroundColor\(Color\.Transparent\)/g) || []).length >= 4);
check('practice secondary text actions', (practice.match(/backgroundColor\(Color\.Transparent\)/g) || []).length >= 3);
check('review secondary text actions', (review.match(/backgroundColor\(Color\.Transparent\)/g) || []).length >= 3);
check('mock secondary text actions', (mock.match(/backgroundColor\(Color\.Transparent\)/g) || []).length >= 5);
check('primary controls use modest radius',
  (allSix.match(/borderRadius\(9\)/g) || []).length >= 8,
  (allSix.match(/borderRadius\(9\)/g) || []).length + ' radius9 controls');
check('study page uses 20 margin', study.indexOf("padding({ left: 20, right: 20") >= 0 || study.indexOf('padding(20)') >= 0);
check('practice page uses 20 margin', practice.indexOf("padding({ left: 20, right: 20") >= 0);
check('assistant page uses 20 margin', assistant.indexOf("padding({ left: 20, right: 20") >= 0);
check('notes page uses 20 margin', notes.indexOf("padding({ left: 20, right: 20") >= 0);
check('mock page uses 20 margin', mock.indexOf("padding({ left: 20, right: 20") >= 0);
check('review page uses 20 margin', review.indexOf("padding({ left: 20, right: 20") >= 0);
check('practice result options remain readable static rows',
  practice.indexOf('practice-result-option-') >= 0 && /if \(this\.result\) \{\s*Row\(\{ space: 10 \}\)/.test(practice));
check('mock result options remain readable static rows',
  mock.indexOf('mock-result-option-') >= 0 && mock.indexOf('Results are readable static content') >= 0);

let passed = 0;
for (const r of results) {
  if (r.ok) { passed++; }
  console.log((r.ok ? 'PASS' : 'FAIL') + ' ' + r.name + (r.detail ? ' => ' + r.detail : ''));
}
console.log('RESULT ' + passed + '/' + results.length);
process.exit(passed === results.length ? 0 : 1);