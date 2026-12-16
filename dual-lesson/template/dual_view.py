"""Structural validation and source projections for public dual articles."""
from collections import Counter
from copy import deepcopy
from pathlib import Path
from urllib.parse import unquote

from fidelity import check, check_coverage, hidden, lesson_root, norm, visible
from html_document import Document, Node, serialize
from lint import lint

MARKER = '<!-- views: dual -->'


def enabled(body):
    return body.split('\n', 1)[0] == MARKER


def project(body, view):
    root = lesson_root(Document(body).root)
    for node in list(root.all()):
        if node.attrs.get('data-view') in {'precision', 'dense'} - {view}:
            node.parent.children.remove(node)
    return ''.join(serialize(child) for child in root.children)


def original(node):
    return node.tag == 'figure' and node.has('orig') or node.tag == 'table' and bool(node.attrs.get('data-asset'))


def structure(body, coverage, lesson_path):
    root = lesson_root(Document(body).root)
    errors = []
    ids = {n.attrs['id']: n for n in root.all() if 'id' in n.attrs}
    for ident, count in Counter(n.attrs['id'] for n in root.all() if 'id' in n.attrs).items():
        if not ident or count > 1:
            errors.append(f'双视图 ID 无效或重复 #{ident}')
    sections = {}
    dense_targets = {}
    omitted_points = set()
    assets = {asset['id']: asset for asset in coverage.get('assets', [])}

    def owner(node):
        while node and node.parent is not root:
            node = node.parent
        return node

    def view(node):
        while node and node is not root:
            if node.attrs.get('data-view') in ('precision', 'dense'):
                return node.attrs['data-view']
            node = node.parent

    for node in root.all():
        section = owner(node)
        kind = node.attrs.get('data-view')
        ident = node.attrs.get('id')
        if kind and (kind not in {'precision', 'dense', 'shared'} or
                     (kind == 'shared' and node is not section) or
                     (kind != 'shared' and (node.parent is not section or section is node))):
            errors.append(f'双视图层级无效 L{node.line}')
        if ident and ident.startswith('dense-') != (view(node) == 'dense'):
            errors.append(f'双视图 ID 前缀错误 #{ident}')
        if original(node) and (node.parent is not section or view(node)):
            errors.append(f'原图原表必须是章节共用节点 L{node.line}')
        if node.tag == 'a' and node.attrs.get('href', '').startswith('#'):
            destination = unquote(node.attrs['href'][1:])
            if destination not in ids or (view(node) == 'dense' and owner(ids[destination]) is not section):
                errors.append(f'双视图锚点失效或跨章 #{destination}')
        if node.tag == 'img':
            url = node.attrs.get('src', '')
            aid = node.parent.attrs.get('data-asset')
            base = Path(lesson_path).resolve().parent
            path = (base / url).resolve()
            if (not url or not path.is_relative_to(base) or not path.is_file() or
                    not original(node.parent) or aid not in assets or assets[aid].get('private')):
                errors.append(f'公开图片超出已登记资产范围 L{node.line}')
        if any(a in node.attrs for a in ('srcset', 'poster')) or node.tag in {'iframe', 'object', 'embed', 'video', 'audio', 'link', 'base', 'source'} or (
                node.tag == 'script' and node.attrs.get('type') != 'application/json'):
            errors.append(f'公开正文含额外资源入口 L{node.line}')
    for section in root.children:
        if not isinstance(section, Node):
            continue
        sid = section.attrs.get('id')
        if section.tag != 'section' or not sid or not (section.has('hero') or section.has('sec')):
            errors.append(f'双视图顶层须为带 ID 的章节 L{section.line}')
            continue
        private = [n for n in section.children if isinstance(n, Node) and n.attrs.get('data-view') in {'precision','dense'}]
        if section.attrs.get('data-view') == 'shared' or section.has('hero'):
            if private:
                errors.append(f'共用章节含私有块 #{sid}')
            continue
        sections[sid] = section
        children = [n for n in section.children if isinstance(n, Node)]
        headers = [n for n in children if n.tag == 'header']
        pairs = [n.attrs.get('data-view') for n in private]
        if not pairs or pairs != ['precision', 'dense'] * (len(pairs)//2) or any(
                not visible(n).strip() for n in private) or any(
                children.index(p)+1 != children.index(d) for p,d in zip(private[::2], private[1::2])):
            errors.append(f'缺非空相邻精度／高密度配对 #{sid}')
        if len(headers) != 1 or len(list(section.all(lambda n:n.tag == 'h2'))) != 1 or not list(headers[0].all(lambda n:n.tag == 'h2')):
            errors.append(f'缺单一共用结论标题 #{sid}')
        dense = [n for n in private if view(n) == 'dense']
        compare = [n for block in dense for n in block.all(lambda n:n.has('compare') or n.has('dense-cards'))]
        if not compare:
            errors.append(f'缺高密度对照或卡片 #{sid}')
        for block in dense:
            for link in block.all(lambda n:n.tag == 'a'):
                href = link.attrs.get('href', '')
                dest = ids.get(unquote(href[1:])) if href.startswith('#') else None
                if not dest or owner(dest) is not section or not original(dest):
                    errors.append(f'高密度只允许链接同节共用原图原表 #{sid}')

    records = coverage.get('views', {}).get('dense')
    if not isinstance(records, list) or Counter(r['section'] for r in records) != Counter(sections.keys()):
        return errors + ['views.dense 须覆盖每个讲解节恰一次'], {}, set()
    for record in records:
        sid = record['section']
        section = sections[sid]
        precision = {p['id']: {t for t in p['target'] if t in ids and owner(ids[t]) is section}
                     for p in coverage.get('points', [])}
        precision = {pid: targets for pid, targets in precision.items() if targets}
        core, targets, omits = (record[key] for key in ('core_points', 'targets', 'omits'))
        if not isinstance(core,list) or not isinstance(targets,dict) or not isinstance(omits,list):
            errors.append(f'密度覆盖字段类型错误 #{sid}')
            continue
        omitted = {item['point'] for item in omits}
        omitted_points.update(omitted)
        if (not core or len(core) != len(set(core)) or len(omitted) != len(omits) or
                not set(core) <= set(targets) or set(targets) & omitted or set(targets) | omitted != set(precision)):
            errors.append(f'密度目标和省略未准确覆盖精度落点 #{sid}')
        for item in omits:
            anchor = item['precision_anchor']
            if (not item['reason'].strip() or anchor not in precision.get(item['point'],set()) or
                    hidden(ids[anchor]) or view(ids[anchor]) != 'precision'):
                errors.append(f'省略缺同章精度落点或理由 #{sid} {item["point"]}')
        required = record.get('required', {})
        if not isinstance(required, dict) or not required.keys() <= targets.keys():
            errors.append(f'密度限定登记必须对应保留点 #{sid}')
            continue
        for pid, locations in targets.items():
            if not isinstance(locations,list) or not locations or len(set(locations)) != len(locations):
                errors.append(f'密度落点须为非空且唯一的 ID 列表 #{sid} {pid}')
                continue
            private_text = []
            for ident in locations:
                node = ids.get(ident)
                if (not node or owner(node) is not section or hidden(node) or
                        pid not in node.attrs.get('data-points','').split() or not visible(node).strip() or
                        (view(node) != 'dense' and not original(node))):
                    errors.append(f'密度落点无效 #{sid} {pid} #{ident}')
                elif view(node) == 'dense':
                    private_text.append(visible(node))
            if pid in core and not private_text:
                errors.append(f'密度核心要点缺实际讲解 #{sid} {pid}')
            terms = required.get(pid, [])
            if not isinstance(terms, list) or any(not isinstance(term, str) or not term.strip() for term in terms):
                errors.append(f'密度限定须为非空词组列表 #{sid} {pid}')
            elif any(norm(term) not in norm(' '.join(private_text)) for term in terms):
                errors.append(f'密度正文缺登记限定 #{sid} {pid}')
            dense_targets.setdefault(pid, []).extend(locations)
    return errors, dense_targets, omitted_points


def validate(body, source_path, lesson_path, coverage, terms=None):
    if not source_path or not isinstance(coverage, dict):
        return ['双视图须提供原文和 coverage'], [], [], []
    source = Path(source_path).read_text()
    try:
        errors, targets, omitted = structure(body, coverage, lesson_path)
    except (ValueError, KeyError, TypeError, AttributeError) as exc:
        return [f'双视图覆盖结构无效：{exc}'], [], [], []
    if errors:
        return errors, [], [], []
    precision = project(body, 'precision')
    dense = project(body, 'dense')
    le, warnings = lint(precision, terms, source, coverage)
    fe, report = check(source, body, source_path, lesson_path, coverage, precision_html=precision)
    pe, pr = check_coverage(source_path, lesson_path, coverage, lesson_html=precision)
    dense_coverage = deepcopy(coverage)
    inactive = omitted - targets.keys()
    for point in dense_coverage['points']:
        if point['id'] in targets:
            point['target'] = targets[point['id']]
    de, dr = check_coverage(source_path, lesson_path, dense_coverage, lesson_html=dense, omitted_points=inactive)
    return le, warnings, fe + pe + ['高密度 '+e for e in de], report + pr + ['高密度 '+line for line in dr]
