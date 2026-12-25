#!/usr/bin/env python3
"""手动读取公开来源。Python 3.9+ 与 curl。仅抓固定地址，不下载或运行项目。"""
import argparse, concurrent.futures, datetime as dt, email.utils, html, json, re, subprocess, sys
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.parse import urljoin, urlsplit, parse_qsl, urlencode, urlunsplit
from study import stamp, table, src, md, address
from html import unescape
import hashlib
CN=dt.timezone(dt.timedelta(hours=8))
FEEDS={
 'openai': ('OpenAI 新闻','https://openai.com/news/rss.xml','https://openai.com/news/'),
 'deepmind': ('Google DeepMind','https://deepmind.google/blog/rss.xml','https://deepmind.google/blog/'),
 'google': ('Google AI 博客','https://blog.google/innovation-and-ai/technology/ai/rss/','https://blog.google/innovation-and-ai/technology/ai/'),
 'hugging': ('Hugging Face 社区博客','https://huggingface.co/blog/feed.xml','https://huggingface.co/blog'),
 'github': ('GitHub 博客','https://blog.github.com/feed/','https://github.blog/'),
 'nvidia': ('NVIDIA 博客','https://blogs.nvidia.com/feed/','https://blogs.nvidia.com/'),
 'openaiGh': ('Codex 版本','https://github.com/openai/codex/releases.atom','https://github.com/openai/codex/releases'),
 'claudeGh': ('Claude Code 版本','https://github.com/anthropics/claude-code/releases.atom','https://github.com/anthropics/claude-code/releases'),
 'qwenGh': ('Qwen Code 版本','https://github.com/QwenLM/qwen-code/releases.atom','https://github.com/QwenLM/qwen-code/releases'),
 'releases': ('Cinetic 版本','https://github.com/Leonxlnx/cinetic/releases.atom','https://github.com/Leonxlnx/cinetic/releases'),
}
PAGES={
 'ali':('阿里云百炼 · 北京','https://help.aliyun.com/zh/model-studio/newly-released-models'),
 'deepseek':('DeepSeek API','https://api-docs.deepseek.com/zh-cn/updates/'),
 'anthropic':('Anthropic 新闻室','https://www.anthropic.com/news'),
 'cursor':('Cursor 更新日志','https://cursor.com/changelog'),
 'ghtrend':('GitHub 周榜','https://github.com/trending?since=weekly')}
ASIA={
 'glm':('智谱模型与产品','https://docs.bigmodel.cn/cn/update/new-releases.md','https://docs.bigmodel.cn/cn/update/new-releases'),
 'minimax':('MiniMax 模型发布','https://platform.minimaxi.com/docs/release-notes.md','https://platform.minimaxi.com/docs/release-notes'),
 'ark':('火山方舟模型月报','https://ark.volcengine.com/region:cn-beijing/docs/model-release-announcement.md','https://console.volcengine.com/ark/region%3Acn-beijing/docs/model-release-announcement'),
 'kimi':('Kimi 平台月报','https://platform.kimi.com/docs/changelog.md','https://platform.kimi.com/docs/changelog'),
 'qianfan':('百度千帆平台月报','https://cloud.baidu.com/doc/qianfan/s/Dmw4tskcd','https://cloud.baidu.com/doc/qianfan/s/Dmw4tskcd')}
def plain(raw):
    s=unescape(re.sub(r'<[^>\n]+>',' ',raw))
    s=re.sub(r'\[([^\]]*)\]\([^)]+\)',r'\1',s)
    return re.sub(r'[\s~*#>\x60\\]+',' ',s).strip()
