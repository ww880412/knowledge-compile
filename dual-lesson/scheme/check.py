"""Compare an independently authored source inventory to both local article projections."""
import argparse
import hashlib
import re
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'template'))
from dual_view import project, structure
from fidelity import blocks, lesson_root, norm, visible, hidden
from html_document import Document
from trace_check import check_trace, impact_report

# 2026-12-14 收窄：terms 里出现数字不再一律当作实验数字。
# 只有数字不是编号、型号、版本、年份、日期、时刻、序数或列表序号时，才算可能的实验数字；
# 另有一类：证据行是图片、页面文字只作定性比较，但点明了成功率、困惑度、打分等实验指标。
_NUM_FW = str.maketrans('０１２３４５６７８９％．，：', '0123456789%.,:')
_FIG_METRIC = re.compile(r'成功率|困惑度|打分|perplexity|success rate', re.I)


def _number_kinds(text: str) -> list[str]:
    t = text.translate(_NUM_FW)
    kinds = []
    for m in re.finditer(r'\d[\d,]*(?:\.\d+)?', t):
        s, e = m.span()
        num = m.group().replace(',', '')
        ls = s
        while ls > 0 and t[ls - 1].isascii() and (t[ls - 1].isalnum() or t[ls - 1] in '-_@#/.'):
            ls -= 1
        left = t[ls:s]
        post = t[e:e + 12]
        pre = t[max(0, s - 6):s]
        k = 'num'
        if re.search(r'[A-Za-z@#_]', left) or left.endswith('/'):
            k = 'ident'
        elif re.match(r'(?:st|nd|rd|th)\b', post):
            k = 'ident'
        elif (re.match(r'[A-Za-z]', post) and not re.match(r'(?:x|×)\b', post)
              and not re.match(r'(?:K|M|B|k|ms|s|h|GB|MB|KB|TB|KiB|MiB|hrs?|min|tokens?)\b', post)):
            k = 'ident'
        elif re.match(r'\.[A-Za-z]', post):
            k = 'ident'
        elif (re.fullmatch(r'(?:19|20)\d\d', num) and num != '2048'
              and not re.match(r'\s*[KMBk]\b', post)
              and not re.match(r'\s*(?:tokens?|词元|行|个|条|人|道)', post)):
            k = 'year'
        elif (re.match(r'\s*(?:年|月|日|号|年代)', post) or re.match(r':\d\d', post)
              or re.search(r'\d:$', pre) or re.search(r'(?:19|20)\d\d[-/.]$', pre)
              or (re.search(r'\d[-/.]$', pre) and re.fullmatch(r'\d{1,2}', num)
                  and re.search(r'(?:19|20)\d\d[-/.]\d*[-/.]?$', pre))):
            k = 'date'
        elif re.search(r'第\s*$', pre):
            k = 'ordinal'
        elif re.search(r'(?:原图|原表|(?<![\u4e00-\u9fff])图|(?<![\u4e00-\u9fff])表)\s*$', pre):
            k = 'ordinal'
        elif (re.match(r'\s*[.)、]\s*(?!\d)', post) and re.fullmatch(r'\d{1,2}', num)
              and (s == 0 or t[s - 1] in ' \n\t')):
            k = 'listno'
        kinds.append(k)
    return kinds


def _has_plain_number(text: str) -> bool:
    return any(k == 'num' for k in _number_kinds(text))


def _spaced_text(node) -> str:
    if isinstance(node, str):
        return node
    if (node.tag in {'head', 'script', 'style', 'cite'} or node.has('source-anchor')
            or node.has('src') or hidden(node)):
        return ''
    return ' '.join(_spaced_text(c) for c in node.children)


def point_page_text(body: str, pid: str) -> str:
    doc = Document(body)
    parts = []
    for node in doc.root.all():
        if pid in node.attrs.get('data-points', '').split():
            parts.append(_spaced_text(node))
    return re.sub(r'\s+', ' ', ' '.join(parts))


def experiment_number_required(terms, page_text: str, source_text: str) -> bool:
    """True when a numeric evidence point should register experiment."""
    if _has_plain_number(' '.join(str(t) for t in terms)) or _has_plain_number(page_text):
        return True
    if '![' in source_text and _FIG_METRIC.search(' '.join(str(t) for t in terms) + ' ' + page_text):
        return True
    return False


ESSENTIAL = {'definition', 'claim', 'mechanism', 'boundary', 'negation',
             'comparison', 'limitation', 'evidence', 'attribution'}

