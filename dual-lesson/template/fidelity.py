#!/usr/bin/env python3
"""Check supplied Markdown against visible close-reading blocks or public excerpts.
Supported block grammar and limits are documented in SKILL.md. Never fetches assets.
"""
import argparse
import base64
import hashlib
import mimetypes
from collections import Counter
from difflib import SequenceMatcher
import html
import json
from pathlib import Path
import re
import unicodedata
from html_document import Document, Node

IMAGE=re.compile(r'!\[([^\]]*)\]\((<[^>]+>|[^\s)]+)(?:\s+["\'].*?["\'])?\)')
LINK=re.compile(r'(?<!!)\[([^\]]+)\]\((<[^>]+>|[^\s)]+)(?:\s+["\'].*?["\'])?\)')
LIST_ITEM=re.compile(r'^\s*(?:[-+*]|\d+[.)])\s+')

def plain(text):
    code=[]
    def hold(m):
        code.append(m[1]);return f'\x00{len(code)-1}\x00'
    text=re.sub(r'`+([^`]+)`+',hold,text)
    text=LINK.sub(lambda m:m[1],text)
    text=re.sub(r'(?m)^\s*>\s?', '',text)
    text=re.sub(r'(?m)^\s*(?:[-+*]|\d+[.)])\s+', '',text)
    text=re.sub(r'(\*\*|__|~~)(.*?)\1',r'\2',text,flags=re.S)
    text=re.sub(r'(?<!\w)(\*|_)(.*?)\1',r'\2',text,flags=re.S)
    text=re.sub(r'\x00(\d+)\x00',lambda m:code[int(m[1])],text)
    return html.unescape(text)

def norm(text):
    # Preserve punctuation/operators: dropping minus signs changes scientific claims.
    return re.sub(r'\s+','',unicodedata.normalize('NFC',text))

def table_rows(text):
    rows=[]
    for line in text.splitlines():
        cells=[c.strip().replace(r'\|','|') for c in re.split(r'(?<!\\)\|',line.strip().strip('|'))]
        if all(re.fullmatch(r':?-{3,}:?',c) for c in cells):continue
        rows.append([norm(plain(c)) for c in cells])
    return rows

def blocks(source):
    lines=source.splitlines();out=[];i=0;section='intro';section_count=0
    def heading(line):
        m=re.match(r'^ {0,3}#{1,6}\s+(.+?)(?:\s+#+)?$',line)
        if m:return m[1]
        # Supplied blog export uses a trailing # instead of Markdown ATX headings.
        if re.fullmatch(r'[^#\n]+#',line.strip()):return line.strip()[:-1]
    def table_at(n):
        return n+1<len(lines) and '|' in lines[n] and bool(re.fullmatch(r'\s*\|?\s*:?-{3,}:?\s*(?:\|\s*:?-{3,}:?\s*)+\|?\s*',lines[n+1]))
    def add(kind,raw,start,**extra):
        end=extra.pop('end_line',start+len(raw.splitlines()))
        out.append(dict(id=f'b{len(out)+1:04}',kind=kind,raw=raw,line=start+1,end_line=end,section=section,**extra))
    while i<len(lines):
        line=lines[i]
        if not line.strip():i+=1;continue
        if i==0 and line.strip()=='---':
            i+=1
            while i<len(lines) and lines[i].strip()!='---':i+=1
            if i==len(lines):raise ValueError('C1: 采集头未关闭')
            i+=1;continue
        if re.match(r'\s*<(?:script|style|table|img|iframe|div)\b',line,re.I) or re.match(r'^\s*\[[^]]+\]:',line):
            raise ValueError(f'原文 L{i+1}：暂不支持 HTML 块/引用式链接；请先显式转换为受支持 Markdown，不能忽略')
        if line.startswith('    ') or line.startswith('\t'):
            raise ValueError(f'原文 L{i+1}：请将缩进代码显式转换为 fenced code，避免与正文混淆')
        h=heading(line)
        if h:
            section_count+=1;section=f's{section_count}';add('heading',h,i);i+=1;continue
        fence=re.match(r'^ {0,3}(`{3,}|~{3,})(.*)$',line)
        if fence:
            start=i;mark=fence[1];lang=fence[2].strip() or 'text';i+=1;body=[]
            while i<len(lines) and not re.fullmatch(r' {0,3}'+re.escape(mark[0])+r'{'+str(len(mark))+r',}\s*',lines[i]):body.append(lines[i]);i+=1
            if i==len(lines):raise ValueError(f'原文 L{start+1}：代码围栏未关闭')
            add('code','\n'.join(body),start,language=lang,end_line=i+1);i+=1;continue
        if table_at(i):
            start=i;body=[line,lines[i+1]];i+=2
            while i<len(lines) and '|' in lines[i] and lines[i].strip():body.append(lines[i]);i+=1
            add('table','\n'.join(body),start);continue
        if line.strip()=='$$':
            start=i;i+=1;body=[]
            while i<len(lines) and lines[i].strip()!='$$':body.append(lines[i]);i+=1
            if i==len(lines):raise ValueError(f'原文 L{start+1}：公式未关闭')
            add('math','\n'.join(body),start,end_line=i+1);i+=1;continue
        if re.fullmatch(r'\s*(?:-{3,}|\*{3,}|_{3,})\s*',line):i+=1;continue
        start=i;body=[line];i+=1
        while i<len(lines) and lines[i].strip() and not heading(lines[i]) and not table_at(i) and not LIST_ITEM.match(lines[i]) and not re.match(r'^\s*(`{3,}|~{3,}|\$\$)',lines[i]):
            body.append(lines[i]);i+=1
        raw='\n'.join(body);pos=0
        if '![' in IMAGE.sub('',raw):
            raise ValueError(f'原文 L{start+1}：不支持的图片语法；请使用 ![alt](url)')
        # Inline images remain independent assets, including multiple images per paragraph.
        for image in IMAGE.finditer(raw):
            if raw[pos:image.start()].strip():add('paragraph',raw[pos:image.start()].strip(),start+raw[:pos].count('\n'))
            add('image',image.group(),start+raw[:image.start()].count('\n'),url=image[2].strip('<>'),alt=image[1]);pos=image.end()
        if raw[pos:].strip():add('list' if LIST_ITEM.match(raw[pos:]) else 'quote' if raw[pos:].lstrip().startswith('>') else 'paragraph',raw[pos:].strip(),start+raw[:pos].count('\n'))
    return out

def is_labeled_original_table(node):
    # A label/provenance is necessary; coverage and cell equality grant exemption.
    cap=next(node.all(lambda n:n.tag=='caption'),None)
    return bool(cap and cap.text().strip().startswith('原表') and any(n.has('source-anchor') and n.text().strip() and any(a.tag=='a' and a.attrs.get('href') for a in n.all()) for n in (node.parent if node.tag=='table' and node.parent and node.parent.has('table') else node).all()))

def verified_original_tables(root,expected,coverage):
    known={b['id']:b for b in expected};verified=set()
    for asset in (coverage or {}).get('assets',[]):
        block=known.get(asset.get('block'))
        if asset.get('kind')!='table' or not block or block['kind']!='table':continue
        for owner in root.all(lambda n:asset['id'] in n.attrs.get('data-asset','').split()):
            table=owner if owner.tag=='table' else next(owner.all(lambda n:n.tag=='table'),None)
            if table is None or hidden(table) or any(hidden(c) for c in table.all(lambda n:n.tag in {'th','td'})) or not is_labeled_original_table(table):continue
            rows=[[norm(c.text()) for c in row.children if isinstance(c,Node) and c.tag in {'th','td'}] for row in table.all(lambda n:n.tag=='tr')]
            if rows==table_rows(block['raw']):verified.add(table)
    return verified

MISREAD=re.compile(r'不能写成|不能当成|这是作者的|不是说')
# 2026-11-23: editorial/collection notes. Keep existing MISREAD terms; add page-method phrasing.
# Prefer distinctive meta wording so ordinary teaching (author '不要改成 X') is less likely to match alone in titles.
EDITORIAL=re.compile(r'不能写成|不能当成|这是作者的|不是说|机器转写|按口述|不改写成|本页不把|本页没有|未经(?:播放)?核对|没有播放核对|不改成')

def has_provenance(node):
    # The source line must be visible and link back to the original.
    for scope in [node,*list(lineage(node))[:2]]:
        for n in scope.all(lambda e:e.has('source-anchor')):
            if not hidden(n) and n.text().strip() and any(a.tag=='a' and a.attrs.get('href') for a in n.all()):return True
    return False

def verified_original_examples(root,expected,coverage):
    """Registered verbatim originals (code assets, prose example assets) skip the 60-char copy rule.
    Returns (nodes, errors, warnings). Only the exact original node is skipped, never its explanation."""
    known={b['id']:b for b in expected};nodes=set();errors=[];warnings=[]
    for asset in (coverage or {}).get('assets',[]):
        kind=asset.get('kind');aid=asset.get('id')
        if kind not in {'code','example'}:continue
        owners=list(root.all(lambda n:aid in n.attrs.get('data-asset','').split()))
        if kind=='code':
            block=known.get(asset.get('block'))
            if not block or block['kind']!='code':continue
            raw=block['raw'];partial=False
            if asset.get('file'):continue  # external file code is checked by A1, not exempt here
            if asset.get('lines'):
                lo,hi=asset['lines'];full=raw.splitlines();partial=(lo,hi)!=(1,len(full));raw='\n'.join(full[lo-1:hi])
            targets=[c for o in owners for c in ([o] if o.tag=='code' else o.all(lambda n:n.tag=='code'))]
            match=lambda t:t.text().replace('\r\n','\n').removesuffix('\n')==raw.replace('\r\n','\n').removesuffix('\n')
        else:
            ids=asset.get('blocks') or ([asset['block']] if asset.get('block') else [])
            bl=[known.get(i) for i in ids]
            if not bl or any(b is None for b in bl):errors.append(f'A1-EXAMPLE: 示例资产 {aid} 的 blocks 不存在');continue
            raw=''.join(norm(plain(b['raw'])) for b in bl);partial=False
            # Prose examples need an explicit 原示例 label, like 原表, so ordinary paragraphs cannot claim the exemption.
            labeled=[o for o in owners if any(c.tag in {'figcaption','caption'} and c.text().strip().startswith('原示例') for c in o.all())]
            targets=[t for o in labeled for t in ([o] if o.has('example-text') else o.all(lambda n:n.has('example-text')))]
            match=lambda t:norm(t.text())==raw
        ok=[t for t in targets if not hidden(t) and match(t) and has_provenance(t)]
        if not ok:
            if owners:warnings.append(f'WARN COPY-ORIGINAL: 资产 {aid} 未通过逐字/可见/出处核对，按普通照抄计算')
            continue
        if partial:
            reason=asset.get('partial_reason')
            if not (isinstance(reason,str) and reason.strip()):
                errors.append(f'A1-PARTIAL: 代码资产 {aid} 只登记了第 {asset["lines"][0]}-{asset["lines"][1]} 行，缺 partial_reason，不豁免照抄');continue
            warnings.append(f'WARN COPY-PARTIAL: 代码资产 {aid} 只展示第 {asset["lines"][0]}-{asset["lines"][1]} 行（理由：{reason.strip()}）；核对删掉的行是否包含必要步骤')
        nodes.update(ok)
    return nodes,errors,warnings

