#!/usr/bin/env python3
"""Offline, dependency-free builder. Validates before replacing outputs."""
import argparse,html,json,os,re,shutil,sys
from pathlib import Path
from html_document import Document,Node,serialize
from lint import lint
from fidelity import check,check_coverage
from dual_view import enabled,validate
T=Path(__file__).resolve().parent

def choose_layout(body,override=None,style=None):
    if override:return override
    root=Document(body).root
    if 'mode: close-reading' in body.split('\n',1)[0]:
        return 'deck' if any(n.has('card') for n in root.all()) and not any(n.has('pair-source') for n in root.all()) else 'pair'
    if style=='a':return 'article'
    if style=='b':return 'deck'
    if any(n.tag=='section' and n.has('sec') for n in root.all()):return 'article'
    if any(n.has('card') for n in root.all()):return 'deck'
    return 'article'

def ic(name,icons):
    if name not in icons:raise ValueError('icons.json 缺 Lucide 图标：'+name)
    item=icons[name]
    if isinstance(item,dict):item=item.get('body') or item.get('svg')
    if '<svg' in item:
        item=re.sub(r'^.*?<svg[^>]*>','',item,flags=re.S);item=item.rsplit('</svg>',1)[0]
    return '<svg class="i i-'+name+'" width="18" height="18" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">'+item+'</svg>'

def prepare(body,layout,assets):
    root=Document(body).root
    cards=list(root.all(lambda n:n.has('card')))
    if layout!='deck':
        for i,c in enumerate(cards,1):
            c.attrs['class']=' '.join(x for x in c.attrs.get('class','').split() if x not in ('card','full','doc'))+' sec'
            c.attrs.setdefault('id','s'+str(i))
    # Explicit override should also produce a usable deck from article sources.
    elif not cards:
        for c in root.all(lambda n:n.tag=='section' and n.has('sec')):c.attrs['class']+=' card doc'
    if assets=='link':
        for node in list(root.all(lambda n:(n.tag=='figure' and n.has('orig')) or (n.tag=='table' and any(c.tag=='caption' and c.text().strip().startswith('原表') for c in n.all())))):
            cap=next(node.all(lambda n:n.tag in {'figcaption','caption'}),None)
            if cap:
                cap.tag='div';node.tag='div';node.attrs['class']='asset-card callout';node.children=[cap];cap.parent=node
    return serialize(root)