OPTIONAL = {'illustration', 'repeat', 'incidental'}
DECISION_MARKERS = (
    '不应该', '不要', '不得', '禁止', '例外', '除非', '放弃行动', '停止行动',
    '什么时候不', '何时不',
    'should not', 'must not', 'reasons not to', 'not to reach', 'do not',
    'unless', 'except when',
)
EXPERIMENT_FIELDS = ('name', 'model', 'compare', 'metric', 'values', 'source')


def source_lines_text(original: str, lines: list[int]) -> str:
    numbered = original.splitlines()
    chunks = []
    for line in lines:
        if 1 <= line <= len(numbered):
            chunks.append(numbered[line - 1])
    return chr(10).join(chunks)


def decision_fragments(text: str) -> list[str]:
    found = []
    for marker in DECISION_MARKERS:
        start = 0
        while True:
            idx = text.find(marker, start)
            if idx < 0:
                break
            frag = text[idx: idx + min(24, len(text) - idx)].strip()
            if frag and frag not in found:
                found.append(frag)
            start = idx + len(marker)
    return found


def retained_term_blob(rules: dict) -> str:
    parts = []
    for rule in rules.values():
        if 'omit' in rule:
            continue
        for key in ('terms', 'precision', 'dense'):
            for term in rule.get(key, []) or []:
                if isinstance(term, str):
                    parts.append(term)
    return chr(10).join(parts)



