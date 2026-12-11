"""Ocean 2026-12-09 鸿蒙侧真机布局/交互验收。

不读取密码/凭据、不清数据、不卸载应用；只在已安装的能考应用前台操作。
运行前：设备已连接、已安装协调者签名 HAP、当前为本人账号且已连接服务。
结果写 docs/collaboration/ocean-20261209/native-acceptance-results.json。
"""
import json
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'scripts/acceptance/delivery-readiness/native_helpers'))
import device_surface as d  # noqa: E402

OUT = ROOT / 'docs/collaboration/ocean-20261209/native-acceptance-results.json'
CHECKS = []


def check(name, ok, detail=''):
    CHECKS.append({'name': name, 'ok': bool(ok), 'detail': detail})
    print(('PASS ' if ok else 'FAIL ') + name + ((' — ' + detail) if detail else ''), flush=True)


def nodes():
    return d.observe()


def texts():
    return [a.get('text', '') for a, p in nodes() if a.get('text')]


def attrs(fragment):
    found = []
    for a, p in nodes():
        hay = ' '.join(str(a.get(k, '')) for k in ('text', 'description', 'hint', 'accessibilityText'))
        if fragment in hay:
            found.append(a)
    return found


def has_id(node_id):
    return any(a.get('id') == node_id for a, p in nodes())


def click_text_any(text):
    d.click_text(text)
    time.sleep(.5)


def wait_text(text, timeout=8.0):
    end = time.monotonic() + timeout
    while time.monotonic() < end:
        if text in texts():
            return True
        time.sleep(.25)
    return False


def swipe_fish():
    fish = attrs('小考，可拖动')
    if not fish:
        return False
    l, t, r, b = d.bounds(fish[0])
    d.run('shell', 'uitest', 'uiInput', 'swipe', str((l + r) // 2), str((t + b) // 2),
          str((l + r) // 2 - 70), str((t + b) // 2 - 35), '600')
    time.sleep(.6)
    return True


def run():
    try:
        click_text_any('小考')
        check('海洋页打开', wait_text('小考的海') or wait_text('知识投喂'))
        check('抽象海浪页仍有小考标题', wait_text('小考的海'))
        check('海洋页存在海中舞台', has_id('ocean-native-stage'))
        check('海洋页主鱼可见（非跨页鱼）', has_id('ocean-native-fish') or ('唤回小考' in texts()))
        check('海洋页不叠加跨页鱼', not has_id('global-companion-fish'))
        check('知识投喂主入口可见', wait_text('知识投喂'))
        if '选择知识点' in texts():
            click_text_any('选择知识点')
            check('知识投喂面板可展开', wait_text('知识投喂') and ('重新检查' in texts() or '选择知识点' in texts()))

        click_text_any('今日')
        time.sleep(.5)
        fish = attrs('小考，可拖动')
        check('其他页面出现可拖动跨页小考', has_id('global-companion-fish') and len(fish) >= 1, 'accessibilityText/id')
        if fish:
            check('拖动小考可完成且不报错', swipe_fish())
            click_text_any('小考')
        check('回到海洋页跨页鱼隐藏且主鱼恢复', has_id('ocean-native-stage') and not has_id('global-companion-fish') and (has_id('ocean-native-fish') or '唤回小考' in texts()))
        check('面板按需展开', wait_text('摸摸') or wait_text('翻身'))
        check('面板保留互动入口', ('摸摸' in texts()) and ('翻身' in texts()) and ('泡泡' in texts()) and ('呼吸' in texts()) and ('隐藏' in texts()))
    except Exception as exc:  # noqa: BLE001
        check('真机布局/交互脚本完成', False, exc.__class__.__name__ + ': ' + str(exc)[:160])
    finally:
        result = {
            'scope': 'Actual installed Harmony package, own account, device UI observation; no credentials or data changes.',
            'checks': CHECKS,
            'passed': sum(1 for c in CHECKS if c['ok']),
            'failed': sum(1 for c in CHECKS if not c['ok']),
            'unverified': ['真实知识投喂需要后端契约接口与可见考试；脚本只检查入口/面板，不伪造投喂成功。',
                           '模拟 draft 自动隐藏、旋转/最大字体、键盘方向键与 Escape 需要在协调者真机步骤中复核。'],
        }
        OUT.parent.mkdir(parents=True, exist_ok=True)
        OUT.write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
        print(json.dumps({'passed': result['passed'], 'failed': result['failed']}, ensure_ascii=False), flush=True)
        if result['failed']:
            raise SystemExit(1)


if __name__ == '__main__':
    run()