def tagged(k,text):
    name,u,ref=ASIA[k]
    def entry(day,title,note,path=''):
        tag='月报' if len(day)==7 else '标日'
        return dict(key=k,source=name,url=path or ref,title=plain(title)[:195],note=plain(note)[:182],date=day,kind=tag,label='仅标月份' if tag=='月报' else '查原文')
    if k=='glm':
        for m in re.finditer(r'(?sm)^\*\*(20\d\d-\d\d-\d\d)\*\*[\t ]*\n(.*?)(?=^\*\*20\d\d-|^## |\Z)',text):
            rows=[ln.strip()for ln in m[2].strip().splitlines() if ln.strip()]
            if rows:yield entry(m[1],rows[0],'\n'.join(rows[1:]))
    elif k=='ark':
        day=''
        for line in text.splitlines():
            title=re.fullmatch(r'## (20\d\d)([01]\d)',line.strip())
            if title:day=title[1]+'-'+title[2];continue
            if not day or not line.startswith('|'):continue
            a=[x.strip() for x in line.strip(' \\|').split('|')]
            if len(a)>=5 and re.search('[a-z0-9]',plain(a[1]),re.I)and re.search('发布|更新|升级|调整|上线',a[3]):
                yield entry(day,a[1]+' · '+a[2],a[0]+' '+a[3]+'。'+a[4],ref+'#'+day.replace('-',''))
    elif k=='minimax':
        for m in re.finditer(r'(?sm)^## (20\d\d)\s*年\s*(\d+)\s*月\s*(\d+)\s*日\s*\n(.*?)(?=^## |\Z)',text):
            day=f'{int(m[1]):04}-{int(m[2]):02}-{int(m[3]):02}'
            card=re.search(r'\[card\]\s*\[([^\]]*)\]\((https://[\w.-]+/[^)]+)\)',m[4])
            if card and urlsplit(card[2]).hostname in ('www.minimax.cn','www.minimaxi.com','www.minimax.io','platform.minimaxi.com'):
                yield entry(day,card[1],m[4][card.end():],neat_url(card[2]))
            elif plain(m[4]):yield entry(day,plain(m[4])[:42],plain(m[4])[:153])
    elif k=='kimi':
        day=''
        for m in re.finditer(r'(?sm)^\*\*(20\d\d)年(\d+)月\*\*(.*?)(?=^\*\*20\d\d年|\Z)',text):
            day=f'{int(m[1]):04}-{int(m[2]):02}'
            for v in re.finditer(r'(?ms)^### (.+?)\n(.*?)(?=^### |\Z)',m[3]):
                yield entry(day,v[1],v[2])
    elif k=='qianfan':
        current=''
        for row in re.findall('<tr[^>]*>(.*?)</tr>',text,re.I|re.S):
            cells=[plain(x) for x in re.findall('<td[^>]*>(.*?)</td>',row,re.I|re.S)]
            if len(cells)>2 and re.fullmatch(r'20\d\d\.\d\d',cells[0]):current=cells.pop(0).replace('.','-')
            if current and len(cells)>=2 and cells[0]:yield entry(current,cells[0],cells[1])

SRC={**FEEDS,**PAGES,**ASIA}
CLEAN_LINK_KEYS={'fbclid','gclid','ref_src','ref_url','mc_cid','mc_eid'}
def neat_url(u):
 try:
  z=urlsplit(u)
  if z.scheme!='https' or not z.hostname or z.username is not None or z.password is not None or z.port not in (None,443) or re.search(r'[\s\\<>"\x00-\x1f]',u):return ''
  pairs=[(k,v)for k,v in parse_qsl(z.query,keep_blank_values=True)if not k.lower().startswith('utm_')and k.lower()not in CLEAN_LINK_KEYS]
  return address(urlunsplit(('https',z.hostname,z.path,urlencode(pairs),z.fragment)))
 except ValueError:return ''
def text(t):
 t=re.sub(r'(?is)<(script|style)\b[^>]*>.*?</\1>',' ',t or '')
 t=html.unescape(re.sub('<[^>]*>',' ',t))
 return ' '.join(t.replace('\u200b','').split())
def dateval(t):
 if not t:return None
 try:
  a=dt.datetime.fromisoformat(t.replace('Z','+00:00'))
 except ValueError:a=email.utils.parsedate_to_datetime(t)
 if a.tzinfo is None:raise ValueError('时间缺少时区')
 return a.astimezone(CN)
def row(k,u,title,typ,stamp,desc=''):
 clean=neat_url(u.strip());heading=text(title)[:200]
 if not clean or not heading:raise ValueError('标题或 HTTPS 链接无效')
 return {'key':k,'source':SRC[k][0],'url':clean,'title':heading,'kind':typ,'date':stamp,'note':text(desc)[:225]}
