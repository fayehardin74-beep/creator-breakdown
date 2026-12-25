#!/usr/bin/env python3
"""Audit a creator study from UTF-8 tables. Python 3.9+. No network, no external packages."""
import argparse, csv, datetime as dt, html, json, math, re, sys, statistics
from collections import Counter, defaultdict
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit, quote, parse_qsl, urlencode

HEADERS={
 '作品.csv':'账号 作品ID 发布时间 链接 分组 置顶 题名 栏目 主问题 时长秒 画幅 封面 开场 收束 声音 可借鉴 限制 复核'.split(),
 '看点.csv':'作品ID 序号 开始秒 结束秒 动作 画面'.split(),
 '证据.csv':'作品ID 时间秒 类型 话意 画面或听感 链接 边界'.split()}
DEMO='纯虚构示例，仅用于核对统计流程。'
def read(path,name):
    with (path/name).open(encoding='utf-8-sig',newline='')as f:
        reader=csv.DictReader(f)
        if reader.fieldnames!=HEADERS[name]:raise ValueError(name+' 表头不匹配，请从空表开始。')
        out=[]
        for n,q in enumerate(reader,2):
            if None in q or any(w is None for w in q.values()):raise ValueError(f'{name} 第 {n} 行列数不对，请检查逗号、换行和引号。')
            q={k:v.strip()for k,v in q.items()}
            if any(q.values()):out.append(q)
        return out
def write(f,fields,rows,clean=False):
    def field(v):
        s=str(v)
        return "'"+s if clean and s.lstrip().startswith(('=','+','-','@','＝','＋','－','＠'))else s
    with f.open('w',encoding='utf-8-sig',newline='')as h:
        w=csv.writer(h);w.writerow(fields)
        for r in rows:w.writerow([field(r.get(k,'')) for k in fields])
def stamp(p,s):
    with p.open('x',encoding='utf8') as f:f.write(s.strip()+'\n')
def init(path,demo=False):
    path.mkdir(parents=True,exist_ok=False)
    data={n:[]for n in HEADERS}
    def add(n,*values):
        if len(values)!=len(HEADERS[n]):raise ValueError('列数不对')
        data[n].append(dict(zip(HEADERS[n],map(str,values))))
    if demo:
        # The old pinned example is intentionally presented first.
        for idx,title,date,tag,duration,layout,opening,last,sound,idea in [
          (3,'旧版教程','2025-10-01','补查',3,'一张纸上有三行字','问哪里漏了','再读三行','先静后响','停一下看旧例'),
          (1,'把表格放大','2026-01-05','候选',6,'小表格与放大的数字','让观众猜错行','揭开表头','报数后有轻响','先把表头讲清楚'),
          (2,'同一句话保留停顿','2026-01-03','候选',6,'问题写在上方','说一个疑问','停一下再答','停了一秒才回答','给观众一点猜测时间')]:
            k=f'fx-{idx:02d}';url='https://example.org/watch/'+k
            add('作品.csv','小练习',k,date+'T09:00:00+08:00',url,tag,'是' if idx==3 else '否',title,'演示','任务',duration,'竖',layout,opening,last,sound,idea,DEMO,'已全看')
            add('证据.csv',k,.5,'画面',opening,layout,url,DEMO)
            add('证据.csv',k,1.1,'复听','',sound,url,DEMO)
        data['作品.csv'].append(data['作品.csv'][1].copy())
        for k,i,lo,hi,move,sight in [
         ('01',1,0,1,'展示','表格全貌'),('01',2,1,2,'定位','框中行号'),('01',3,2,6,'解释','放大数字与列名'),
         ('02',1,0,3,'提问','人声提问与字幕'),('02',2,3,6,'揭晓','停顿后给答案'),('03',1,0,3,'旧例','三行字')]:
            add('看点.csv','fx-'+k,i,lo,hi,move,sight)
        stamp(path/'演练说明.md','# 演练数据\n\n'+DEMO+'三条虚构作品，重复收录一条。主样本两条，补查一条。两个片内中位数为 1 秒、3 秒。每片等权得到 2 秒，合并五段后的中位数是 3 秒。')
    for filename,fields in HEADERS.items():write(path/filename,fields,data[filename])
def instant(value):
    try:
        x=dt.datetime.fromisoformat(value.strip().replace('Z','+00:00'))
        if x.tzinfo is None or x.utcoffset() is None:raise ValueError
        return x.astimezone(dt.timezone.utc)
    except (ValueError,OverflowError,TypeError):raise ValueError('时间要有日期、时刻和时区偏移。')from None