def visible(node,skip_tables=None,exclude_collapsed=False,keep_hidden=False):
    if exclude_collapsed and node.tag=='details':return ''
    if (not keep_hidden and hidden(node)) or node.tag in {'head','script','style','cite'} or node.has('source-anchor') or node.has('src'):return ''
    if skip_tables and node in skip_tables:return ''
    return ''.join(c if isinstance(c,str) else visible(c,skip_tables,exclude_collapsed,keep_hidden) for c in node.children)

def public_text(root,skip_tables=None,keep_hidden=False):
    # Include text rendered from JSON; HTMLParser alone cannot see quiz/sim words.
    root=lesson_root(root)
    pieces=[visible(root,skip_tables,keep_hidden=keep_hidden)]
    for node in [root,*root.all()]:
        if not keep_hidden and hidden(node.parent if node.tag=='script' else node):continue
        pieces.extend(json_text(node))
    return '\n'.join(pieces)

def json_text(node):
    def strings(value):
        if isinstance(value,str):return [value]
        if isinstance(value,list):return [s for item in value for s in strings(item)]
        if isinstance(value,dict):return [s for item in value.values() for s in strings(item)]
        return []
    raw=[];out=[]
    if node.tag=='script' and node.attrs.get('type')=='application/json':raw.append(node.text())
    raw.extend(node.attrs[k] for k in ('data-flow','data-sim','data-quiz','data-checkpoint','data-bars') if k in node.attrs)
    for value in raw:
        try:out.extend(strings(json.loads(value)))
        except ValueError:pass
    return out

def lesson_root(root):
    return next(root.all(lambda n:n.tag=='main' and n.has('deck')),root) if not root.tag else root

def quote_node(node):
    return node.tag in {'blockquote','q'} or node.has('quote') or 'data-quote' in node.attrs

def public_quotes(root,source=None,expected=None,denominator=None,report=None):
    errors=[];total=0
    raw=re.sub(r'\s+','',plain(source)) if source is not None else None
    for q in root.all(quote_node):
        if any(quote_node(a) for a in lineage(q)):continue
        prose=visible(q,keep_hidden=True)
        text=re.sub(r'\s+','',prose)
        exempted=exempt_positions(prose,expected or [])
        total+=len(text)-len(exempted)
        if len(text)>60:errors.append(f'QUOTE-LENGTH L{q.line}: 公开引用 {len(text)} 字 >60：{text[:24]}')
        if raw is not None and text not in raw:errors.append(f'QUOTE-EXACT L{q.line}: 公开引用不是原文逐字：{text[:60]}')
        if not any(n.tag=='cite' and n.text().strip() for n in q.all()):errors.append(f'QUOTE-CITE L{q.line}: 公开引用缺 cite')
    denominator=len(norm(public_text(root))) if denominator is None else denominator
    limit=min(600,int(denominator*.15))
    if report is not None:report.append(f"公开引文：累计 {total} 字 / 限额 {limit} 字，精度正文 {denominator} 字")
    if total>limit:errors.append(f'公开引用总量 {total} >额度 {limit}（正文15%，最多600字）')
    if any(n.has('source-block') for n in root.all()):errors.append('公开页不得包含精读 source-block')
    return errors

def inside_limit_callout(n):
    for a in (n,*lineage(n)):
        if a.has('callout') and a.has('limit'):return True
    return False

def inside_collection_notes(n):
    for a in (n,*lineage(n)):
        if a.has('collection-notes'):return True
    return False

COLLECTION=re.compile(r'机器转写|未经(?:播放)?核对|没有播放核对|本页没有另核|按口述保留')
LIST_SPLIT=re.compile(r'(?:、|/|，|,)\s*|\s*(?:与|以及|及|和)\s*')
NAME_TOKEN=re.compile(r'[A-Za-z][A-Za-z0-9.+-]*(?:[ \-][A-Za-z][A-Za-z0-9.+-]*)*')
COMPARE=re.compile(r'比(?P<x>.+?)更(?P<y>[\u4e00-\u9fffA-Za-z]{1,12})')
HEADING_SUFFIX=re.compile(r'(?:｜.*|（作者.*）|原文梳理与 Codex 解析|与 Codex 解析)$')

def compact_text(s):
    return re.sub(r'\s+','',s or '')

def proper_name_lists(text,min_len=3):
    """Return lists of 3+ proper-name tokens joined by Chinese/English list separators."""
    found=[]
    if not text:return found
    for m in NAME_TOKEN.finditer(text):
        pass
    # Walk the text, collecting runs of names separated only by list punctuation.
    idx=0
    while idx<len(text):
        m=NAME_TOKEN.match(text,idx)
        if not m:
            idx+=1
            continue
        run=[m.group(0)]
        end=m.end()
        while True:
            sep=LIST_SPLIT.match(text,end)
            if not sep:break
            nxt=NAME_TOKEN.match(text,sep.end())
            if not nxt:break
            run.append(nxt.group(0))
            end=nxt.end()
        if len(run)>=min_len:
            # normalize spacing inside tokens
            found.append(tuple(re.sub(r'\s+',' ',t).strip() for t in run))
        idx=end if end>idx else idx+1
    # unique
    return list(dict.fromkeys(found))

def normalize_name_list(items):
    items=list(items)
    # 「及 ACP 协议」这类后缀不算清单里的产品名
    if items and re.fullmatch(r'[A-Z]{2,4}', items[-1]):
        items=items[:-1]
    return tuple(items)

def check_list_reversals(source,root):
    """ERROR when a 3+ item proper-name list appears fully reversed in the page."""
    errors=[];report=[]
    src_lists={normalize_name_list(x) for x in proper_name_lists(source)}
    src_lists={x for x in src_lists if len(x)>=3}
    page=' '.join(visible(n,exclude_collapsed=True) for n in root.all(lambda e:e.tag in {'p','li','h1','h2','h3','td','th'} or e.attrs.get('data-points')) if not hidden(n))
    page_lists={normalize_name_list(x) for x in proper_name_lists(page)}
    page_lists={x for x in page_lists if len(x)>=3}
    seen=set()
    for src in sorted(src_lists,key=len,reverse=True):
        rev=tuple(reversed(src))
        if rev==src or rev in src_lists:continue
        if rev in page_lists and src not in seen and rev not in seen:
            seen.add(src);seen.add(rev)
            errors.append('LIST-REVERSED: 原文清单「'+'、'.join(src)+'」在讲解里被写成整组倒序「'+'、'.join(rev)+'」')
    return errors,report


def check_compare_objects(source,root):
    """ERROR when the source says 比 X 更 Y but the page keeps 更 Y and drops X."""
    errors=[];report=[]
    page=' '.join(visible(n,exclude_collapsed=True) for n in root.all(lambda e:(e.attrs.get('data-points') or e.tag in {'p','li','h1','h2','h3'}) and not hidden(e) and not any(a.has('extra') or a.has('collection-notes') for a in [e,*lineage(e)])))
    for m in COMPARE.finditer(source):
        x=m.group('x').strip().strip('「」《》""\'')
        y=m.group('y').strip()
        if not x or not y or len(x)>40:continue
        # Page uses the comparative adjective/verb without the object.
        if re.search(r'更'+re.escape(y),page) and compact_text(x) not in compact_text(page):
            errors.append(f'COMPARE-OBJECT: 原文「比{x}更{y}」，讲解里只留下「更{y}」，比较对象「{x}」丢失')
    return errors,report

def visible_title_nodes(root):
    return [n for n in root.all(lambda e:e.tag in {'h1','h2'}) if not hidden(n)]

def heading_text(n):
    return re.sub(r'\s+',' ',visible(n,exclude_collapsed=True)).strip()

def check_heading_registration(root,source,coverage):
    """Each visible h1/h2 must register a verbatim source sentence when coverage is present."""
    errors=[];report=[]
    heads=visible_title_nodes(root)
    if coverage is None:
        return errors,report
    registered=coverage.get('headings')
    if not isinstance(registered,list):
        errors.append('HEADING-SOURCE: 缺 coverage.headings，每个可见 h1/h2 必须登记对应原句')
        return errors,report
    source_c=compact_text(source)
    unused=list(registered)
    for n in heads:
        text=heading_text(n)
        core=HEADING_SUFFIX.sub('',text).strip('｜| ')
        match=None
        for i,item in enumerate(unused):
            if not isinstance(item,dict):continue
            tag=(item.get('tag') or '').lower()
            if tag and tag!=n.tag:continue
            item_text=re.sub(r'\s+',' ',str(item.get('text') or '')).strip()
            if item_text and item_text not in text and text not in item_text and core not in item_text:
                continue
            match=item;unused.pop(i);break
        if match is None:
            errors.append(f'HEADING-SOURCE L{n.line}: {n.tag}「{text}」未在 coverage.headings 登记对应原句')
            continue
        sent=str(match.get('source_sentence') or '').strip()
        if not sent:
            errors.append(f'HEADING-SOURCE L{n.line}: {n.tag}「{text}」登记了条目但缺少 source_sentence')
        elif compact_text(sent) not in source_c:
            errors.append(f'HEADING-SOURCE L{n.line}: {n.tag}「{text}」的 source_sentence 不在原文里')
    return errors,report

