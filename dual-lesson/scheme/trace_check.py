"""Read-only cross-checks for the private trace. Uses the template's HTML parser."""
from collections import defaultdict
import re

from fidelity import lesson_root
from html_document import Document
from lint import component_data


def section_index(body):
    """Index actual page IDs by their enclosing top-level section, including shared ones."""
    root = lesson_root(Document(body).root)
    owners = {}
    for section in root.all(lambda n: n.parent is root and n.tag == 'section'):
        sid = section.attrs.get('id')
        if sid:
            owners[sid] = sid
            for node in section.all():
                if node.attrs.get('id'):
                    owners[node.attrs['id']] = sid
    return root, owners


def quiz_size(root):
    size = 0
    for box in root.all(lambda n: n.has('quiz')):
        questions = component_data(box, 'quiz')
        if not isinstance(questions, list) or not questions:
            raise ValueError(f'quiz L{box.line} 须为非空题目数组')
        for q in questions:
            if not isinstance(q, dict) or not valid_id(q.get('q')):
                raise ValueError(f'quiz L{box.line} 题号 {size} 缺题干')
            size += 1
    return size


def valid_id(value):
    return isinstance(value, str) and bool(value.strip())


def check_trace(trace, concepts, inventory, coverage, body, expected_item=None):
    errors = []
    if not isinstance(trace, dict) or set(trace) != {'item_id', 'source_sha256', 'points'}:
        return ['trace 顶层字段须为 item_id、source_sha256、points']
    item = trace['item_id']
    if not valid_id(item) or (expected_item is not None and item != expected_item):
        errors.append(f'trace item_id 无效或不符 {item!r}，预期 {expected_item!r}')
    digest = trace['source_sha256']
    if not (isinstance(digest, str) and re.fullmatch('[0-9a-f]{64}', digest)
            and digest == inventory['source_sha256'] == coverage['source_sha256']):
        errors.append('trace source_sha256 与 requirements / coverage 不一致或格式错误')
    if not isinstance(trace['points'], list):
        return errors + ['trace points 须为数组']

    refs = {(c['id'], ref['card']) for c in concepts for ref in c['refs']
            if ref['item'] == item and type(ref['card']) is int}
    root, owners = section_index(body)
    size = quiz_size(root)
    sections = set(owners.values())
    targets = {p['id']: set(p['target']) for p in coverage['points']}
    for record in coverage['views']['dense']:
        for pid, ids in record['targets'].items():
            targets.setdefault(pid, set()).update(ids)

    seen = set()
    fields = {'point_id', 'section_anchors', 'concepts', 'questions'}
    for index, row in enumerate(trace['points']):
        if (not isinstance(row, dict) or not fields <= row.keys() <= fields | {'notes'}
                or not valid_id(row['point_id']) or not isinstance(row.get('notes', ''), str)):
            errors.append(f'trace points[{index}] 字段缺失或无效')
            continue
        pid = row['point_id']
        if pid in seen or pid not in inventory['points']:
            errors.append(f'trace {pid} 要点重复或不在 requirements 中')
        seen.add(pid)
        if not all(isinstance(row[k], list) for k in ('section_anchors', 'concepts', 'questions')):
            errors.append(f'trace {pid} 章节、概念卡、题号须为数组')
            continue

        anchors = row['section_anchors']
        actual = {owners[t] for t in targets.get(pid, ()) if t in owners}
        if not all(valid_id(s) and s in sections for s in anchors):
            errors.append(f'trace {pid} 章节锚点不存在或无效 {anchors!r}')
        elif len(set(anchors)) != len(anchors) or set(anchors) != actual:
            errors.append(f'trace {pid} 章节重复或与两版落点不符，预期 {sorted(actual)}')

        cards = set()
        for ref in row['concepts']:
            if (not isinstance(ref, dict) or set(ref) != {'concept_id', 'card'}
                    or not valid_id(ref['concept_id']) or type(ref['card']) is not int):
                errors.append(f'trace {pid} 概念卡格式错误 {ref!r}')
                continue
            key = (ref['concept_id'], ref['card'])
            if key not in refs or key in cards:
                errors.append(f'trace {pid} 概念引用不存在或重复 {item} {key[0]} card={key[1]}')
            cards.add(key)

        numbers = row['questions']
        if not all(type(n) is int and 0 <= n < size for n in numbers):
            errors.append(f'trace {pid} 题号无效 {numbers!r}，quiz 共 {size} 题，从 0 起')
        elif len(set(numbers)) != len(numbers):
            errors.append(f'trace {pid} 题号重复 {numbers!r}')
    for pid in inventory['points']:
        if pid not in seen:
            errors.append(f'trace 缺少要点 {pid}')
    return errors


def impact_report(coverage, inventory, body, trace):
    """A changed file digest cannot localize edits. List the entire old dependency set."""
    _, owners = section_index(body)
    precision = {p['id']: p['target'] for p in coverage['points']}
    dense = defaultdict(list)
    records = coverage['views']['dense']
    private = {r['section'] for r in records}
    for rec in records:
        for pid, ids in rec['targets'].items():
            dense[pid].extend(ids)
        for omit in rec['omits']:
            dense[omit['point']].append(f"省略@{rec['section']}")
    rows = {row['point_id']: row for row in trace['points']} if trace else {}
    lines = ['可能受影响的全部要点（按旧登记逐项复核，文件哈希无法定位具体改动）']
    if not trace:
        lines.append('未提供 trace，概念卡和题号未知。')
    for pid in dict.fromkeys([*inventory['points'], *precision, *rows]):
        targets = precision.get(pid, [])
        shared = [t for t in targets if t in owners and owners[t] not in private]
        locations = dense[pid] + shared
        row = rows.get(pid)
        anchors = list(dict.fromkeys(owners[t] for t in targets + locations if t in owners))
        cards = questions = '未知'
        if row is not None:
            anchors = list(dict.fromkeys(anchors + row['section_anchors']))
            cards = ', '.join(f"{c['concept_id']} card={c['card']}" for c in row['concepts']) or '[]'
            questions = row['questions']
        lines.append(f"[{pid}] 精度 target={targets} | 高密度 targets={locations} | "
                     f"章节={anchors} | 概念卡={cards} | 题号={questions}")
    return '\n'.join(lines)