def num(raw):
    x=float(raw)
    if not math.isfinite(x)or x<0:raise ValueError('时长或段落位置必须为非负有限数。')
    return x
def address(raw):
    try:
        z=urlsplit(raw)
        if re.search(r'(?i)(?:^|[&?;#])(?:token|access_token|api_key|auth|state|session|secret|cookie|pass(?:word)?|signature)=',z.fragment):return ''
        if (z.scheme!='https' or not z.hostname or z.port not in (None,443) or z.username is not None or z.password is not None
          or re.search(r'[\s<>"\\\x00-\x1f]',raw) or len(raw)>2000):return ''
        params=[]
        for k,v in parse_qsl(z.query,keep_blank_values=True):
            if k.lower().startswith('utm_')or k.lower()in ('gclid','fbclid','ref_src'):continue
            if re.search('(?i)token|cookie|signatur|auth|password|session|credential|secret|api[_-]?key',k):return ''
            params.append((k,v))
        return urlunsplit(('https',z.netloc.lower(),z.path.rstrip('/'),urlencode(params),z.fragment))
    except (ValueError,TypeError):return ''
def md(s):
    return re.sub(r'([\\\[\]*_!|#`~])',r'\\\1',html.escape(' '.join(str(s).split()),quote=False))
def src(raw):
    v=address(raw)
    return '[原文](<'+quote(v,safe=":/?&=#;%~+.-_") +'>)' if v else '—'
def tc(n):
    m=round(float(n)*1000)
    return f'{m//60000:02d}:{m//1000%60:02d}.{m%1000:03d}'
def per_category(rows,field):
    return [{'项目':k,'条数':n} for k,n in Counter(q[field]or'未归类' for q in rows).most_common()]
def douyin_link(raw):
    try:
        host=(urlsplit(raw).hostname or '').lower().rstrip('.')
    except ValueError:
        return False
    return any(host==d or host.endswith('.'+d) for d in ('douyin.com','iesdouyin.com'))

def douyin_id(raw,kind):
    """Accept only an opened public profile or video permalink, never a search or short link."""
    clean=address(raw)
    z=urlsplit(clean)
    if z.hostname not in ('douyin.com','www.douyin.com'):
        return ''
    pattern=r'/user/([a-zA-Z0-9_.-]+)' if kind=='user' else r'/video/([0-9]+)'
    found=re.fullmatch(pattern,z.path)
    return found[1] if found and found[1] not in ('.','..') else ''

def check_douyin(work,items,profile_id,length,fail):
    ident=work['作品ID']
    if not profile_id:
        fail(ident,'请先在抖音确认目标主页，复核时用 --douyin-profile 传入实际主页地址。')
    if douyin_id(work['链接'],'video')!=ident:
        fail(ident,'抖音视频需提供独立原片链接，作品 ID 应与 /video/ 后的数字一致。')
    owners=[z for z in items if z['类型']=='主页']
    if len(owners)!=1:
        fail(ident,'需且仅需一行「主页」，先从本条作品的发布者点回主页核对。')
    else:
        owner=owners[0]
        back=douyin_id(owner['链接'],'user')
        if owner['话意']!=work['账号'] or not back or (profile_id and back!=profile_id):
            fail(ident,'本条发布者回链或账号与目标不符，请重新在抖音核对。')
        if not re.fullmatch(r'0+(?:\.0+)?',owner['时间秒']):
            fail(ident,'主页登记的时间秒请填 0。')
    moments=set()
    for z in items:
        if z['类型'] not in ('画面','复听'):
            continue
        if douyin_id(z['链接'],'video')!=ident:
            fail(ident,'画面和复听证据必须链接到同一条抖音原片。')
            continue
        if z['类型']=='画面':
            try:
                t=num(z['时间秒'])
                if t<length:
                    moments.add(t)
            except (ValueError,OverflowError):
                pass  # The general evidence check reports invalid timecodes.
    if len(moments)<2:
        fail(ident,'仅封面或单个时刻不足以核对播放，请补两个不同时间的实际画面。')