def check_collection_placement(root):
    """WARN when collection-process sentences appear outside .collection-notes and .extra."""
    errors=[];report=[];seen=set()
    nodes=list(root.all(lambda e:e.attrs.get('data-points') or e.tag in {'h1','h2','h3','p','li'} or (e.has('callout') and e.has('limit'))))
    for n in nodes:
        if any(a.has('extra') or a.has('collection-notes') for a in [n,*lineage(n)]) or hidden(n):continue
        if n.has('callout') and n.has('limit') and any(c.attrs.get('data-points') or c.tag in {'p','li','h2'} for c in n.all()):continue
        own=visible(n,exclude_collapsed=True)
        for inner in n.all(lambda e:e is not n and (e.has('extra') or e.has('collection-notes'))):own=own.replace(visible(inner,exclude_collapsed=True),'')
        hit=COLLECTION.search(own)
        if not hit:continue
        key=(n.line,hit[0],own[:80])
        if key in seen:continue
        seen.add(key)
        if n.tag=='h2' or inside_limit_callout(n):
            continue  # already an ERROR from check_editorial_notes
        report.append(f'WARN COLLECTION-NOTE L{n.line}: 采集说明「{hit[0]}」应放到固定分区 aside.collection-notes，不要写在讲解里')
    return errors,report

def check_editorial_notes(root):
    """Flag editorial/collection notes. h2 and callout.limit are ERROR (2026-11-23); other teaching spots stay WARN."""
    errors=[];report=[];seen=set()
    nodes=list(root.all(lambda e:e.attrs.get('data-points') or e.tag in {'h1','h2','h3'} or (e.has('callout') and e.has('limit'))))
    for n in nodes:
        if any(a.has('extra') or a.has('collection-notes') for a in [n,*lineage(n)]) or hidden(n):continue
        # Prefer child points/paragraphs inside a limit box so reported lines stay specific.
        if n.has('callout') and n.has('limit') and any(c.attrs.get('data-points') or c.tag in {'p','li','h2'} for c in n.all()):continue
        own=visible(n,exclude_collapsed=True)
        for inner in n.all(lambda e:e is not n and e.has('extra')):own=own.replace(visible(inner,exclude_collapsed=True),'')
        hit=EDITORIAL.search(own)
        if not hit:continue
        key=(n.line,hit[0],own[:80])
        if key in seen:continue
        seen.add(key)
        if n.tag=='h2' or inside_limit_callout(n):
            loc='标题 h2' if n.tag=='h2' else '作者的限定 callout.limit'
            errors.append(f'EDITORIAL-NOTE L{n.line}: {loc}里出现「{hit[0]}」：编辑说明/采集说明不得进入 h2 或 callout.limit，应放到采集说明分区或补充框 .extra')
        else:
            report.append(f'WARN MISREAD-NOTE L{n.line}: {"标题" if n.tag in {"h1","h2","h3"} else "讲解"}里出现「{hit[0]}」：防误读提醒放进补充框 .extra，正文和标题只写作者主张')
    return errors,report


def check(source,lesson,source_path=None,lesson_path=None,coverage=None,*,precision_html=None):
    expected=blocks(source);root=Document(lesson).root;close='mode: close-reading' in lesson.split('\n',1)[0]
    errors=[];report=[]
    if close:
        actual=list(root.all(lambda n:n.has('source-block')))
        ids=[n.attrs.get('data-source-id') for n in actual]
        for ident,count in Counter(ids).items():
            if count>1:errors.append(f'原文块重复：{ident}')
        known={b['id'] for b in expected}
        for ident in ids:
            if ident not in known:errors.append(f'未知原文块：{ident}')
        expected_order=[b['id'] for b in expected if b['id'] in ids]
        if [i for i in ids if i in known]!=expected_order:errors.append('原文块顺序与原文不同')
        by_id={n.attrs.get('data-source-id'):n for n in actual}
        for block in expected:
            label=f"{block['id']} {block['kind']} 原文 L{block['line']} {plain(block['raw'])[:28]}"
            n=by_id.get(block['id'])
            if n is None:errors.append('缺失 '+label);continue
            if n.attrs.get('data-kind')!=block['kind']:errors.append('类型不符 '+label)
            anchor=next(n.all(lambda e:e.has('source-anchor') and e.attrs.get('data-source-section')==block['section']),None)
            if anchor is None or hidden(anchor) or not any(e.tag=='a' and e.attrs.get('href') and visible(e).strip() for e in anchor.all()):errors.append('缺可见小节出处 source-anchor '+label)
            text=next(n.all(lambda e:e.has('source-text')),None)
            if text is None:errors.append('缺 source-text '+label);continue
            # Do not allow hidden/deleted blocks to count as visible originals.
            ancestors=[];parent=text
            while parent.parent:ancestors.append(parent);parent=parent.parent
            if any('hidden' in a.attrs or a.attrs.get('aria-hidden')=='true' or 'style' in a.attrs or a.tag in {'template','script','style'} for a in ancestors):errors.append('原文块不可见或含内联样式 '+label)
            kind=block['kind'];matches=False
            if kind=='image':
                imgs=list(text.all(lambda e:e.tag=='img'))
                matches=len(imgs)==1 and image_matches(imgs[0].attrs.get('src',''),block['url'],source_path,lesson_path) and imgs[0].attrs.get('alt','')==block['alt']
                if len(imgs)==1 and not imgs[0].attrs.get('src','').startswith('data:image/'):errors.append('A3: 精读图必须 data URI '+label)
            elif kind=='code':
                codes=list(text.all(lambda e:e.tag=='code'))
                matches=len(codes)==1 and codes[0].attrs.get('data-language')==block['language'] and codes[0].text().replace('\r\n','\n').removesuffix('\n')==block['raw']
            elif kind=='table':
                rows=[[norm(c.text()) for c in row.children if isinstance(c,Node) and c.tag in {'th','td'}] for row in text.all(lambda e:e.tag=='tr')]
                matches=rows==table_rows(block['raw'])
            elif kind=='math':matches=text.attrs.get('data-tex',text.text())==block['raw']
            else:matches=norm(text.text())==norm(plain(block['raw']))
            if not matches:errors.append('内容不符 '+label)
            if kind not in {'code','image','math'}:
                links=[m[2].strip('<>') for m in LINK.finditer(block['raw'])]
                actual_links=[a.attrs.get('href') for a in text.all(lambda e:e.tag=='a') if not any(p.has('source-anchor') for p in lineage(a))]
                if links!=actual_links:errors.append('原文链接不符 '+label)
            say=next(root.all(lambda e:(e.has('say') or e.has('step')) and block['id'] in e.attrs.get('data-explains','').split()),None)
            if say is None or not any(e.tag=='p' and visible(e).strip() for e in say.all()):errors.append('缺对应讲解 '+label)
            elif hidden(say):errors.append('讲解不可见 '+label)
        report.append(f'逐块检查：原文 {len(expected)} 块 / 页面 {len(actual)} 块')
    else:
        root=lesson_root(root)
        verified=verified_original_tables(root,expected,coverage)
        for table in root.all(lambda n:n.tag=='table' and is_labeled_original_table(n)):
            if table not in verified:errors.append(f'A1: 原表未通过 coverage 资产及逐格核对 L{table.line}')
        originals,oe,ow=verified_original_examples(root,expected,coverage);errors+=oe;report+=ow
        if originals:report.append(f'原代码/原示例豁免：{len(originals)} 处已登记、逐字、带出处，不计连续照抄和累计额度')
        verified=verified|originals
        precision=lesson_root(Document(precision_html).root) if precision_html is not None else root
        denominator=None
        if precision_html is not None:
            pverified=verified_original_tables(precision,expected,coverage)|verified_original_examples(precision,expected,coverage)[0]
            denominator=len(norm(visible(precision,skip_tables=pverified)))
        errors.extend(public_quotes(root,source,expected,denominator,report if precision_html is not None else None))
        # Match rendered prose/code, including unmarked copies split across HTML tags.
        raw=''.join(norm(b['raw'] if b['kind'] in {'code','math'} else plain(b['raw'])) for b in expected if b['kind']!='image')
        prose=public_text(root,skip_tables=verified,keep_hidden=True);page=norm(prose)
        matches=SequenceMatcher(None,raw,page,autojunk=False).get_matching_blocks()
        longest=max((m.size for m in matches),default=0)
        # Union of page positions in source-matching 12-character windows counts
        # repeated excerpts too (SequenceMatcher uses each source position once).
        windows={raw[i:i+12] for i in range(max(0,len(raw)-11))}
        copied_positions=set()
        for i in range(max(0,len(page)-11)):
            if page[i:i+12] in windows:copied_positions.update(range(i,i+12))
        gross=len(copied_positions)
        exempted=copied_positions & copy_exempt_positions(root,expected,coverage,verified)
        copied=gross-len(exempted)
        if longest>60:errors.append(f'公开页连续照抄 {longest} 字 >60（包括未标为引用的文字）')
        limit=min(600,int((denominator if denominator is not None else len(norm(public_text(root,skip_tables=verified))))*.15))
        if copied>limit:errors.append(f'公开页原文匹配总量 {copied} >额度 {limit}（长度≥12的匹配累计）')
        cards=list(root.all(lambda e:e.has('card') or e.has('sec')))
        for b in expected:
            if b['kind']!='heading':continue
            found=any(c.attrs.get('data-source-section')==b['section'] or any((n.has('src') and norm(b['raw']) in norm(n.text())) or n.attrs.get('data-source-section')==b['section'] for n in c.all()) for c in cards)
            report.append(f'[{"x" if found else " "}] {b["section"]} L{b["line"]} {b["raw"]}')
            if not found:errors.append(f'公开页关键要点缺来源映射：{b["section"]} L{b["line"]} {b["raw"]}')
        errors.extend(hidden_copies(root,raw,expected))
        report.append(f'公开照抄：最长 {longest} 字；累计 {copied} / {limit} 字（豁免前 {gross}；专名/名词列表/限定短语/required 豁免 {gross-copied}）')
        # Report exactly the deducted positions, coalescing adjacent characters.
        spans=[];last=-2
        for i in sorted(exempted):
            if i!=last+1:spans.append('')
            spans[-1]+=page[i];last=i
        report.append('照抄豁免子串（去空白，子串:次数）：'+json.dumps(dict(sorted(Counter(spans).items())),ensure_ascii=False))
        e,r=check_length(expected,precision,coverage or {},originals if precision is root else verified_original_examples(precision,expected,coverage)[0]);errors+=e;report+=r
        if precision_html is not None:
            from dual_view import project
            dense=Document(project(lesson,"dense")).root
            _,r=check_length(expected,dense,coverage or {});report+=["高密度 "+line for line in r]
        # 2026-11-09: anti-misreading notes belong in .extra, not in point text or headings.
        # 2026-11-23: the same notes in h2 or callout.limit are ERROR (blocking), not only WARN.
        e,r=check_editorial_notes(root);errors+=e;report+=r
        e,r=check_collection_placement(root);errors+=e;report+=r
        e,r=check_list_reversals(source,root);errors+=e;report+=r
        e,r=check_compare_objects(source,root);errors+=e;report+=r
        e,r=check_heading_registration(root,source,coverage);errors+=e;report+=r
        report.append('小节映射只证明来源覆盖；关键要点、因果、限定需按 EXPRESSION.md 人工核对。')
    return errors,report


