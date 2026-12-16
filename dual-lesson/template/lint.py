#!/usr/bin/env python3
"""Offline structural checks. ERROR exits 1; writing suggestions are WARN."""
import argparse,json,math,re
from collections import Counter
from pathlib import Path
from html_document import Document,Node

EMPTY_CAPTIONS=(
    '怎么看：先识别对象与标记，再对照本节的解释和限定。',
    '怎么看：结合上下文理解本图。',
    '怎么看：请结合正文阅读。',
)

def invalid_constant(value):raise ValueError('非标准 JSON 常量：'+value)
def component_data(n,kind):
    scripts=[c for c in n.children if isinstance(c,Node) and c.tag=='script' and c.attrs.get('type')=='application/json']
    if len(scripts)>1:raise ValueError('只允许一个组件 JSON script')
    raw=scripts[0].text() if scripts else n.attrs.get('data-'+kind)
    if raw is None:raise ValueError('缺 application/json 或 data-'+kind)
    return json.loads(raw,parse_constant=invalid_constant)
def parents(n):
    while n.parent:n=n.parent;yield n

def lint(source,terms=None,original=None,coverage=None,built=False):
    from fidelity import public_quotes,verified_original_tables,blocks,visible,norm,lesson_root
    root=Document(source).root
    if built:root=lesson_root(root)
    nodes=list(root.all());cards=[n for n in nodes if n.has('card')];secs=[n for n in nodes if n.tag=='section' and n.has('sec')];close='mode: close-reading' in source.split('\n',1)[0];new=bool(secs or any(n.has('read-pair') for n in nodes));errors=[];warnings=[]
    verified=verified_original_tables(root,blocks(original),coverage) if original else set()
    def err(code,msg,n=None):errors.append(f'{code}'+(f' L{n.line}' if n else '')+': '+msg)
    def req(ok,msg):
        if not ok:raise ValueError(msg)
    def finite(x):return type(x) in (int,float) and math.isfinite(x)
    def flow(d):
        req(isinstance(d,dict),'flow 必须为对象');ns=d['nodes'];es=d['edges'];req(isinstance(ns,list) and ns and isinstance(es,list),'nodes 非空数组 / edges 数组');ids=[];edges=[]
        for n in ns:
            req(isinstance(n,dict),'node 必须为对象');req(isinstance(n['id'],str) and n['id'] and isinstance(n['t'],str) and n['t'],'node 缺 id/t');req(all(finite(n[k]) for k in ('x','y')),'x/y 必须有限');ids.append(n['id'])
            for k in ('w','h'):req(k not in n or finite(n[k]) and n[k]>0,'节点尺寸必须为正数')
            req('s' not in n or isinstance(n['s'],str),'节点 s 必须为文字')
        req(len(ids)==len(set(ids)),'节点 id 重复')
        for e in es:
            req(e['f'] in ids and e['t'] in ids,'箭头端点不存在');key=e['f']+'>'+e['t'];req(key not in edges,'重复边');edges.append(key)
            req('route' not in e or e['route'] in ['top','bottom','left','right'],'route 无效')
            for k in ('bend','lane','oa','ob'):req(k not in e or finite(e[k]),'边 '+k+' 必须有限')
            req('l' not in e or isinstance(e['l'],str),'边 l 必须为文字')
        if len(ns)>5:warnings.append('V2: 流程图节点多于 5，按实际内容判断是否拆分')
        return set(ids),set(edges)
    def refs(d,ids,edges):
        for k,allowed in [('act',ids),('edge',edges)]:req(not d.get(k) or d[k] in allowed,k+' 引用不存在')
    def quiz(data,checkpoint=False):
        if checkpoint and isinstance(data,dict):data=[data]
        req(isinstance(data,list) and data,'小测必须为非空数组')
        if checkpoint:req(len(data)==1,'checkpoint 只能有一题')
        for q in data:
            req(isinstance(q,dict),'题目必须为对象');opts=q['opts'];a=q['a'];back=q['back'];req(isinstance(opts,list) and len(opts)>=2 and all(isinstance(x,str) and x for x in opts),'opts 至少两个文字选项');req(type(a) is int and 0<=a<len(opts),'答案下标越界')
            req(isinstance(q['q'],str) and q['q'] and isinstance(q['why'],str) and q['why'],'q/why 为空或非文字')
            choices=secs if new else cards;target=next((n for n in choices if n.attrs.get('id')=='s'+str(back)),None) if new else (choices[back-1] if type(back) is int and 1<=back<=len(choices) else None)
            req(type(back) is int and target is not None,'back 节/卡不存在');req(not any(n.has('quiz') for n in target.all()),'back 指向小测')
        if not checkpoint:
            if max(Counter(q['a'] for q in data).values())>len(data)/2:warnings.append('QSTYLE: 正确项同一位置超过一半')
            if sum(len(q['opts'][q['a']])>max(len(x) for j,x in enumerate(q['opts']) if j!=q['a']) for q in data)>len(data)/2:warnings.append('QSTYLE: 正确项独占最长超过一半')
    if not cards and not secs:err('STRUCT','没有 section.sec 或 .card')
    for i,c in enumerate(cards,1):
        if not any(n.has('src') and n.text().strip() for n in c.all()):err('STRUCT',f'卡{i} 缺来源',c)
        if not(c.has('full') or c.has('doc')) and not any(n.has('say') for n in c.all()):err('STRUCT',f'卡{i} 缺 .say',c)
    for sec in secs:
        if not sec.attrs.get('id'):err('ID','section.sec 缺导航 id',sec)
    ids=[n.attrs['id'] for n in nodes if n.attrs.get('id')]
    for ident,count in Counter(ids).items():
        if count>1:err('ID',f'重复 id {ident}')
    fig_no=tab_no=0;captions={}
    for n in nodes:
        if n.tag=='script' and n.attrs.get('type')!='application/json':err('SCRIPT','只允许 application/json 数据',n)
        if n.tag=='a' and n.attrs.get('href','').startswith('#'):
            target=n.attrs['href'][1:]
            if target and target not in ids and not (not new and target.isdigit() and 1<=int(target)<=len(cards)):err('ANCHOR','失效锚点 '+target,n)
        if close and n.tag=='img' and not n.attrs.get('src','').startswith('data:image/'):err('A3','精读每张图必须内嵌 data URI',n)
        if n.tag=='img' and not(n.attrs.get('src') and n.attrs.get('alt','').strip()):err('IMG','图片缺 src/alt',n)
        if n.tag=='table' and not any(x.tag=='th' for x in n.all()):err('TABLE','表格缺表头',n)
        if n.has('hero') and not any(x.tag=='a' and re.match(r'https?://',x.attrs.get('href','')) for x in n.all()):err('HERO','题头缺原文 href',n)
        if n.has('callout') and n.has('limit') and any(x.tag=='details' for x in parents(n)):err('P5','限定不能放进折叠',n)
        if n.has('redraw'):
            if '据原文整理' not in n.text() or not re.search(r'原文\s*L\d+',n.text()):err('REDRAW','重绘缺 据原文整理（原文 Lxx）',n)
        origfig=n.tag=='figure' and (n.has('orig') or any(x.tag=='figcaption' and x.text().strip().startswith('原图') for x in n.all()))
        origtable=n.tag=='table' and (n.has('orig') or any(x.tag=='caption' and x.text().strip().startswith('原表') for x in n.all()))
        if n.tag=='figure':
            cap=next(n.all(lambda x:x.tag=='figcaption'),None)
            if cap:
                for phrase in EMPTY_CAPTIONS:
                    if norm(phrase) in norm(visible(cap)):err('CAPTION-EMPTY','已知模板空话：'+phrase,cap)
                how=next(cap.all(lambda x:x.has('how')),None)
                text=norm(visible(how)) if how else norm(re.sub(r'^原图\s*\d+\s*[·:：]?','',visible(cap).strip()))
                if text:captions.setdefault(text,[]).append(f'L{cap.line}')
        if origfig or origtable:
            if origfig:fig_no+=1;label='原图';number=fig_no;tag='figcaption'
            else:tab_no+=1;label='原表';number=tab_no;tag='caption'
            cap=next(n.all(lambda x:x.tag==tag),None)
            if not cap or not re.match(label+r'\s+'+str(number)+r'(?!\d)',cap.text().strip()):err('LABEL',f'{label}必须从 1 连续编号，期待 {label} {number}',n)
            owner=n if origfig else (n.parent if n.parent and n.parent.has('table') else n)
            sources=[x for x in owner.all() if x.has('source-anchor')]
            if not any('出处：' in x.text() and '·' in x.text() and any(y.tag=='a' and re.match(r'https?://',y.attrs.get('href','')) for y in x.all()) for x in sources):err('LABEL',label+'缺 出处：作者 · 小节链接',n)
        if n.tag=='table' and n.has('data'):
            if not any(x.tag=='caption' for x in n.all()):err('TABLE','table.data 缺 caption',n)
            if any(x.tag=='td' and not x.attrs.get('data-label') for x in n.all()):err('TABLE','手机表格 td 缺 data-label',n)
        if n.has('stat') and new and not(n.attrs.get('data-unit') and re.fullmatch(r'\d+(?:-\d+)?',n.attrs.get('data-source-lines',''))):err('STAT','数字卡缺单位或原文行号',n)
        if n.has('story') and new:
            fields={x.attrs.get('data-field') for x in n.all()}
            if not {'event','consequence','prevention'}<=fields:err('STORY','案例缺 event/consequence/prevention',n)
        if n.has('matrix') and not(n.attrs.get('data-x') and n.attrs.get('data-y')):err('MATRIX','坐标图缺两条轴名',n)
        if n.has('formula') and n.tag!='span':
            if not n.attrs.get('data-tex') or not any(x.tag=='math' for x in n.all()) or not any(x.has('symbols') for x in n.all()):err('FORMULA','公式缺 MathML / data-tex / symbols',n)
        if n.has('codewalk'):
            pre=next(n.all(lambda x:x.tag=='pre' and 'data-lines' in x.attrs),None);code=next(pre.all(lambda x:x.tag=='code'),None) if pre else None
            if not code or not code.attrs.get('data-language'):err('CODE','codewalk 缺 pre[data-lines]/code[data-language]',n)
            elif pre:
                first=pre.attrs.get('data-lines') or '1'
                if not re.fullmatch(r'[1-9]\d*',first):err('CODE','data-lines 必须为正整数',pre);continue
                start=int(first);end=start+len(code.text().splitlines())-1
                steps=list(n.all(lambda x:x.has('step')))
                if not steps:err('CODE','codewalk 缺 step',n)
                for step in steps:
                    hl=step.attrs.get('data-hl','')
                    if not re.fullmatch(r'\d+(?:-\d+)?(?:,\d+(?:-\d+)?)*',hl):err('CODE','data-hl 无效',step);continue
                    for r in hl.split(','):
                        nums=list(map(int,r.split('-')));lo=nums[0];hi=nums[-1]
                        if not start<=lo<=hi<=end:err('CODE','高亮行超出源码',step)
        if n.has('stack'):
            rows=list(n.all(lambda x:x.has('row')))
            if not rows or any(not any(x.has('r') and x.text().strip() for x in r.all()) or not any(x.has('t') and x.text().strip() for x in r.all()) for r in rows):err('STACK','消息栈每行必须有角色 .r 和正文 .t',n)
        for kind in ('flow','sim','quiz','checkpoint','bars'):
            if not n.has(kind) and 'data-'+kind not in n.attrs:continue
            try:
                d=component_data(n,kind)
                if kind=='flow':
                    ni,es=flow(d);refs({k:n.attrs.get('data-'+k) for k in ('act','edge')},ni,es)
                    text=''.join(x['t']+x.get('s','') for x in d['nodes']);parent=visible(n.parent);hits=sum(ch in parent for ch in text)
                    if text and hits/len(text)>.6:warnings.append(f'V2 L{n.line}: 流程节点与邻文重合超过 60%')
                elif kind=='sim':
                    ni,es=flow(d['flow']);req('predict' not in d or isinstance(d['predict'],str),'predict 必须为文字');req('note' not in d or isinstance(d['note'],str),'note 必须为文字')
                    alts=d.get('alts',[d['alt']] if 'alt' in d else []);req(isinstance(alts,list),'alts 必须为数组')
                    for branch in [d]+alts:
                        req(isinstance(branch,dict),'分支必须为对象');req(branch is d or isinstance(branch.get('label'),str) and branch['label'],'分支缺 label');req(isinstance(branch['steps'],list) and branch['steps'],'steps 必须为非空数组')
                        for step in branch['steps']:
                            req(isinstance(step,dict),'step 必须为对象');refs(step,ni,es);req(isinstance(step['say'],str) and step['say'],'步骤缺 say')
                            if 'msg' in step:
                                m=step['msg'];req(isinstance(m,dict),'msg 必须为对象');req(m['r'] in ['user','asst','tool','err','sys'],'msg.r 无效');req(isinstance(m['t'],str),'msg.t 必须为文字');req('n' not in m or isinstance(m['n'],str),'msg.n 必须为文字')
                elif kind in ('quiz','checkpoint'):quiz(d,kind=='checkpoint')
                else:
                    req(isinstance(d,dict) and isinstance(d['items'],list) and d['items'],'bars.items 必须为非空数组');units=set();bases=set()
                    for item in d['items']:
                        req(isinstance(item['l'],str),'bars 缺标签');req(item['v'] is None or finite(item['v']) and item['v']>=0,'bars.v 必须非负有限或 null');units.add(item.get('unit',d.get('unit','')));bases.add(item.get('basis',d.get('basis','')))
                    req(len(units)<=1 and len(bases)<=1 or d.get('axis')=='independent','不同单位/口径不能共用数轴')
            except (ValueError,KeyError,TypeError,IndexError,AttributeError) as e:err('DATA-'+kind,str(e),n)
    for text,locations in captions.items():
        if len(locations)>1:warnings.append(f'CAPTION-REPEAT: {len(locations)} 张图图注完全相同（{", ".join(locations)}）：{text}')
    if new:
        order=[]
        for sec in secs:
            label=sec.attrs.get('data-source-section','');m=re.fullmatch(r's(\d+)',label)
            if m:order.append(int(m[1]))
            if len(norm(visible(sec)))>600 and not any(x.tag in ('figure','table','pre','math') or set(x.attrs.get('class','').split()) & {'stat','story','compare','steps','ladder','flow','sim','quiz','codewalk','matrix'} for x in sec.all()):warnings.append(f'V1 L{sec.line}: 正文超过 600 字且没有视觉组件')
        if order!=sorted(order):warnings.append('V3: 章节未按原文顺序排列')
        for n in nodes:
            if n.tag!='p' or any(x in verified or x.has('source-text') for x in parents(n)):continue
            t=norm(visible(n))
            if len(t)>120:warnings.append(f'V4 L{n.line}: 段落 {len(t)} 字 >120')
            elif any(len(x)>40 for x in re.split('[。！？；]',t)):warnings.append(f'V4 L{n.line}: 句子超过 40 字')
    if not close:errors+=public_quotes(root,original,blocks(original) if original else None)
    # Only source-verified original tables skip wording/terminology checks.
    def wording(n):
        if n.tag in ('pre','code','script','style') or n in verified:return ''
        return ''.join(c if isinstance(c,str) else wording(c) for c in n.children)
    text=wording(root)
    if terms:
        for line in Path(terms).read_text().splitlines():
            m=re.match(r'\s*(\S+?)\s*[:：]\s*禁用\s*(.+)',line)
            if m:
                for bad in re.split('[、,，\\s]+',m[2]):
                    if bad and bad in text:warnings.append(f'TERM: 禁用「{bad}」，统一为「{m[1]}」')
    icontext=text+' '.join(c.text() for c in nodes if c.tag=='script' and c.attrs.get('type')=='application/json')
    if re.search('[▶❚✓✗＋－☰]|[\U0001F300-\U0001FAFF]',icontext):err('ICON','页面图标只用 icons.json 的 Lucide')
    return errors,warnings

def main():
    p=argparse.ArgumentParser();p.add_argument('lesson');p.add_argument('terms',nargs='?');p.add_argument('--source');p.add_argument('--coverage');a=p.parse_args()
    cp=Path(a.coverage) if a.coverage else Path(a.lesson).with_name('coverage.json')
    path=Path(a.lesson)
    body=path.read_text()
    coverage=json.loads(cp.read_text()) if cp.exists() else None
    from dual_view import enabled,validate
    if enabled(body):
        terms=Path(a.terms) if a.terms else path.with_name('terms.txt')
        e,w,fe,_=validate(body,a.source,path,coverage,terms if a.terms or terms.exists() else None)
        e+=fe
    else:
        e,w=lint(body,a.terms,Path(a.source).read_text() if a.source else None,coverage)
    for x in w:print('WARN '+x)
    for x in e:print('ERROR '+x)
    print(f'{"FAIL" if e else "PASS"} lint：{len(e)} 错误，{len(w)} 警告');return bool(e)
if __name__=='__main__':raise SystemExit(main())