def review(path,creator,target,cutoff,profile=""):
    target=int(target)
    if target<1 or target>100000:raise ValueError('样本量无效。')
    bound=instant(cutoff)
    works,blocks,notes=[read(path,n)for n in HEADERS]
    errors=[];dups=[];ignored=[];table={};urls={};when={};bad=set()
    def fail(i,msg):
        bad.add(i);errors.append((i or '缺作品ID',msg))
    for n,q in enumerate(works,2):
        i=q['作品ID'];url=address(q['链接'])
        if not q['账号']:fail(i,f'作品.csv 第 {n} 行缺账号。');continue
        if q['账号']!=creator:ignored.append((i,'其他账号'));continue
        if not re.fullmatch(r'[a-zA-Z0-9][\w.-]{0,127}',i):fail(i,f'作品.csv 第 {n} 行 ID 不明确。');continue
        try:date=instant(q['发布时间'])
        except ValueError:fail(i,'发布时间缺失或没有时区，无法排序。');continue
        if date>bound:ignored.append((i,'晚于截止时刻'));continue
        if not url:
            fail(i,'需要无凭证的公开 HTTPS 链接。')
        if url and url in urls and urls[url]!=i:fail(i,'同链接分给了不同作品ID。');fail(urls[url],'链接有待核的另一个作品ID。')
        if i in table:
            old=table[i]
            conflict=any(q[k]!=old[k]for k in q if k not in ('链接','置顶','发布时间')) or url!=old['链接'] or date!=when[i]
            if conflict:fail(i,'同 ID 有冲突记录，先回原文合并。')
            elif q['置顶']=='是' or old['置顶']=='未知' and q['置顶']=='否':old['置顶']=q['置顶']
            dups.append(i);continue
        if q['分组']not in ('候选','补查'):fail(i,'分组写候选或补查。');continue
        if q['置顶']not in ('是','否','未知'):fail(i,'置顶写是、否或未知。')
        if url:urls[url]=i
        q['链接']=url;table[i]=q;when[i]=date
    byid=defaultdict(list);proof=defaultdict(list)
    candidates=sorted((q for q in table.values()if q['分组']=='候选'),key=lambda v:(when[v['作品ID']],v['作品ID']),reverse=True)
    main=candidates[:target];extra=[q for q in table.values()if q['分组']=='补查']
    ignored.extend((w['作品ID'],'样本量以外')for w in candidates[target:])
    chosen={v['作品ID']for v in main+extra}
    if len(main)<target:errors.append(('主样本',f'要求 {target} 条，只定位到 {len(main)} 条，补查不计入。'))
    if len(candidates)>target and when[candidates[target-1]['作品ID']]==when[candidates[target]['作品ID']]:
        errors.append(('主样本','截止数量处存在同秒发布，先核原站排序或报告并列敏感性。'))
    for typ,rows,group in [('看点',blocks,byid),('证据',notes,proof)]:
        for j,z in enumerate(rows,2):
            i=z['作品ID']
            if i in chosen:group[i].append(z)
            elif i not in table and not any(a==i for a,b in ignored):fail(i,f'{typ}.csv 第 {j} 行没有对应作品。')
    strict=bool(profile) or any(douyin_link(q['链接']) for q in main+extra) or any(
        z['类型']=='主页' and douyin_link(z['链接']) for i in chosen for z in proof[i])
    profile_id=douyin_id(profile,'user') if strict else ''
    if strict and not profile_id:
        errors.append(('目标主页','请在抖音打开目标主页，用 --douyin-profile 指定完整的 /user/ 主页地址。'))
    durations={};segments={};lengths={};med={};counts={}
    for q in main+extra:
        i=q['作品ID']
        missing=[s for s in ('题名','栏目','主问题','画幅','封面','开场','收束','声音','可借鉴','限制') if not q[s]]
        if missing:fail(i,'缺'+ '、'.join(missing))
        if q['复核']!='已全看':fail(i,'尚未完整核对封面、全片画面和声音。')
        try:
            length=num(q['时长秒']);assertion=length>0
            if not assertion:raise ValueError
            durations[i]=length
        except (ValueError,OverflowError):fail(i,'片长无效。');continue
        try:
            seq=sorted(byid[i],key=lambda x:int(x['序号']))
            if not seq:raise ValueError
            prev=0.;times=[]
            for j,b in enumerate(seq,1):
                lo=num(b['开始秒']);hi=num(b['结束秒'])
                if int(b['序号'])!=j or abs(prev-lo)>.00051 or hi<=lo or hi>length+.00051 or not b['动作']or not b['画面']:raise ValueError
                prev=hi;times.append(round(hi-lo,6))
            if abs(prev-length)>.00051:raise ValueError
            segments[i]=seq;lengths[i]=times;med[i]=round(statistics.median(times),6)
        except (KeyError,ValueError,OverflowError):fail(i,'看点区间不连续、序号缺失、内容为空或与片长有差异。')
        kinds=Counter()
        for z in proof[i]:
            typ=z['类型']
            try:
                t=num(z['时间秒'])
                if t>=length:raise ValueError
            except (ValueError,OverflowError):fail(i,'证据定位时间无效或超出片长。')
            specific=address(z['链接'])
            if typ not in ('主页','画面','复听','外部','自述','实测','推断') or not z['边界'] or not z['画面或听感'] or (typ=='画面'and not z['话意']) or (z['链接']and not specific) or (typ in ('外部','自述','主页')and not specific):fail(i,'证据的说法、具体动作、类别、链接或限制需复核。')
            kinds[typ]+=1
        if not kinds['画面'] or not kinds['复听']:fail(i,'缺画面证据或复听位置。')
        if strict:
            check_douyin(q,proof[i],profile_id,length,fail)
        counts[i]=dict(kinds)
    ready=[q for q in main if q['作品ID']not in bad]
    ns=[q['作品ID']for q in ready]
    alltimes=[k for i in ns for k in lengths[i]]
    return dict(creator=creator,douyin=strict,profile=('https://www.douyin.com/user/'+profile_id) if profile_id else '',cutoff=cutoff,target=target,ok=not errors,ready=len(ready),errors=errors,dups=dups,ignored=ignored,
        main=main,extra=extra,segments=segments,proof=proof,med=med,bad=sorted(bad),counts=counts,
        focus=len(alltimes),seconds=round(sum(durations[k] for k in ns),3),
        typical=round(statistics.median(med[i] for i in ns),5)if ns else None,pooled=round(statistics.median(alltimes),5)if ns else None,
        kind=per_category(ready,'栏目'),question=per_category(ready,'主问题'),
        demo=any(DEMO in q['限制'] for q in main+extra))