def hidden(n):
    while n:
        style=n.attrs.get('style','').replace(' ','').lower()
        if 'hidden' in n.attrs or n.attrs.get('aria-hidden')=='true' or n.tag in {'template','script','style'} or any(v in style for v in ['display:none','visibility:hidden','opacity:0','font-size:0']):return True
        n=n.parent
    return False

def image_matches(actual,expected,source_path=None,lesson_path=None):
    if actual==expected and not (source_path and lesson_path):return True
    if not source_path:return False
    path=Path(source_path).parent/expected
    if not path.is_file():return False
    if actual.startswith('data:image/'):
        try:return base64.b64decode(actual.split(',',1)[1],validate=True)==path.read_bytes()
        except (ValueError,IndexError):return False
    if lesson_path:
        target=Path(lesson_path).parent/actual
        return target.is_file() and target.read_bytes()==path.read_bytes()
    return False

def hidden_copies(root,raw,expected=None):
    errors=[];windows={raw[i:i+12] for i in range(max(0,len(raw)-11))};copied=0
    for n in root.all():
        texts=[]
        if n.has('source-anchor') or n.has('src') or n.tag in {'cite','template'}:texts.append(n.text())
        for k,v in n.attrs.items():
            if k in {'data-flow','data-sim','data-quiz','data-checkpoint','data-bars'}:continue
            if v and not k in {'src','href','id','class'} and not v.startswith('data:image/'):texts.append(v)
        for text in texts:
            t=norm(text);matches=SequenceMatcher(None,raw,t,autojunk=False).get_matching_blocks()
            if max((m.size for m in matches),default=0)>60:errors.append('PUBLIC-HIDDEN: 属性/来源标签/隐藏数据夹带长原文')
            if text not in ([n.text()] if n.has('source-anchor') or n.has('src') or n.tag=='cite' else []):copied+=len({j for i in range(max(0,len(t)-11)) if t[i:i+12] in windows for j in range(i,i+12)}-exempt_positions(text,expected or []))
    if copied>600:errors.append(f'PUBLIC-HIDDEN: 附加数据原文匹配 {copied} >600')
    return list(dict.fromkeys(errors))

def capture_check(source):
    errors=[];warnings=[];lines=source.splitlines();head='\n'.join(lines[:15]);url=r'https?://[^\s)<>]+'
    if not re.search(r'(?:作者|author)\s*[:：]\s*\S+',head,re.I) or not re.search(r'(?:日期|date)\s*[:：]\s*\S+',head,re.I) or not re.search(r'(?:URL|来源|原文)\s*[:：].*https?://',head,re.I):errors.append('C1: 采集头缺 作者/日期/URL')
    paragraphs=[p for p in re.split(r'\n\s*\n',source) if p.strip()];headings=[x for x in lines if re.match(r'^#{1,6}\s',x)]
    if len(paragraphs)>30 and len(headings)<3:warnings.append('C4: 长文超过 30 段但标题少于 3 个')
    inrefs=False;run=[];fenced=False
    for i,line in enumerate(lines,1):
        t=line.strip()
        if t.startswith(('```','~~~')):fenced=not fenced
        if fenced:continue
        if re.match(r'^#{1,6}\s',t):inrefs=bool(re.search('参考|附录|References',t,re.I))
        if t and not re.match(r'[#>|!\-]',t) and not re.search('[。！？.!?]$',t) and not t.endswith(('：',':')) and len(t)<=70 and re.search(r'(?:^图\s*\d|截图|示意图|主线：|处理量：|流程图|监控图)',t):warnings.append(f'C2 L{i}: 疑似孤立图注')
        isshort=bool(t and len(t)<90 and '|' not in t and not re.search(r'[。！？；，：:,;.!?]|https?://',t) and not t.startswith(('#','-','!','>')))
        if isshort:run.append((i,t))
        else:
            if len(run)>=3 and max(len(x[1]) for x in run)<=min(len(x[1]) for x in run)*5:warnings.append(f'C3 L{run[0][0]}: 疑似压平表格，连续 {len(run)} 短行')
            run=[]
        if inrefs and (t.startswith('- ') or '——' in t) and not t.startswith('#') and not re.search(url,t):warnings.append(f'C5 L{i}: 参考资料缺 URL'+('（MISSING）' if 'MISSING' in t else ''))
    if len(run)>=3:warnings.append(f'C3 L{run[0][0]}: 疑似压平表格')
    if '](MISSING)' in source:warnings.append('C2: 图片/链接 MISSING，尚未恢复')
    return errors,list(dict.fromkeys(warnings))

UNITS=r'个百分点|百分點|小时|小時|分钟|分鐘|(?:tokens?|bytes?|KB|MB|GB|TB|ms|[kmbx])(?![a-z])|%|亿|億|万|萬|天|年|月|日|次|个|個|张|張|台|核|倍|行|秒|周|分'
NUMBER=re.compile(r'(?<![\d.A-Za-z_])(?P<value>\d+(?:,\d{3})*(?:\.\d+)?)(?:\s*(?P<unit>'+UNITS+r'))?(?!\d|\.\d)',re.I)
TERM=re.compile(r'(?<![A-Za-z0-9_./@^-])[A-Za-z][A-Za-z0-9_./@^+\-]*[A-Za-z0-9_+]?(?![A-Za-z0-9_])')
QUALIFIER_GROUPS=(
    ('往往','通常','常常','多半','一般','经常','时常','常会','常要'), ('必须','务必','一定要','必須'),
    ('可能','也许','或许','可能会','也許'), ('大约','约为','约','左右','大約','約為','約'),
    ('至少','不低于','不少于'), ('最多','至多','不超过','不超過'),
    ('理论上','理論上'), ('假设','假設'), ('看似','看起来'),
    *((word,) for word in ('容易','大多','只能','只有','仅','不一定','未必','似乎',
                          '几乎','前提','不敢轻易','轻易','尚未')),
)
QUALIFIER_GROUP={word:group for group in QUALIFIER_GROUPS for word in group}
QUALIFIERS=re.compile('|'.join(re.escape(w) for w in sorted(QUALIFIER_GROUP,key=len,reverse=True)))
WEAK_QUALIFIERS=re.compile(r'超过|超過|以上|以下(?!\s*(?:几|幾|各|这|這|[一二三四五六七八九十\d]+)?\s*(?:点|點|项|項|内容|內容|步骤|步驟|方面))|有时|有時|忽略|无视|無視')
EN_QUALIFIERS={
    'usually':('通常','往往','一般'), 'often':('往往','通常','常常'),
    'typically':('通常','一般','往往'), 'must':('必须','务必','一定要'),
    'only':('只有','只能','仅'), 'might':('可能','也许','或许'),
    'may':('可能','也许','或许'), 'likely':('可能','多半','很可能'),
    'almost':('几乎',), 'at least':('至少','不少于','不低于'),
    'at most':('最多','至多','不超过'), 'roughly':('约','大约','左右'),
    'about':('约','大约','左右'),
}
EN_QUALIFIER_RE=re.compile(r'\b(?:'+'|'.join(EN_QUALIFIERS)+r')\b',re.I)
TERM_STOP=set('The And So But We OK That Which This It If What Now Yeah Right Models Yes They You For Here One Because In Does Any Let There Then Do Again Sorry Are Or How Like All At Another Say No Basically These Those Is Was Were Can Could Would Should Have Has Had As To A An Also Well Just When Where Why More Most Some With From On Of Not Remember INAUDIBLE CROSSTALK LAUGHTER MUSIC APPLAUSE SILENCE'.lower().split())

def qualifier_matches(text):
    for m in QUALIFIERS.finditer(text):
        if m[0] in {'约','約'} and (not re.match(r'\s*[\d零〇一二两兩三四五六七八九十百千万萬]',text[m.end():]) or (m.start() and text[m.start()-1] in '节節预預签簽合条條公制契违違履')):continue
        if m[0]=='左右' and not re.search(r'[\d零〇一二两兩三四五六七八九十百千万萬](?:\s*(?:'+UNITS+r'))?\s*$',text[:m.start()]):continue
        # A negated necessity/possibility is not an equivalent positive qualifier.
        if m.start() and text[m.start()-1] in '不未' and m[0] not in {'不一定','不超过','不超過','不敢轻易'}:continue
        yield m