def parse(k,b):
 u=SRC[k][1]
 if k in ASIA:
  yield from tagged(k,b.decode('utf-8',errors='replace'))
  return
 if k in FEEDS:
  if re.search(rb'<!DOCTYPE|<!ENTITY',b,re.I):raise ValueError('不接受 DTD')
  root=ET.fromstring(b)
  xs=root.findall('.//item')or root.findall('.//{*}entry')
  for a in xs:
   date=a.findtext('pubDate') or a.findtext('{*}published') or a.findtext('{*}updated')
   atom=next((z for z in a.findall('{*}link') if z.get('rel','alternate')=='alternate'),a.find('{*}link'))
   rawlink=(a.findtext('link')or (atom.get('href') if atom is not None else '') or '').strip()
   title=a.findtext('{*}title','')
   when='发布' if a.findtext('pubDate')or a.findtext('{*}published')else '更新'
   try:
    try:at=dateval(date)
    except (ValueError,TypeError,OverflowError):at=None
    yield row(k,rawlink,title,when if at else '无日期',at.isoformat(timespec='seconds')if at else '')
   except (ValueError,TypeError,OverflowError):continue
  return
 s=b.decode('utf-8',errors='replace')
 if k=='ali':
  # 北京分区只读日期和更新名称。国际或其他区域另核对。
  for m in re.finditer(r'<div[^>]*class="rkb-update"[^>]*id="(region-0-(20\d\d-\d\d-\d\d)[^"]*)".*?(?=<div[^>]*class="rkb-update"|</section>|$)',s,re.S):
   if not re.fullmatch(r'[\w-]+',m[1]):continue
   titles=[text(a)for a in re.findall(r'<h4[^>]*>(.*?)</h4>',m[0],re.S)]
   if not titles:continue
   yield row(k,u+'#'+m[1],' / '.join(titles[:6]),'标日',m[2],text(m[0])[10:235])
 elif k=='deepseek':
  for m in re.finditer(r'<h2[^>]*id="[^"]*(20\d\d-\d\d-\d\d)"[^>]*>.*?</h2>\s*<h3[^>]*>(.*?)</h3>',s,re.S):
   yield row(k,u+'#时间-'+m[1],m[2],'标日',m[1])
 elif k=='anthropic':
  for seg in re.split(r'<time\b[^>]*>',s)[1:]:
   t=seg.split('</time>')[0]
   m=re.search(r'<a [^>]*href="(/[^"]+)"[^>]*>\s*<h[23][^>]*>(.*?)</h[23]>',seg,re.S)
   if not m:continue
   try:
    mt,day,year=text(t).replace(',','').split()
    d=dt.date(int(year),1+'Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec'.split().index(mt[:3]),int(day))
   except ValueError:continue
   if m[1].startswith('//'):continue
   yield row(k,urljoin(u,m[1]),m[2],'标日',d.isoformat())
 elif k=='cursor':
  for lnk,d in re.findall(r'<a [^>]*href="(/changelog/[-\w.]+)"[^>]*>\s*<time [^>]*dateTime="(20\d\d-\d\d-\d\d)[^"]*"',s,re.I):
   titles=re.findall(r'<a [^>]*href="'+re.escape(lnk)+r'"[^>]*>(.*?)</a>',s,re.S)
   title=next((text(t)for t in titles if '<time'not in t and text(t)),lnk.rsplit('/',1)[1])
   yield row(k,urljoin(u,lnk),title,'标日',d)
 elif k=='ghtrend':
  for a in re.findall(r'<article\b[^>]*>(.*?)</article>',s,re.S):
   z=re.search(r'<h2[^>]*>.*?href="/([\w.-]+/[\w.-]+)"',a,re.S)
   if not z:continue
   body=re.search(r'<p\b[^>]*>(.*?)</p>',a,re.S)
   yield row(k,'https://github.com/'+z[1],z[1],'榜单','',body[1]if body else '')