def table(head,rows):
    def line(xs):return '| '+' | '.join(map(str,xs))+' |'
    return '\n'.join([line(head),line(['---']*len(head)),*(line(row)for row in rows)])
def project_page(root,index,q,d):
    i=q['作品ID']
    title=md(q['题名'])
    sections=['# '+index+' · '+title,'[回到样本与统计](../调研复核.md)　·　'+src(q['链接'])+'　·　'+md(q['发布时间'])]
    if d['demo']:sections+=['**'+DEMO+'**']
    if i in d['bad']:sections+=['**当前记录有缺口，先查核验表。**']
    sections += [table(['项目','记录'],[(k,md(q[k])or'—')for k in ('作品ID','栏目','主问题','画幅','封面','开场','收束','声音','可借鉴','限制','复核')])]
    sections+=['## 能复看的证据',table(['原片秒数','类型','这句话讲什么','画面或听感','出处','限制'],[(md(n['时间秒']),md(n['类型']),md(n['话意']),md(n['画面或听感']),src(n['链接']),md(n['边界']))for n in d['proof'][i]]) if d['proof'][i]else '暂无']
    if i in d['segments']:
        sections+=['## 从开场到片尾',table(['段','起止时间','动作','观众看什么'],[(j,tc(b['开始秒'])+'–'+tc(b['结束秒']),md(b['动作']),md(b['画面'])) for j,b in enumerate(d['segments'][i],1)])]
    stamp(root/(index+'.md'),'\n\n'.join(sections))