def check_qualifiers(raw,text,point,same_language=True):
    errors=[];report=[];pid=point['id'];original=source_text(raw)
    omitted=Counter()
    for q in point.get('qualifier_omit',[]):
        if not isinstance(q,dict) or not isinstance(q.get('word'),str) or not isinstance(q.get('reason'),str) or not q['reason'].strip():continue
        count=q.get('count',1)
        if type(count) is int and count>0:omitted[q['word']]+=count
    remaining_omits=omitted.copy()
    actual=Counter(QUALIFIER_GROUP[m[0]] for m in qualifier_matches(text))
    cross=not same_language
    missing=[]
    groups={}
    for m in qualifier_matches(original):
        groups.setdefault(QUALIFIER_GROUP[m[0]],[]).append(m)
    for group,matches in groups.items():
        omit_count=sum(remaining_omits[word] for word in group)
        needed=max(0,len(matches)-omit_count)
        available=actual[group]
        actual[group]=max(0,available-needed)
        if available>=needed:continue
        if cross:missing.extend(m[0] for m in matches)
        else:
            positions='；'.join(f'位置 {m.start()+1}：{original[max(0,m.start()-10):m.end()+14]}' for m in matches)
            message=f'P5-QUAL: {pid} {group[0]}组 原文 {len(matches)} 处（{positions}），讲解只有 {available} 处'
            if omit_count:message+=f'，已登记省略 {omit_count} 处'
            errors.append(message)
    if cross:
        for m in EN_QUALIFIER_RE.finditer(original):
            word=m[0].lower()
            if word=='about' and not re.match(r'\s+\d',original[m.end():]):continue
            if remaining_omits[word]:
                remaining_omits[word]-=1;continue
            group=next((QUALIFIER_GROUP[w] for w in EN_QUALIFIERS[word] if w in QUALIFIER_GROUP and actual[QUALIFIER_GROUP[w]]),None)
            if group:actual[group]-=1
            else:missing.append(word)
        if missing:report.append(f'WARN P5-QUAL: {pid} 跨语种待核对限定：'+ '、'.join(dict.fromkeys(missing)))
    strong_spans=[m.span() for m in qualifier_matches(original)]
    weak={m[0] for m in WEAK_QUALIFIERS.finditer(original) if not any(start<=m.start()<end for start,end in strong_spans)}
    lost=weak-{m[0] for m in WEAK_QUALIFIERS.finditer(text)}-set(omitted)
    if lost:report.append(f'WARN P5-QUALIFIER: {pid} 待核对弱限定：'+ '、'.join(sorted(lost)))
    return errors,report

def source_text(raw):
    text=re.sub(r'https?://[^\s)<>]+','',plain(raw))
    return re.sub(r'(?m)^\s*\[\d{1,3}:\d{2}(?::\d{2})?\]\s*','',text)

def terms_in(raw):
    text=source_text(raw);terms=set()
    for m in TERM.finditer(text):
        t=m[0].rstrip('.')
        if len(t)>=2 and t.lower() not in TERM_STOP and not t.endswith('--') and (t[0].isupper() or re.search(r'[A-Z0-9_./@^+\-]',t)):terms.add(t)
    terms.update(m[1] for m in re.finditer(r'`([^`\n]+)`',raw) if re.fullmatch(r'[A-Za-z][A-Za-z0-9_./@^+\-]*',m[1]))
    return {t for t in terms if t.lower() not in TERM_STOP and not t.endswith('--')}

def inline_lists(raw):
    """Short enumeration items between sentence/clause boundaries; no NLP guessing."""
    text=re.sub(r'[（(]([^（）()]*)[）)]',lambda m:m[0] if '、' in m[1] else '',source_text(raw)).replace('\n',' ')
    out=[]
    for clause in re.split(r'[。！？；，：:（）()"“”]|——|→',text):
        if '、' not in clause:continue
        items=[x.strip() for x in clause.split('、')]
        if len(items)==2 and any(re.search(r'但|哪里|哪裡|什么|什麼|能不能|会不会|會不會|以后|以後|而|只有|给|給',x) for x in items):continue
        for i,item in enumerate(items):
            stripped=re.sub(r'^(以及|只有|还有|或者|而|但|和|及|或)','',item).strip()
            if len(norm(stripped))>=2:items[i]=stripped
        if all(x and len(norm(x))<=24 for x in items):out.extend(items)
    return out

def list_items(block):
    if block['kind']=='list':return [plain(block['raw']).strip()]
    if block['kind'] not in {'image','code','math','table','heading'}:return inline_lists(block['raw'])
    return []

def exempt_positions(text,expected,extra_terms=()):
    """Return normalized positions; test Latin word boundaries before removing spaces."""
    terms=set(extra_terms)
    for b in expected:
        if b['kind'] in {'image','code','math'}:continue
        terms.update(terms_in(b['raw']))
        # Noun-phrase heuristic: at most 8 characters and no predicate/verb markers.
        for item in inline_lists(b['raw']):
            if len(norm(item))<=8 and not re.search(r'提升|下降|增加|减少|減少|明显|明顯|大幅|能|不|只|是|有|把|被|必须|必須|需要|可以|应该|應該|每|都|删|刪|改|写|寫|算|得到|成为|成為|先|再|后|後|超过|超過|这|這|那|会|會|让|讓|你|我|他|它|的|在|为|為|[=<>"「」“”]',item):terms.add(item)
    text=unicodedata.normalize('NFC',text);positions=set()
    for term in terms:
        t=norm(term)
        if not t:continue
        pattern=(r'(?<![A-Za-z0-9_])' if re.match(r'[A-Za-z0-9_]',t[0]) else '')
        pattern+=r'\s*'.join(re.escape(c) for c in t)
        if re.match(r'[A-Za-z0-9_]',t[-1]):pattern+=r'(?![A-Za-z0-9_])'
        for match in re.finditer(pattern,text):
            start=len(norm(text[:match.start()]));positions.update(range(start,start+len(t)))
    # Enumeration separators are free only between exempt atoms.
    positions.update(i for i,c in enumerate(norm(text)) if c=='、' and i-1 in positions and i+1 in positions)
    return positions

def point_exempt_terms(node,expected,coverage):
    """Only the mapped point's source phrases can earn the new copy exemption."""
    pids={pid for n in [node,*lineage(node)] for pid in n.attrs.get('data-points','').split()}
    known={b['id']:b for b in expected};terms=set()
    for p in (coverage or {}).get('points',[]):
        if p['id'] not in pids:continue
        raw='\n'.join(source_text(known[b]['raw']) for b in p.get('blocks',[]) if b in known)
        for term in p.get('required',[]):
            short=len(norm(term))<=8 if re.search(r'[\u3400-\u9fff]',term) else 1<=len(re.findall(r'[A-Za-z]+(?:[-_][A-Za-z]+)*',term))<=3
            if short and valid_required(term,raw,True):terms.add(term)
        for m in qualifier_matches(raw):
            terms.add(m[0])
            tail=re.match(r'[\u3400-\u9fff]{2,6}',raw[m.end():])
            if tail:
                terms.update(m[0]+tail[0][:n] for n in range(2,len(tail[0])+1))
    return terms

def copy_exempt_positions(root,expected,coverage,skip_tables=None):
    prose=public_text(root,skip_tables=skip_tables,keep_hidden=True)
    positions=exempt_positions(prose,expected);offset=0
    def walk(n):
        nonlocal offset
        if n.tag in {'head','script','style','cite'} or n.has('src') or n.has('source-anchor') or (skip_tables and n in skip_tables):return
        start=offset
        for child in n.children:
            if isinstance(child,str):offset+=len(norm(child))
            else:walk(child)
        if n is root or n.attrs.get('data-points'):
            local=exempt_positions(visible(n,skip_tables,keep_hidden=True),[],point_exempt_terms(n,expected,coverage))
            positions.update(start+i for i in local)
    walk(root)
    return positions

def valid_required(term,raw,same_language):
    if re.search(r'[\u3400-\u9fff]',term):
        return len(re.findall(r'[\u3400-\u9fff]',term))>=2 and (not same_language or term in raw)
    return bool(re.search(r'(?<![A-Za-z0-9_])'+re.escape(term)+r'(?![A-Za-z0-9_])',raw))

def language_length(text):
    text=re.sub(r'https?://\S+','',text)
    han=len(re.findall(r'[\u3400-\u9fff]',text));words=len(re.findall(r'[A-Za-z]+(?:[-_][A-Za-z]+)*',text))
    return ('zh' if han>words else 'en',han+words)

EXTRA_RATIO=.15
EXTRA_CHARS=800
EXPANSION_RATIO=1.5
EXPANSION_CHARS=1000
GUIDE_RATIO=.6

def length_parts(root,originals=()):
    """Partition visible public text once; headings and provenance are not prose."""
    parts={'core':[],'extra':[],'aux':[]};sections={}
    aux_classes={'hero','toc','tldr','argmap','quiz','checkpoint','sim','flow','flow-box','kicker','how','figcap'}
    def walk(n,bucket='extra',section='intro'):
        if n.tag in {'head','style','cite','h1','h2','h3','h4','h5','h6'} or (n.has('src') and not n.has('extra')) or n.has('source-anchor'):return
        if hidden(n.parent if n.tag=='script' else n):return
        if n.has('sec') or n.has('card'):section=n.attrs.get('data-source-section',n.attrs.get('id','intro'))
        chain=[n,*lineage(n)]
        # Verified verbatim originals are material, not teaching prose.
        if any(a in originals for a in chain):bucket='aux'
        elif any(a.has('extra') for a in chain):bucket='extra'
        elif any(a.tag in {'nav','figcaption','caption','button','header'} or aux_classes.intersection(a.attrs.get('class','').split()) for a in chain):bucket='aux'
        elif any(a.attrs.get('data-points') for a in chain):bucket='core'
        def add(text,kind):
            parts[kind].append(text)
            if kind=='core':sections.setdefault(section,[]).append(text)
        # Same JSON extraction as public_text(), always charged to teaching aids.
        for text in json_text(n):add(text,'aux')
        if n.tag=='script':return
        for child in n.children:
            if isinstance(child,str):add(child,bucket)
            else:walk(child,bucket,section)
    walk(lesson_root(root))
    return {k:''.join(v) for k,v in parts.items()},{k:len(norm(''.join(v))) for k,v in sections.items()}

