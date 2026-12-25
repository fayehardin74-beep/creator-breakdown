#!/usr/bin/env python3
"""Inspect a local MP4 or MOV. Requires ffmpeg with scdet, tile and ebur128, and ffprobe on PATH."""
import argparse,json,math,re,subprocess,sys,shutil
from pathlib import Path
from fractions import Fraction
from study import md,tc,stamp,table
def call(args):
    p=subprocess.run([str(a)for a in args],stdin=subprocess.DEVNULL,capture_output=True,text=True,errors='replace',timeout=1800)
    if p.returncode:raise RuntimeError('多媒体工具执行中止。'+p.stderr[-390:].strip())
    return p
def inspect(src,out,step=.5,score=9,limit=8000):
    if src.is_symlink()or src.suffix.lower()not in ('.mp4','.m4v','.mov')or not src.is_file():raise ValueError('请选择本机有权处理的 MP4、M4V 或 MOV 原片。')
    if not .1<=step<=20 or not 1<=score<=70 or not 2<=limit<=50000:raise ValueError('采样间隔、阈值或张数限制超出范围。')
    for prog in ('ffmpeg','ffprobe'):
        if not shutil.which(prog):raise RuntimeError('此项需要本机已有的 ffmpeg 和 ffprobe。')
    if out.exists():raise FileExistsError('本次输出目录已存在，请选一个新的目录。')
    src=src.resolve()
    read=['-protocol_whitelist','file,pipe','-format_whitelist','mov,mp4,m4a,3gp,3g2,mj2','-i',src]
    info=json.loads(call(['ffprobe','-v','error',*read,'-of','json','-show_entries','format=duration:stream=codec_type,codec_name,width,height,avg_frame_rate,duration,nb_frames:stream_side_data=rotation']).stdout)
    streams=info['streams'];v=next((x for x in streams if x['codec_type']=='video'),None)
    if not v:raise ValueError('没有视频轨。')
    sound=any(x['codec_type']=='audio'for x in streams)
    duration=float(v.get('duration')or info['format']['duration'])
    if not math.isfinite(duration)or duration<=0:raise ValueError('原片时长异常。')
    if math.ceil(duration/step)>limit:raise ValueError('样片过长。调大每张间隔或确认空间后调高采样张数限制。')
    w,h=v['width'],v['height']
    rotation=next((int(x['rotation']) for x in v.get('side_data_list',[]) if 'rotation'in x),0)
    if rotation%180:w,h=h,w
    sw,sh=(216,384)if w<h else (384,216)
    cols,rows=(6,4)if w<h else (4,6)
    size=cols*rows
    ratio=Fraction(str(step)).limit_denominator(100000)
    pre=['ffmpeg','-nostdin','-hide_banner','-nostats','-v','info','-xerror','-threads','2','-filter_threads','1',*read]
    scale=f'scale={sw}:{sh}:force_original_aspect_ratio=decrease,pad={sw}:{sh}:(ow-iw)/2:(oh-ih)/2:black,setsar=1'
    stderr=call([*pre,'-map','0:v:0','-vf',scale+',scdet=threshold='+str(score),'-map','0:a:0?',*(['-af','silencedetect=noise=-40dB:d=0.25,ebur128=peak=true:framelog=verbose']if sound else []),'-f','null','-']).stderr
    changes=[dict(score=float(s),time=float(t)) for s,t in re.findall(r'lavfi\.scd\.score:\s*([\d.]+), lavfi\.scd\.time:\s*([\d.]+)',stderr)]
    quiet=[(x,float(t))for x,t in re.findall(r'silence_(start|end):\s*([0-9.]+)',stderr)]
    values=re.findall(r'\bI:\s*(-?\d+(?:\.\d+)?|-inf) LUFS',stderr)
    peaks=re.findall(r'Peak:\s*(-?\d+(?:\.\d+)?|-inf) dBFS',stderr)
    out.mkdir(parents=True,exist_ok=False)
    sampling=f'fps=fps={ratio.denominator}/{ratio.numerator}:start_time=0:round=up'
    vf=scale+','+sampling+f',showinfo,tile={cols}x{rows}:nb_frames={size}:padding=0:margin=0'
    result=call([*pre,'-map','0:v:0','-an','-vf',vf,'-q:v','3','-frames:v',math.ceil(limit/size),'-threads',1,'-n',out/'grid-%04d.jpg'])
    points=[(int(n),float(t))for n,t in re.findall(r'Parsed_showinfo_[^]]+\]\s+n:\s*(\d+)\s+pts:\s*\d+\s+pts_time:\s*([\d.]+)',result.stderr)]
    if not points or len(points)>limit or [n for n,t in points]!=list(range(len(points))):raise ValueError('采样时间记录不完整，请手动回看片段。')
    images=sorted(out.glob('grid-*.jpg'))
    if len(images)!=math.ceil(len(points)/size) or any(z.stat().st_size<256 for z in images):raise ValueError('缩图没有完整写入，请另建目录核查。')
    groups=[]
    for idx,p in enumerate(images):
        selected=points[idx*size:idx*size+size]
        timeline=' / '.join(tc(t)for n,t in selected)
        groups.append(('['+p.name+']('+p.name+')',timeline))
    raw=dict(seconds=duration,width=w,height=h,rotation=rotation,average=v.get('avg_frame_rate',''),audio=sound,integrated=(values[-1]if values else None),peak=(peaks[-1]if peaks else None),
        step=step,score=score,changes=changes,quiet=quiet,grids=len(images),frames=[dict(at=t,sheet=i//size+1,row=i%size//cols+1,col=i%cols+1)for i,t in points])
    stamp(out/'候选.json',json.dumps(raw,ensure_ascii=False,indent=2,allow_nan=False))
    desc=[f'# 原片定位 · {md(src.name)}',
      '此页只列技术候选。仍要完整听看、查封面和标题，再按说话内容与视线变化划段。成片没有接入平台。图帧仅供研究。',
      f"原片约 {duration:.3f} 秒，显示方向 {w} × {h}。平均帧率 {md(raw['average'])}。音轨"+('存在。' if sound else '缺失，先确认是静默作品还是缺音源。')]
    if sound:desc.append("全片混音的综合响度 "+str(raw['integrated']or'未取到')+" LUFS，真峰值 "+str(raw['peak']or'未取到')+" dBTP。音乐会影响读数，不能当作人声测量。")
    desc+=['## 先回看这些位置',f'缩图尺寸 {sw} × {sh}。FFmpeg scdet 画面变化分数阈值 {score:g}，获得 {len(changes)} 个候选。闪光和快速运动也会命中，渐变、移动缩窗和同景别跳切可能漏掉。']
    desc+=[table(['原片时间','变化分数'],[(tc(q['time']),q['score']) for q in changes])if changes else'没有高于阈值的变化。仍需顺看。']
    if sound:desc+=['## 低音量区间','按混音低于 −40 dB 持续 0.25 秒找线索。底乐会掩盖说话停顿。',table(['端点','位置'],[('开始' if k=='start'else'结束',tc(t))for k,t in quiet])if quiet else'没有满足条件的区间。']
    desc+=['## 按顺序读图',f'每张 {rows} 行、{cols} 列。由左向右，再从上到下。共 {len(points)} 个标定时刻，间隔 {step:g} 秒，最后一页多余格为空。按时间网格采样，需回原片找精确的帧和声音。',table(['组图','对应时间'],groups)]
    stamp(out/'看图定位.md','\n\n'.join(desc))
    return raw
def main():
    p=argparse.ArgumentParser(description='在本机得到按时间排列的画面组图和突变线索')
    p.add_argument('source',type=Path);p.add_argument('out',type=Path);p.add_argument('--step',type=float,default=.5);p.add_argument('--score',type=float,default=9);p.add_argument('--limit',type=int,default=8000)
    a=p.parse_args()
    try:
        x=inspect(a.source,a.out,a.step,a.score,a.limit)
        print(f"已写入 {x['grids']} 张组图、{len(x['changes'])} 个突变候选。请读看图定位.md。");return 0
    except (OSError,KeyError,RuntimeError,ValueError,subprocess.TimeoutExpired)as e:
        print('未完成，保留现有文件。'+str(e),file=sys.stderr);return 1
if __name__=='__main__':sys.exit(main())