def export(d,out):
    out.mkdir(exist_ok=False,parents=True)
    root=out/'逐片记录';root.mkdir()
    write(out/'01-主样本.csv',HEADERS['作品.csv'],d['main'],True)
    write(out/'02-补查.csv',HEADERS['作品.csv'],d['extra'],True)
    summary={k:v for k,v in d.items()if k not in ('segments','proof','main','extra')}
    summary.update(ids=[q['作品ID'] for q in d['main']],extra=[q['作品ID']for q in d['extra']])
    stamp(out/'核验摘要.json',json.dumps(summary,ensure_ascii=False,allow_nan=False,indent=2))
    first='演练示例 · 'if d['demo']else ''
    status='字段与区间核对通过'if d['ok']else'有缺口，不能当作完整研究'
    parts=['# '+first+md(d['creator'])+' · 样本与节奏复核','**'+status+'**','截止时刻　'+md(d['cutoff'])+'。按带时区的发布时间倒序，置顶不提前。补查独立，不能补主样本空位。',
          f"目标 {d['target']} 条，候选中选出 {len(d['main'])} 条。其中通过表内检查 {d['ready']} 条。另查 {len(d['extra'])} 条，重复 {len(d['dups'])} 条，排除 {len(d['ignored'])} 条。"]
    if d['demo']:parts.insert(1,'**'+DEMO+'**')
    parts+=['脚本只核对你提供的记录。无法证明主页已翻到底、原链接仍可读、观看记录属实、画面含义正确或来源已获授权。']
    if d['douyin']:
        target=src(d['profile']) if d['profile'] else '待核准'
        parts+=['抖音目标主页　'+target+'。逐片核对发布者回链、原片编号、至少两个画面时点与复听记录。实际播放及特效须回原片复查。']
    if d['errors']:parts+=['## 待核对',table(['位置','缺口'],[(md(i),md(m))for i,m in d['errors']])]
    if d['ready']:
        parts += ['## 统计口径',f"下列数字只覆盖通过表内核对的 {d['ready']} 条主样本。有效片长合计 {d['seconds']} 秒，看点 {d['focus']} 段。",
          table(['问题','结果','算法'],[
            ('一条典型作品的节奏',str(d['typical'])+' 秒','每条先取段长中位数，再对各片中位数取中位数。每条权重相同'),
            ('所有段落混在一起',str(d['pooled'])+' 秒','把所有段长合在一起取中位数。段落多的作品权重更大')]),
          '看点变化指观众需要重新找焦点。镜头内的标注、手势或局部放大也能实现。按语义决定切换，不用中位时长打拍子。']
        for k,h in [('kind','按栏目'),('question','按主问题')]:
            parts+=[f'## {h}',table(['分类','条数'],[(md(x['项目']),x['条数'])for x in d[k]])]
        parts+=['每种分类只给每条作品一个主标签。上述两张表是同一组作品的两种观察角度，不把两表的条数相加。']
    for k,label in [('main','主样本'),('extra','补查')]:
        rows=[]
        for ix,q in enumerate(d[k],1):
            n=f'{ix:03d}'if k=='main'else f'S{ix:02d}';i=q['作品ID']
            project_page(root,n,q,d)
            rows.append((n,'['+(md(q['题名'])or'待补')+'](逐片记录/'+n+'.md)',md(q['发布时间']),md(q['置顶']),md(q['主问题']),len(d['segments'].get(i,[])),d['med'].get(i,'—'),'需复查'if i in d['bad']else'表内通过',src(q['链接'])))
        parts+=['## '+label,table(['序号','逐片记录','发布时间','置顶','主问题','看点','中位秒','检查','作品'],rows)if rows else '无']
    if d['ignored'] or d['dups']:
        parts+=['## 重复与排除',table(['作品ID','理由'],[(md(i),md(m))for i,m in d['ignored']]+[(md(i),'相同 ID 只计一次')for i in d['dups']])]
    parts+=['## 后续写作','在样本表之外另写研究正文。拿一条正例、一条反例锁定条件。列出处、问法、镜头触发点、动效和成本，再设计一个用自己材料能验证的题。保留所有缺口。']
    stamp(out/'调研复核.md','\n\n'.join(parts))
def main():
    p=argparse.ArgumentParser(description='短视频调研表核验。输入表只读，结果写入新的目录。')
    sub=p.add_subparsers(dest='command',required=True)
    q=sub.add_parser('init',help='生成三张表');q.add_argument('path',type=Path);q.add_argument('--demo',action='store_true')
    q=sub.add_parser('review',help='核验并整理逐片 Markdown');q.add_argument('path',type=Path);q.add_argument('out',type=Path);q.add_argument('--creator',required=True);q.add_argument('--limit',type=int,default=100);q.add_argument('--as-of',required=True,dest='cutoff')
    q.add_argument('--douyin-profile',default='',help='已核准的抖音 /user/ 主页地址，抖音视频记录必填')
    a=p.parse_args()
    try:
        if a.command=='init':
            init(a.path,a.demo);print('已建立演练表。'if a.demo else'已建立空表。');return 0
        report=review(a.path,a.creator.strip(),a.limit,a.cutoff,a.douyin_profile.strip())
        export(report,a.out)
        print('主样本表内通过 {ready}/{target}，看点 {focus} 段。'.format(**report)+'缺口数 '+str(len(report['errors']))+'。请读 '+str(a.out/'调研复核.md'))
        return 0 if report['ok']else 2
    except FileExistsError:print('输出目录已存在。保留旧版，换一个目录名。',file=sys.stderr)
    except (OSError,ValueError,UnicodeError,csv.Error)as e:print('未完成。'+str(e),file=sys.stderr)
    return 1
if __name__=='__main__':sys.exit(main())