def main():
    p=argparse.ArgumentParser();p.add_argument('lesson');p.add_argument('output');p.add_argument('title',nargs='?',default='学习页');p.add_argument('--source');p.add_argument('--coverage');p.add_argument('--layout',choices=['article','pair','deck']);p.add_argument('--style',choices=['a','b']);p.add_argument('--assets',choices=['embed','link'],default='embed');a=p.parse_args()
    src=Path(a.lesson).resolve();out=Path(a.output).resolve();body=src.read_text();close='mode: close-reading' in body.split('\n',1)[0];layout=choose_layout(body,a.layout,a.style)
    legacy_close=close and layout=='deck' and not any(n.has('pair-source') for n in Document(body).root.all())
    coverage=Path(a.coverage) if a.coverage else src.with_name('coverage.json');data=json.loads(coverage.read_text()) if coverage.exists() else None
    source=Path(a.source).resolve() if a.source else None;original=source.read_text() if source else None
    dual=enabled(body)
    if dual and (layout!='article' or a.assets!='embed'):
        print('ERROR 双视图仅支持公开 article 和默认资产模式');return 1
    terms=src.with_name('terms.txt')
    terms=terms if terms.exists() else None
    if dual:
        errors,warnings,dual_errors,dual_report=validate(body,source,src,data,terms)
    else:
        errors,warnings=lint(body,terms,original,data)
    for w in warnings:print('WARN '+w)
    for e in errors:print('ERROR '+e)
    print(f'{"FAIL" if errors else "PASS"} lint：{len(errors)} 错误，{len(warnings)} 警告')
    if errors:return 1
    if a.source:
        if dual:errors,report=dual_errors,dual_report
        else:errors,report=check(original,body,source_path=source,lesson_path=src,coverage=data)
        if data is not None and not dual:
            e,r=check_coverage(source,src,data);errors+=e;report+=r
        elif data is None and layout!='deck':errors.append('P1: article/pair 缺 coverage.json')
        for line in report:print(line)
        for e in errors:print('ERROR '+e)
        print(f'{"FAIL" if errors else "PASS"} fidelity：{len(errors)} 错误')
        if errors:return 1
    else:
        if layout!='deck':print('ERROR article/pair 必须提供 --source');return 1
        print('WARN 未提供 --source，旧课仅构建，未验证保真')
    if close and a.assets=='link':print('ERROR A3 精读图必须内嵌，不能 --assets link');return 1
    sync=''
    if not close:
        site=next((d for d in [out.parent,*out.parents] if (d/'build.mjs').is_file() and (d/'assets/gh.js').is_file()),None)
        if site:
            rel=os.path.relpath(site,out.parent).replace(os.sep,'/');rel='' if rel=='.' else rel+'/'
            sync=f'<script src="{rel}assets/gh.js" defer></script><script src="{rel}assets/progress.js" defer></script>'
        else:print('WARN 输出不在学习站仓库里，未加 gh.js / progress.js；部署到原站后重建')
    icons=json.loads((T/'icons.json').read_text());used=['menu','play','pause','check','x','zoom-in','zoom-out','copy','chevron-right','book-open','external-link']
    iconmap={n:ic(n,icons) for n in used}
    body=prepare(body,layout,a.assets)
    body=re.sub(r'<i data-icon="([\w-]+)"></i>',lambda m:ic(m[1],icons),body)
    title=html.escape(a.title);page=(T/'_head.html').read_text().replace('{{TITLE}}',title).replace('{{LAYOUT}}',layout)
    page+=(T/'styles.css').read_text()
    if layout=='deck':page+=(T/'deck.css').read_text()
    if legacy_close:page+=(T/'legacy-read.css').read_text()
    if layout=='pair':page+=(T/'read.css').read_text()
    page+=(T/'interaction.css').read_text()
    if dual:
        page=page.replace('data-layout="article"', 'data-layout="article" data-views="dual"',1)
        page+=(T/'dual-view.css').read_text()
    page+='</style></head><body>\n' 
    page+='<header class="top">'+('' if layout=='deck' else '<button class="btn toc-toggle" aria-label="打开目录" aria-expanded="false">'+iconmap['menu']+'</button>')+f'<span class="course">{title}</span><span class="track" role="presentation"><i></i></span><span class="count"></span><button class="btn theme-toggle" aria-label="切换深浅色">深浅色</button></header>'
    if dual:
        page+='<nav class="view-switch" aria-label="讲解视图" hidden><button class="btn" type="button" value="precision">精度</button><button class="btn" type="button" value="dense">高密度</button></nav>'
    page+='<main class="deck">'+body+'</main>'
    if layout=='deck':page+='<nav class="bottom"><button class="btn" id="prev">上一张</button><button class="btn main" id="next">下一张</button></nav>'
    page+='<script>var __H=location.hash;window.lessonIcons='+json.dumps(iconmap,ensure_ascii=False).replace('</','<\\/')+';window.lessonIcon=n=>window.lessonIcons[n]||"";</script>'
    navigation=['legacy-read.js'] if legacy_close else (['read.js'] if layout=='pair' else [])+['nav-deck.js' if layout=='deck' else 'nav-scroll.js']
    if dual:navigation.insert(0,'dual-view.js')
    scripts=navigation+['geometry.js','pair.js','components.js','main.js','finish.js']
    for filename in scripts:page+='<script>'+ (T/filename).read_text()+'</script>'
    page+=sync+'</body></html>'
    if dual:
        e,_,fe,_=validate(page,source,src,data,terms)
        for error in e+fe:print('ERROR 成品 '+error)
        if e or fe:return 1
    # Local public images are copied only if actually present in the public output.
    assets_to_copy=[]
    for img in Document(body).root.all(lambda n:n.tag=='img'):
        path=img.attrs.get('src','')
        if re.match(r'^(?:data:|https?:|/)',path):continue
        origin=(src.parent/path).resolve();dest=(out.parent/path).resolve()
        if not origin.is_file():raise ValueError('图片不存在：'+str(origin))
        if not dest.is_relative_to(out.parent):raise ValueError('输出图片不能逃出页面目录：'+path)
        assets_to_copy.append((origin,dest))
    out.parent.mkdir(parents=True,exist_ok=True)
    for origin,dest in assets_to_copy:
        if origin!=dest:dest.parent.mkdir(parents=True,exist_ok=True);shutil.copy2(origin,dest)
    if close:
        page='<!-- mode: close-reading -->\n'+page
    tmp=out.with_suffix(out.suffix+'.tmp');tmp.write_text(page);tmp.replace(out)
    print(f'built {a.output} · layout={layout} · assets={a.assets}')
    if close:print('注意：精读是待 staticrypt 加密的明文中间产物，不可直接发布。')
    return 0
if __name__=='__main__':
    try:raise SystemExit(main())
    except (ValueError,OSError,KeyError,TypeError) as e:print('ERROR build:',e);raise SystemExit(1)