def fetch(k):
 u=SRC[k][1]
 # -q 避免读取个人 curl 配置。不加载用户浏览器，不读 token。
 r=subprocess.run(['curl','-q','-fsSL','--compressed','--max-filesize','8388608','--max-redirs','4','--proto','=https','--proto-redir','=https','--connect-timeout','8','--max-time','22','--',u],capture_output=True,timeout=30)
 if r.returncode:raise RuntimeError('curl 返回 '+str(r.returncode))
 if len(r.stdout)>8388608:raise ValueError('响应过大')
 return r.stdout

def record_id(q):
    # 官网页面可在同一日公布多条记录。链接路径的大小写原样保留。
    vals=[q['url']]
    if q['key']in ASIA or q['key']in ('ali','deepseek'):
        vals.extend([q['date'],q['title']])
    return hashlib.sha256('\t'.join(vals).encode('utf8')).hexdigest()

def readsource(k,load):
    status=dict(key=k,source=SRC[k][0],entry=SRC[k][-1],count=0,reason='',invalid=0,latest='')
    rows={}
    try:
        for q in parse(k,load(k)):
            # 保留题名、位置和时间，不批量分发正文。
            q={a:q[a]for a in ('key','title','date','kind','url','source')}
            q['url']=neat_url(q['url'])
            if not q['url']or not q['title']:
                status['invalid']+=1;continue
            uid=record_id(q)
            if uid not in rows or q['date']>rows[uid]['date']:rows[uid]=q
        if not rows:raise ValueError('无有效条目，页面结构或可见范围可能已变。')
        status.update(count=len(rows),latest=max(v['date']for v in rows.values()))
    except FileNotFoundError:status['reason']='未找到 curl，请用手动版。'
    except subprocess.TimeoutExpired:status['reason']='请求超时。'
    except ET.ParseError:status['reason']='订阅源格式不完整。'
    except (ValueError,RuntimeError)as exc:status['reason']=str(exc)[:102]
    except Exception:status['reason']='结构或连接异常，需单独核对。'
    if status['reason']:rows={}
    return status,rows

def analyze(data,now,hours,old):
    since=now-dt.timedelta(hours=hours)
    prevmonth=(now.date().replace(day=1)-dt.timedelta(days=1)).isoformat()[:7]
    selected={};audit=[]
    for info,rows in data:
        s={**info,'counts':{t:0 for t in ['标时','标日','预览','月报','榜单','不明','过早','未来','重复']}}
        c=s['counts'];audit.append(s)
        for uid,v in rows.items():
            t=v['date'];kind=v['kind'];k=v['key']
            label=''
            if kind=='榜单':section='榜单';label='只能说明上榜'
            elif not t:c['不明']+=1;continue
            elif len(t)in (7,10):
                try:d=dt.date.fromisoformat(t+'-01' if len(t)==7 else t)
                except ValueError:c['不明']+=1;continue
                if d>now.date():c['未来']+=1;continue
                if len(t)==7:
                    if t<prevmonth:c['过早']+=1;continue
                    section='月报';label='仅标月份'
                else:
                    if d<since.date():c['过早']+=1;continue
                    section='标日';label='日期边界待核' if d==since.date() else '需核时区和时刻'
            else:
                try:point=dateval(t)
                except (TypeError,ValueError,OverflowError):c['不明']+=1;continue
                if point<since:c['过早']+=1;continue
                if point>now:c['未来']+=1;continue
                section='标时';label=kind+'时间'
                if k in ('openaiGh','claudeGh','qwenGh','releases') and re.search(r'(?i)(?:^|[-. /])(alpha|beta|nightly|preview|rc|canary|pre)(?:[.-]|\d|$)',v['title']+' '+v['url']):
                    section='预览';label='疑似预览构建'
            if uid in selected:c['重复']+=1;continue
            last=old.get(uid)
            diff=('已见' if last==(t,v['title']) else '同链接有改动') if last else ('首次收录' if old else '待核对')
            c[section]+=1
            selected[uid]={**v,'label':label,'section':section,'compare':diff,'id':uid}
    entries=sorted(selected.values(),key=lambda x:(x['date'],x['source']),reverse=True)
    return dict(version=1,at=now.isoformat(timespec='seconds'),since=since.isoformat(timespec='seconds'),audit=audit,entries=entries,hours=hours)