def check_length(expected,root,coverage,originals=()):
    errors=[];report=[]
    # Both sides exclude headings; source Markdown formatting is removed.
    source_parts={}
    for b in expected:
        if b['kind'] in {'heading','image'}:continue
        text=(' '.join(c for row in table_rows(b['raw']) for c in row) if b['kind']=='table' else
              b['raw'] if b['kind'] in {'code','math'} else source_text(b['raw']))
        source_parts.setdefault(b['section'],[]).append(text)
    original='\n'.join(t for values in source_parts.values() for t in values)
    parts,sections=length_parts(root,originals);size=len(norm(original));core=len(norm(parts['core']));extra=len(norm(parts['extra']));aux=len(norm(parts['aux']))
    cross=language_length(original)[0]!=language_length(public_text(root))[0]
    ratio=f'{core/size:.2f}' if size else '不可比'
    report.append(f'LENGTH: 原文 {size}｜讲解 {core}（{ratio} 倍'+('，跨语种不作判断' if cross else '')+f'）｜补充 {extra}｜导航图注小测 {aux}')
    reason=coverage.get('length_reason');explained=isinstance(reason,str) and bool(reason.strip())
    course=any(re.search(r'(?m)^\s*\[\d{1,3}:\d{2}(?::\d{2})?\]|讲者口述',b['raw']) for b in expected)
    mode=coverage.get('mode','full' if cross or course else 'guide')
    if mode not in {'guide','full'}:errors.append('LENGTH-MODE: mode 只能是 guide 或 full')
    label=re.search(r'导读约\s*\d+\s*分钟|全文讲解约\s*\d+\s*分钟',visible(lesson_root(root)))
    if label and mode=='full' and label[0].startswith('导读'):report.append(f'WARN LABEL-MODE: mode=full（全文讲解）页面却写「{label[0]}」；改成「全文讲解约 N 分钟」')
    if label and mode=='guide' and label[0].startswith('全文讲解'):report.append(f'WARN LABEL-MODE: mode=guide（导读）页面却写「{label[0]}」；改成「导读约 N 分钟」')
    if extra>core*EXTRA_RATIO or extra>EXTRA_CHARS:
        message=f'LENGTH-EXTRA: 补充 {extra} 字超过讲解的 {EXTRA_RATIO:.0%} 或 {EXTRA_CHARS} 字；需 length_reason 说明用途'
        if explained:report.append('NOTE '+message+'；已登记理由：'+reason.strip())
        else:errors.append(message)
    if cross:
        report.append('WARN LENGTH: 跨语种长度不设比值门槛；人工核对扩写与补充，不为缩短删信息')
    elif size:
        if core>size*EXPANSION_RATIO and core-size>EXPANSION_CHARS:
            growth=sorted(((key,count-len(norm(''.join(source_parts.get(key,[]))))) for key,count in sections.items()),key=lambda x:x[1],reverse=True)[:3]
            message=f'LENGTH-EXPAND: 讲解超过原文 {EXPANSION_RATIO} 倍且净增 >{EXPANSION_CHARS} 字；扩写最多小节 '+ '、'.join(f'{s}（{delta:+}）' for s,delta in growth)+'；需 length_reason'
            if explained:report.append('NOTE '+message+'；已登记理由：'+reason.strip())
            else:errors.append(message)
        if mode=='guide' and core>size*GUIDE_RATIO:
            report.append(('NOTE' if explained else 'WARN')+f' LENGTH-GUIDE: 导读讲解 {core/size:.2f} 倍 >{GUIDE_RATIO}；保留要点、数字、限定，全文看精读版'+('；理由：'+reason.strip() if explained else ''))
    return errors,report

CN_DIGITS=dict(zip('零〇一二两兩三四五六七八九',[0,0,1,2,2,2,3,4,5,6,7,8,9]))
def numeric_key(value):
    if re.fullmatch(r'[\d,.]+',value):return float(value.replace(',',''))
    total=part=digit=0
    for char in value:
        if char in CN_DIGITS:digit=CN_DIGITS[char]
        elif char in '十百千':part+=(digit or 1)*{'十':10,'百':100,'千':1000}[char];digit=0
        else:total+=(part+digit)*{'万':10000,'萬':10000,'亿':100000000,'億':100000000}[char];part=digit=0
    return total+part+digit

RELATIONS={'不超过':'<=','不超過':'<=','至多':'<=','最多':'<=','不大于':'<=','不多于':'<=','以下':'<=',
           '超过':'>','超過':'>','大于':'>','多于':'>','以上':'>=','至少':'>=','不低于':'>=','不少于':'>=',
           '不到':'<','少于':'<','小于':'<'}
COMPARISON_VALUE=r'(?:\d+(?:,\d{3})*(?:\.\d+)?|[零〇一二两兩三四五六七八九十百千万萬亿億]+)'
# Bare Chinese quantities need a left boundary; an explicit unit permits 改两次以上.
POST_VALUE=r'(?:\d+(?:,\d{3})*(?:\.\d+)?|(?<![\w])[零〇一二两兩三四五六七八九十百千万萬亿億]+|(?<![零〇一二两兩三四五六七八九十百千万萬亿億])[零〇一二两兩三四五六七八九十百千万萬亿億]+(?=\s*(?:'+UNITS+r')))'
COMPARISON=re.compile(r'(?P<pre>'+ '|'.join(sorted((x for x in RELATIONS if x not in {'以上','以下'}),key=len,reverse=True))+r')\s*(?P<n>'+COMPARISON_VALUE+r')\s*(?P<u>'+UNITS+r')?|(?P<n2>'+POST_VALUE+r')\s*(?P<u2>'+UNITS+r')?\s*(?P<post>以上|以下)',re.I)

def comparisons(raw):
    out={}
    for m in COMPARISON.finditer(source_text(raw)):
        key=(numeric_key(m['n'] or m['n2']),m['u'] or m['u2'] or '')
        out.setdefault(key,{}).setdefault(RELATIONS[m['pre'] or m['post']],m[0])
    return out

def compare_claims(raw,text,pid,other_raw='',point_texts=()):
    original=comparisons(raw);actual=comparisons(text);others=comparisons(other_raw);errors=[]
    for key,claims in original.items():
        own_kept=any(claims.keys() & comparisons(part).get(key,{}).keys() for part in (point_texts or [text]))
        for op,phrase in actual.get(key,{}).items():
            # Peers' comparisons are harmless only while this point's own relation remains.
            if op not in claims and (op not in others.get(key,{}) or not own_kept):errors.append(f'P6-COMPARE: {pid} 原文「{" / ".join(claims.values())}」→讲解「{phrase}」比较边界改变')
    return errors

def numbers_in(expected):
    out=[]
    for b in expected:
        if b['kind'] in {'code','math','image'}:continue
        text=source_text(b['raw'])
        for m in NUMBER.finditer(text):out.append({'id':f'n{len(out)+1:04}', 'block':b['id'],'value':m['value'],'unit':m['unit'] or '', 'source':m[0]})
    return out