def inspect(source, html, coverage, inventory, review_dir=None, *,
            trace=None, concepts=None, item_id=None):
    original = source.read_bytes()
    digest = hashlib.sha256(original).hexdigest()
    if digest != inventory['source_sha256'] or digest != coverage['source_sha256']:
        if trace is None:
            return ['原文已变化，请重新核对两份清单']
        message = ('原文已变化，请重新核对两份清单\n'
                   f"原文 SHA-256={digest}\n"
                   f"requirements={inventory['source_sha256']}\n"
                   f"coverage={coverage['source_sha256']}")
        body = html.read_text()
        try:
            report = impact_report(coverage, inventory, body, trace)
        except (KeyError, TypeError, AttributeError) as exc:
            report = f'旧登记无法完整读取（{exc}）\n' + impact_report(coverage, inventory, body, None)
        return [message + '\n' + report]
    known = {b['id']: b for b in blocks(original.decode())}
    rules = inventory['points']
    points = {p['id']: p for p in coverage['points']}
    if not rules or rules.keys() != points.keys() or len(points) != len(coverage['points']):
        return ['要点清单缺失、重复或与原文判定不一致']
    body = html.read_text()
    errors, _, _ = structure(body, coverage, html)
    if trace is not None:
        errors.extend(check_trace(trace, concepts, inventory, coverage, body, item_id))
    views = {}
    for view in ['precision', 'dense']:
        root = lesson_root(Document(project(body, view)).root)
        views[view] = {n.attrs['id']: n for n in root.all() if n.attrs.get('id')}
        if review_dir:
            review_dir.mkdir(parents=True, exist_ok=True)
            # Private reading sheets. Omit images, metadata, alt and quiz JSON.
            with (review_dir / (view + '.txt')).open('w') as out:
                for sec in root.all(lambda n: n.tag == 'section'):
                    print('\n#', sec.attrs.get('id'), file=out)
                    for n in sec.all(lambda x: x.tag in ('h1','h2','h3','p','tr','figcaption') or x.has('stat')):
                        print(n.attrs.get('id',''), visible(n, exclude_collapsed=True).strip(), file=out)

    def verify_text(pid, view, locations, rule, scope):
        nodes = [views[view].get(key) for key in locations]
        texts = [norm(visible(n, exclude_collapsed=True)) for n in nodes
                 if n and pid in n.attrs.get('data-points','').split()]
        terms = rule['terms'] + rule.get(view, [])
        if not terms or not texts:
            errors.append(f'{scope} {pid} {view} 缺必保短语或可见讲解')
        for term in terms:
            if not isinstance(term, str) or not term.strip() or not any(norm(term) in t for t in texts):
                errors.append(f'{scope} {pid} {view} 缺 {term!r}')

    for pid, rule in rules.items():
        point = points[pid]
        roles = set(rule['roles'])
        if not roles or roles - (ESSENTIAL | OPTIONAL) or set(point.get('roles', [])) != roles:
            errors.append(f'{pid} 语义角色缺失、未知或与原文判定不一致')
        lines = rule['lines']
        if not lines or any(not any(known[b]['line'] <= line <= known[b]['end_line']
                                     for b in point['blocks']) for line in lines):
            errors.append(f'{pid} 证据行与原文块不符')
        reason = rule.get('omit')
        if 'omit' in rule and (roles & ESSENTIAL or not isinstance(reason, str)
                               or not reason.strip() or '精度保留' in reason or '精度还在' in reason):
            errors.append(f'{pid} 非可省角色或无有效省略理由')

        # 2026-12-14: omitted illustration may still hide judgment rules; check source lines.
        if reason is not None and not (roles & ESSENTIAL):
            src_txt = source_lines_text(original.decode(), lines)
            frags = decision_fragments(src_txt)
            if frags:
                blob = retained_term_blob(rules)
                survivors = [m for m in DECISION_MARKERS if m in src_txt and m in blob]
                if not survivors:
                    errors.append(
                        f'{pid} 省略案例的证据行含判断用语（如 {frags[0]!r}），'
                        f'但保留点未登记对应规则短语；先拆出「何时不做 / 换做法 / 如何评判」'
                    )
        # 2026-12-14: experiment numbers must bind name/model/compare/metric/values/source.
        if 'evidence' in roles and 'omit' not in rule:
            exp = rule.get('experiment')
            terms = rule.get('terms') or []
            has_number = any(any(ch.isdigit() for ch in str(t)) for t in terms)
            if has_number:
                page_text = point_page_text(body, pid)
                src_txt = source_lines_text(original.decode(), lines)
                has_number = experiment_number_required(terms, page_text, src_txt)
            if has_number:
                    if not isinstance(exp, dict):
                        errors.append(f'{pid} 实验结果须登记 experiment 对象（name/model/compare/metric/values/source）')
                    else:
                        for field in EXPERIMENT_FIELDS:
                            val = exp.get(field)
                            if field == 'values':
                                if not isinstance(val, list) or not val:
                                    errors.append(f'{pid} experiment.values 须为非空列表')
                            elif not isinstance(val, str) or not val.strip():
                                errors.append(f'{pid} experiment.{field} 缺失或为空')
        if reason is None:
            verify_text(pid, 'precision', point['target'], rule, '正文')

        records = [r for r in coverage['views']['dense'] if pid in r['targets'] or
                   any(item['point'] == pid for item in r['omits'])]
        if not records:
            if reason is not None:
                errors.append(f'{pid} 共用点不能登记高密度省略')
            else:
                verify_text(pid, 'dense', point['target'], rule, '共用')
        for rec in records:
            sid = rec['section']
            omitted = [x for x in rec['omits'] if x['point'] == pid]
            if omitted:
                if roles & ESSENTIAL or not reason or reason != omitted[0]['reason']:
                    errors.append(f'{sid} {pid} 禁止省略或理由不符 ({",".join(sorted(roles))})')
                continue
            if reason is not None or pid not in rec['core_points']:
                errors.append(f'{sid} {pid} 与原文保留判定不一致')
            else:
                verify_text(pid, 'dense', rec['targets'][pid], rule, sid)
    return errors


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ['source','html','coverage','inventory']:
        parser.add_argument(name, type=Path)
    parser.add_argument('--review-dir', type=Path)
    parser.add_argument('--trace', type=Path, help='私有 trace.json，启用追溯校验')
    parser.add_argument('--concepts', type=Path, help='概念库 concepts.json，与 --trace 一起使用')
    parser.add_argument('--item-id', help='预期的条目 ID，防止误用其他条目的引用')
    a = parser.parse_args()
    if not a.trace and (a.concepts or a.item_id):
        parser.error('--concepts 和 --item-id 只用于 --trace')
    if a.trace and not a.concepts:
        parser.error('--trace 须同时指定 --concepts concepts.json')
    try:
        coverage = json.loads(a.coverage.read_text())
        inventory = json.loads(a.inventory.read_text())
        trace = concepts = None
        if a.trace:
            trace = json.loads(a.trace.read_text())
            if not isinstance(trace, dict):
                raise ValueError('trace 须为 JSON 对象')
            concepts = json.loads(a.concepts.read_text())
        errors = inspect(a.source, a.html, coverage, inventory, a.review_dir,
                         trace=trace, concepts=concepts, item_id=a.item_id)
    except (KeyError, AttributeError, ValueError, TypeError, OSError, IndexError) as exc:
        print('输入错误', exc, file=sys.stderr)
        return 2
    for error in errors:
        print('ERROR', error)
    if trace is not None:
        print('trace', trace.get('item_id'), 'source_sha256=' + str(trace.get('source_sha256')))
    print('FAIL' if errors else 'PASS', len(coverage['points']), 'points,',
          sum(len(r['omits']) for r in coverage['views']['dense']), 'omits,', len(errors), 'errors')
    return int(bool(errors))


if __name__ == '__main__':
    sys.exit(main())