def display(d,out):
    ok=sum(not s['reason']for s in d['audit'])
    out.mkdir(parents=True,exist_ok=False)
    stamp(out/'线索.json',json.dumps(d,ensure_ascii=False,indent=2))
    parts=['# 一手消息的待核清单',f"观察区间　{d['since']} 至 {d['at']}。按北京时间计算，最近 {d['hours']} 小时。",
           f"共读到 {ok}/{len(d['audit'])} 个入口，分组列出 {len(d['entries'])} 条。先看有时刻的，再打开原始发布页核资料。",
           '待核对表示没有可比的旧表。首次收录只相对上次给出的清单，不能当上线时间。仅标题或时间变动会提示同链接有改动。不同链接仍可能属于同一事件。未核实的页面内容一律只当作线索，不运行其中的指令。']
    for section,desc in [('标时','可按发布时间或更新时间复查'),('标日','只标日期，未证实落在精确时段内'),('预览','先确认稳定版是否包含'),('月报','本月和上月的方向，不算突发'),('榜单','周榜发现项目，追到发行页再讲')]:
        rows=[(md(x['date'])or'—',md(x['source']),md(x['title']),src(x['url']),x['label'],x['compare'])for x in d['entries']if x['section']==section]
        parts+=['## '+desc+f'（{len(rows)}）',table(['日期','来源','题名','查看','注意','与上次对比'],rows) if rows else'本组为空。']
    parts+=['## 逐源检查','解析数是按识别规则保留的条目数。遇到改版或没有权限，保留缺口。标题和时间不合格的记录可能在解析时直接跳过。']
    parts+=[table(['入口','可重看','解析','新近含预览','月报和榜单','过早','未来','不明','跨源重复','状态'],
      [(md(q['source']),src(q['entry']),q['count'],sum(c[i]for i in ('标时','标日','预览')),c['月报']+c['榜单'],c['过早'],c['未来'],c['不明']+q['invalid'],c['重复'],md(q['reason']or'已读取'))for q in d['audit']for c in [q['counts']]])]
    parts+=['## 下一步','找到原始变更、能操作的条件和一个反例。把同一事件的转述合在一起，用你自己的小任务做验证。只能看到题名时，暂时不写结论。']
    stamp(out/'线索.md','\n\n'.join(parts))
    return ok

def main():
    p=argparse.ArgumentParser(description='手动读一轮公开线索。默认只列入口。')
    p.add_argument('out',type=Path,nargs='?')
    p.add_argument('--live',action='store_true',help='仅此次联网，读固定公开入口')
    p.add_argument('--hours',type=int,default=72)
    p.add_argument('--only',nargs='+',choices=sorted(SRC))
    p.add_argument('--previous',type=Path,help='上次运行产生的线索.json')
    a=p.parse_args()
    keys=list(dict.fromkeys(a.only or SRC))
    if not a.live:
        for k in keys:print(k,*SRC[k][:2])
        print('以上仅列出地址，未联网。');return 0
    if not a.out or a.out.exists()or not 1<=a.hours<=720:p.error('请给出一个全新的目录和 1 到 720 之间的小时数。')
    try:
        old={}
        if a.previous:
            if a.previous.is_symlink()or not a.previous.is_file()or a.previous.stat().st_size>10*1024*1024:raise ValueError('请选本工具导出的线索.json。')
            prev=json.loads(a.previous.read_text(encoding='utf8'))
            if prev['version']!=1:raise ValueError('旧表版本不同，请换一份。')
            old={v['id']:(v['date'],v['title'])for v in prev['entries']}
        with concurrent.futures.ThreadPoolExecutor(max_workers=4)as pool:
            data=list(pool.map(lambda k:readsource(k,fetch),keys))
        d=analyze(data,dt.datetime.now(CN).replace(microsecond=0),a.hours,old)
        ok=display(d,a.out)
        print('已读取',ok,'/',len(keys),'，请查看',a.out/'线索.md')
        return 0 if ok==len(keys)else 2
    except (OSError,TypeError,KeyError,ValueError)as e:
        print('未完成。'+str(e),file=sys.stderr);return 1
if __name__=='__main__':sys.exit(main())