def check_coverage(source_path,lesson_path,coverage,*,lesson_html=None,omitted_points=frozenset()):
    source_path=Path(source_path);lesson_path=Path(lesson_path);source=source_path.read_text();lesson=lesson_path.read_text() if lesson_html is None else lesson_html;root=lesson_root(Document(lesson).root);expected=blocks(source);known={b['id']:b for b in expected};close='mode: close-reading' in lesson.split('\n',1)[0];errors=[];report=[]
    e,r=check_heading_registration(root,source,coverage);errors+=e;report+=r
    if coverage.get('source_sha256')!=hashlib.sha256(source.encode()).hexdigest():errors.append('P1: coverage 的原文版本不匹配')
    points=coverage.get('points',[]);pids=[p.get('id') for p in points]
    if len(set(pids))!=len(pids):errors.append('P1: point id 重复')
    legacy_deck=any(n.has('card') for n in root.all()) and not any(n.has('sec') or n.has('pair-source') for n in root.all())
    assigned=set();by_point={p['id']:p for p in points};refs={};empty_required=[]
    article='\n'.join(source_text(b['raw']) for b in expected if b['kind'] not in {'heading','image','code','math'})
    explanation='\n'.join(visible(n) for n in root.all(lambda n:n.attrs.get('data-points')))
    same_language=language_length(article)[0]==language_length(explanation)[0]
    term_omits=set()
    for entry in coverage.get('terms_omit',[]):
        if not entry.get('term') or not entry.get('reason','').strip() or entry.get('point') not in by_point:errors.append('P4-OMIT: terms_omit 必须有 term/point/reason')
        else:term_omits.add((entry['point'],norm(entry['term'])))
    for n in root.all():
        if n.attrs.get('data-points') and not legacy_deck:
            allowed=n.tag in {'p','li','figure','table'} or any(n.has(c) for c in ('stat','story','callout')) or (n.has('step') and any(a.has('pair-notes') for a in lineage(n)))
            if n.tag in {'section','header'} or n.has('section-head') or not allowed:
                errors.append(f'P2: data-points 必须挂在具体讲解元素，不能挂在 {n.tag} / {n.attrs.get("class", "")} L{n.line}')
                continue
        for pid in n.attrs.get('data-points','').split():
            if pid not in by_point:errors.append('P2: 未知要点 '+pid)
            refs.setdefault(pid,[]).append(n)
    for p in points:
        ids=p.get('blocks',[])
        if not ids or any(b not in known for b in ids):errors.append('P1: 要点来源块无效 '+str(p.get('id')))
        assigned.update(ids)
        summary=p.get('summary','')
        if not isinstance(summary,str) or p.get('kind') not in {'view','evidence','number','limit','example','attribution'} or not isinstance(p.get('lines'),list) or len(p['lines'])!=2 or not all(type(x) is int and x>0 for x in p['lines']) or p['lines'][0]>p['lines'][1]:errors.append('P1: 要点缺类型/原文行号或摘要格式无效 '+p['id'])
        valid=[known[b] for b in ids if b in known]
        if valid:
            bounds=[min(b['line'] for b in valid),max(b['end_line'] for b in valid)]
            if p.get('lines')!=bounds:errors.append(f'P1-LINES: {p["id"]} lines={p.get("lines")} 与 blocks 真实范围 {bounds} 不符')
        if isinstance(summary,str) and summary:
            longest=max((SequenceMatcher(None,norm(summary),norm(plain(known[b]['raw'])),autojunk=False).find_longest_match().size for b in ids if b in known),default=0)
            if longest>40:report.append(f'WARN P1-SUMMARY: {p["id"]} 摘要与原文块最长公共子串 {longest} 字 >40，请用自己的话或留空')
        if p['id'] in omitted_points:continue
        targets=refs.get(p['id'],[])
        meaningful=[n for n in targets if not hidden(n) and len(norm(visible(n)))>=12]
        if not legacy_deck:
            declared=p.get('target',[])
            if not isinstance(declared,list) or not declared or any(not isinstance(t,str) or not t for t in declared):errors.append('P2: 要点 target 必须列出实际讲解元素 id '+p['id'])
            else:
                present={n.attrs.get('id') for n in meaningful}
                for ident in declared:
                    if ident not in present:errors.append('P2: 缺实际讲解元素 '+p['id']+' #'+ident)
                for n in meaningful:
                    if n.attrs.get('id') not in declared:errors.append(f'P2-TARGET: {p["id"]} 讲解 L{n.line} #{n.attrs.get("id", "(无 id)")} 未登记 target')
        if not close and not meaningful:errors.append('P2: 缺实际讲解 '+p['id'])
        texts=[visible(n) for n in meaningful];text='\n'.join(texts);normalized_text=norm(text)
        if not close:
            raw='\n'.join(b['raw'] for b in valid if b['kind'] not in {'image','code','math'})
            original=source_text(raw)
            required=p.get('required',[])
            if not isinstance(required,list) or any(not isinstance(t,str) or not t.strip() for t in required):errors.append('P4: required 必须是非空字符串数组 '+p['id']);required=[]
            for term in required:
                if norm(term) not in normalized_text:errors.append('P4: '+p['id']+' 讲解可见正文缺必保项 '+term)
                if not valid_required(term,original,same_language):report.append(f'WARN P4-FRAG: {p["id"]} required「{term}」不是原文完整词/短语；中文至少 2 字，同语种须原样出现，英文须有词边界')
            candidates=set().union(*(terms_in(b['raw']) for b in valid if b['kind'] not in {'image','code','math'}))
            bold={plain(m[1]) for b in valid for m in re.finditer(r'\*\*(.+?)\*\*',b['raw'],re.S)}
            none_reason=p.get('required_none_reason')
            if (candidates or bold) and not required and not (isinstance(none_reason,str) and none_reason.strip()):empty_required.append(p['id'])
            missing_terms=[term for term in sorted(candidates) if norm(term) not in normalized_text and not any(norm(term) in norm(q) for q in required) and (p['id'],norm(term)) not in term_omits]
            if missing_terms:report.append(f'WARN P4-TERM: {p["id"]} 有 {len(missing_terms)} 个专名候选不在讲解/required/terms_omit 里：'+ '、'.join(missing_terms))
            for term in sorted(bold):
                if not any(norm(term)==norm(q) for q in required):report.append(f'WARN P4-BOLD: {p["id"]} 加粗句 required 候选「{term}」未确认')
            expanded_text='\n'.join(visible(n,exclude_collapsed=True) for n in meaningful if not any(a.tag=='details' for a in lineage(n)))
            e,r=check_qualifiers(raw,expanded_text,p,same_language);errors+=e;report+=r
            for n,element_text in zip(meaningful,texts):
                other_raw='\n'.join(known[bid]['raw'] for pid in n.attrs.get('data-points','').split() if pid!=p['id'] for bid in by_point.get(pid,{}).get('blocks',[]) if bid in known and known[bid]['kind'] not in {'image','code','math'})
                errors.extend(compare_claims(raw,element_text,p['id'],other_raw,texts))
            all_items=[x for b in valid for x in list_items(b)]
            for b in valid:
                for item in list_items(b):
                    anchor=any(len(norm(q))>=2 and norm(q) in norm(item) and sum(norm(q) in norm(x) for x in all_items)==1 for q in required)
                    # Markdown labels shorter than four normalized characters use the full item.
                    label=norm(item.split('：',1)[0]) if b['kind']=='list' else ''
                    body=label if len(label)>=4 else norm(item);width=min(4,len(body))
                    located=any(body[i:i+width] in normalized_text for i in range(len(body)-width+1))
                    if not anchor and not located:errors.append(f'P2-LIST: {p["id"]} {b["id"]} L{b["line"]} 列表项无 required 锚定词或该要点可见落点「{item}」')
            if p.get('kind')=='limit':
                if not required:report.append('WARN P5-EMPTY: kind=limit 但 required 为空 '+p['id'])
                expanded=[norm(visible(n,exclude_collapsed=True)) for n in meaningful if n.tag!='details' and not any(a.tag=='details' for a in lineage(n))]
                if not any(len(t)>=12 and all(norm(q) in t for q in p.get('required',[])) for t in expanded):errors.append('P5: 限定仅在折叠或不可见 '+p['id'])
    for skip in coverage.get('skip',[]):
        if not skip.get('reason','').strip() or skip.get('block') not in known:errors.append('P1: skip 缺原因或来源无效')
        else:assigned.add(skip['block'])
    missing=set(known)-assigned
    if missing:errors.append('P1: 原文块未归属 '+','.join(sorted(missing)))
    if empty_required:errors.append(f'P4-EMPTY: {len(empty_required)}/{len(points)} 要点有自动候选但 required 为空且无 required_none_reason：'+','.join(empty_required))
    for conflict in coverage.get('source_conflicts',[]):
        if not isinstance(conflict,dict) or conflict.get('point') not in by_point or any(not isinstance(conflict.get(k),str) or not conflict[k].strip() for k in ('transcript','other','basis')):
            errors.append('P6-CONFLICT: source_conflicts 必须有有效 point 和非空 transcript/other/basis');continue
        if close or conflict['point'] in omitted_points:continue
        pid=conflict['point'];basis=re.sub(r'^论文\s*','',conflict['basis'].strip())
        # The source name precedes a section marker, slash, or URL; a bare URL
        # cannot serve as a human-readable attribution.
        name=re.split(r'\s*(?:§|/|https?://)',basis,maxsplit=1)[0].strip()
        text='\n'.join(visible(n) for n in refs.get(pid,[]) if not hidden(n))
        if not (len(name)>=2 and name not in {'论文','口述','字幕','原文','http:','https:'} and name in text):errors.append(f'P6-CONFLICT: {pid} 讲解未标来源名「{name}」，只写「论文」不够，不能把另一来源的说法当口述')
    gaps={g.get('section'):g for g in coverage.get('gaps',[])}
    for section,gap in gaps.items():
        if section not in {b['section'] for b in expected} or not gap.get('reason','').strip():errors.append(f'P1-GAP: gaps 缺有效 section/reason：{section}')
    for b in expected:
        if b['kind']!='heading':continue
        rest=[x for x in expected if x['section']==b['section'] and x['kind']!='heading']
        # A title, an ellipsis, or a short caption with a URL cannot support detail.
        thin=not rest or (all(x['kind']=='paragraph' for x in rest) and len(norm(''.join(re.sub(r'[.…•]','',source_text(x['raw'])) for x in rest)))<=20)
        if thin and b['section'] not in gaps:report.append(f'WARN SOURCE-GAP: {b["id"]} {b["section"]} L{b["line"]} 缺源：仅标题/短题注或链接，需 gaps 说明原图/字幕承接')
    for n in root.all(lambda n:n.tag in {'p','li'}):
        if n.tag=='li' and any(c.tag=='p' for c in n.all()):continue
        chain=[n,*lineage(n)]
        if hidden(n) or any(a.attrs.get('data-points') or a.has('extra') or a.has('src') or a.has('source-anchor') or a.tag in {'cite','figcaption','caption','nav','header'} for a in chain):continue
        if visible(n).strip():report.append(f'WARN ADDITION: L{n.line} #{n.attrs.get("id","(无 id)")} 正文未挂 data-points 且未标 .extra：{visible(n).strip()[:100]}')
    nums=numbers_in(expected);nm={n.get('id'):n for n in coverage.get('numbers',[])}
    for entry in coverage.get('numbers',[]):
        if not entry.get('point') and not entry.get('omit','').strip():report.append(f'WARN P3-POINT: {entry.get("id")} {entry.get("source",entry.get("value"))} 无 point/omit；不做全页匹配，不计作数字保留通过')
    for n in nums:
        entry=nm.get(n['id'])
        if not entry or any(entry.get(k)!=n[k] for k in ('block','value','unit')):errors.append('P3: 数字未登记或来源不符 '+n['id']+' '+n['source']);continue
        if entry.get('omit','').strip():continue
        if close:continue
        pid=entry.get('point')
        if not pid or pid in omitted_points:continue
        if pid not in by_point or n['block'] not in by_point[pid].get('blocks',[]):errors.append('P3: 数字 point 未对应来源块 '+n['id']);continue
        targets=refs.get(pid,[]);text=norm('\n'.join(visible(t) for t in targets if not hidden(t)))
        forms=entry.get('forms') or [n['value']+n['unit']]
        flags=re.I if n['unit'].lower() in {'k','m','b','x'} else 0
        if not any(re.search(r'(?<![\d.])'+re.escape(norm(form))+(r'(?![\d.])' if re.search(r'[0-9]$',form) else ''),text,flags) for form in forms):errors.append('P3: 缺数字/单位 '+n['id']+' '+n['source'])
        if entry.get('forms') and not entry.get('reason','').strip():errors.append('P3: 写法转换缺说明 '+n['id'])
    # Chinese approximations are explicit, reviewable mappings, not guessed conversions.
    for entry in coverage.get('chinese_numbers',[]):
        if not entry.get('reason') or entry.get('source') not in source:errors.append('P3: 中文数字白名单缺来源/说明')
        elif not close and entry.get('point') not in omitted_points and not any(norm(x) in norm(public_text(root)) for x in entry.get('forms',[])):errors.append('P3: 缺中文数字 '+entry['source'])
    # A stat must point at the actual numeric evidence, not another line with a
    # superficially similar caption. Chinese forms use explicit source mappings.
    source_lines=source.splitlines()
    for stat in root.all(lambda n:n.has('stat')):
        span=stat.attrs.get('data-source-lines','')
        if not re.fullmatch(r'\d+(?:-\d+)?',span):errors.append('STAT-SOURCE: 数字卡原文行号无效');continue
        bounds=list(map(int,span.split('-')));lo,hi=bounds[0],bounds[-1]
        if not 1<=lo<=hi<=len(source_lines):errors.append('STAT-SOURCE: 数字卡原文行号越界 '+span);continue
        excerpt='\n'.join(source_lines[lo-1:hi]);label=next(stat.all(lambda n:n.tag=='b'),None)
        values={m['value'].replace(',','') for m in NUMBER.finditer(label.text() if label else '')}
        present={m['value'].replace(',','') for m in NUMBER.finditer(plain(excerpt))}
        for entry in coverage.get('chinese_numbers',[]):
            if entry.get('source') in excerpt and entry.get('reason'):
                for form in entry.get('forms',[]):
                    if norm(form) in norm(label.text() if label else ''):present.update(m['value'].replace(',','') for m in NUMBER.finditer(form))
        if values-present:errors.append('STAT-SOURCE: L'+span+' 不含数字 '+','.join(sorted(values-present)))
    assets=coverage.get('assets',[]);assetids=[a.get('id') for a in assets]
    if len(set(assetids))!=len(assetids):errors.append('A1: asset id 重复')
    covered_assets=set()
    for asset in assets:
        aid=asset['id'];b=known.get(asset.get('block'));kind=asset.get('kind');targets=list(root.all(lambda n:aid in n.attrs.get('data-asset','').split()))
        if b:
            covered_assets.add(b['id'])
            if kind!=b['kind'] and not(kind=='formula' and b['kind']=='math'):errors.append('A1: 资产类型不符 '+aid)
        if kind=='link':continue
        if not targets:errors.append('A1: 缺资产 '+aid);continue
        if not any(not hidden(n) for n in targets):errors.append('A1: 资产不可见 '+aid)
        if asset.get('source_url') and '#' not in asset['source_url'] and not asset.get('anchor_reason'):errors.append('A1: 缺小节锚点且未写原因 '+aid)
        owner=targets[0];actual=[]
        if kind=='image':
            imgs=([owner] if owner.tag=='img' else list(owner.all(lambda n:n.tag=='img')))
            if len(imgs)!=1:errors.append('A1: 图资产需要一张图 '+aid);continue
            image=imgs[0];url=image.attrs.get('src','');path=(source_path.parent/(asset.get('file') or (b or {}).get('url',''))).resolve()
            if hidden(image):errors.append('A1: 图正文不可见 '+aid)
            if not path.is_file():errors.append('A1: 图源文件缺失 '+aid);continue
            raw=path.read_bytes()
            if hashlib.sha256(raw).hexdigest()!=asset.get('sha256'):errors.append('A1: 图资产校验值不符 '+aid)
            if not image_matches(url,asset.get('file') or b['url'],source_path,lesson_path):errors.append('A1: 图像不符/错配 '+aid)
            if image.attrs.get('alt')!=asset.get('alt',(b or {}).get('alt')):errors.append('A1: 图 alt 不符 '+aid)
            if asset.get('thread') and owner.attrs.get('data-thread')!=asset['thread']:errors.append('A1: 帖图归属错配 '+aid)
            if close and not url.startswith('data:image/'):errors.append('A3: 精读图未内嵌 '+aid)
            if asset.get('private'):
                if not coverage.get('public_asset_dirs'):errors.append('A3: 私有图未声明公开目录检查范围 '+aid)
                for directory in coverage.get('public_asset_dirs',[]):
                    folder=(lesson_path.parent/directory).resolve()
                    if folder.exists():
                        for f in folder.rglob('*'):
                            if f.is_file() and hashlib.sha256(f.read_bytes()).hexdigest()==asset.get('sha256'):errors.append('A3: 精读专用图泄漏到公开目录 '+str(f))
        elif kind=='table' and b:
            table=owner if owner.tag=='table' else next(owner.all(lambda n:n.tag=='table'),None)
            if table and (hidden(table) or any(hidden(c) for c in table.all(lambda n:n.tag in {'td','th'}))):errors.append('A1: 原表正文不可见 '+aid)
            rows=[[norm(c.text()) for c in row.children if isinstance(c,Node) and c.tag in {'th','td'}] for row in table.all(lambda n:n.tag=='tr')] if table else []
            if rows!=table_rows(b['raw']):errors.append('A1: 原表行列/单位不符 '+aid)
        elif kind=='code':
            path=(source_path.parent/asset['file']).resolve() if asset.get('file') else None;raw=path.read_text() if path else b['raw'];code=owner if owner.tag=='code' else next(owner.all(lambda n:n.tag=='code'),None)
            if asset.get('lines'):
                lo,hi=asset['lines'];raw='\n'.join(raw.splitlines()[lo-1:hi])
            if code is None or code.text().replace('\r\n','\n')!=raw.replace('\r\n','\n'):errors.append('A1: 代码必须逐字、原缩进 '+aid)
            if path and asset.get('sha256')!=hashlib.sha256(path.read_bytes()).hexdigest():errors.append('A1: 代码源版本不符 '+aid)
        elif kind in {'math','formula'} and b:
            if owner.attrs.get('data-tex')!=b['raw']:errors.append('A1: 公式原串不符 '+aid)
    needed={b['id'] for b in expected if b['kind'] in {'image','table','code','math'}}
    if needed-covered_assets:errors.append('A1: 资产清单漏块 '+','.join(sorted(needed-covered_assets)))
    urls={m[2].strip('<>') for m in LINK.finditer(source)}|set(re.findall(r'https?://[^\s<>"\])]+',source))
    urls={u for u in urls if u!='MISSING'};hrefs={n.attrs.get('href') for n in root.all(lambda n:n.tag=='a')}
    registered_urls={a.get('url') for a in assets if a.get('kind')=='link'}
    for url in sorted(urls):
        if url not in registered_urls:errors.append('A2: 链接未入资产清单 '+url)
        if url not in hrefs:errors.append('A2: 缺 href '+url)
    source_urls={u.split('#',1)[0] for u in urls}
    for n in root.all(lambda n:n.tag=='a' and n.attrs.get('href')):
        url=n.attrs['href'].split('#',1)[0]
        if url and url not in source_urls and not any(a.has('extra') for a in [n,*lineage(n)]):report.append(f'WARN ADDITION-LINK: L{n.line} href 不在原文且未标 .extra：{n.attrs["href"]}')
    report.append(f'覆盖：{len(expected)-len(missing)}/{len(expected)} 原文块；{len(points)} 要点；{len(nums)} 数字；{len(assets)} 资产（含链接）')
    return list(dict.fromkeys(errors)),report

def lineage(n):
    while n.parent:n=n.parent;yield n

def main():
    parser=argparse.ArgumentParser();parser.add_argument('lesson',nargs='?');parser.add_argument('--source');parser.add_argument('--coverage');parser.add_argument('--terms');parser.add_argument('--inventory',action='store_true');parser.add_argument('--capture-check',action='store_true');args=parser.parse_args()
    try:
        if args.capture_check:
            source=Path(args.source or args.lesson).read_text();e,w=capture_check(source)
            for x in w:print('WARN '+x)
            for x in e:print('ERROR '+x)
            print(f'{"FAIL" if e else "PASS"} capture：{len(e)} 错误，{len(w)} 警告');return bool(e)
        if not args.source or not args.lesson:parser.error('需要 lesson --source 原文')
        sp=Path(args.source);lp=Path(args.lesson);source=sp.read_text();lesson=lp.read_text()
        if args.inventory:
            for b in blocks(source):print(f"{b['id']} {b['kind']} {b['section']} L{b['line']} {plain(b['raw'])[:32]}")
            return 0
        cp=Path(args.coverage) if args.coverage else lp.with_name('coverage.json');coverage=json.loads(cp.read_text()) if cp.exists() else None
        from dual_view import enabled,validate
        if enabled(lesson) or re.search(r'<html\b[^>]*data-views="dual"',lesson):
            terms=Path(args.terms) if args.terms else lp.with_name('terms.txt')
            le,w,e,r=validate(lesson,sp,lp,coverage,terms if args.terms or terms.exists() else None)
            e=le+e;r=w+r
        else:
            e,r=check(source,lesson,sp,lp,coverage)
            if coverage is not None:ee,rr=check_coverage(sp,lp,coverage);e+=ee;r+=rr
        for x in r:print(x)
        for x in e:print('ERROR '+x)
        print(f'{"FAIL" if e else "PASS"} fidelity：{len(e)} 错误');return bool(e)
    except (ValueError,OSError,KeyError,TypeError) as e:print('FAIL fidelity:',e);return 1
if __name__=='__main__':raise SystemExit(main())
