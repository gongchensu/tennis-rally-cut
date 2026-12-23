"""Render frame-aligned video cuts and assemble audio from the source once."""
import argparse,csv,os,sys,shutil,subprocess,hashlib,math,re
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
def stamp(s):
 ms=round(s*1000)
 return f'{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d}.{ms%1000:03d}'
def source_info(ff,src):
 probe=subprocess.run([ff,'-nostdin','-hide_banner','-i',str(src)],stderr=subprocess.PIPE,
                      text=True,errors='replace').stderr
 video=next((s.strip() for s in probe.splitlines() if 'Video:' in s),'')
 duration=re.search(r'Duration: (\d+):(\d+):([\d.]+)',probe)
 if video:print('Source',video,flush=True)
 if duration:
  h,m,s=map(float,duration.groups())
  return h*3600+m*60+s
 return 0

def video_encoder(ff,args):
 if args.bitrate and not args.cpu and sys.platform=='darwin':
  return ['-c:v','h264_videotoolbox','-b:v',args.bitrate,'-bf','0']
 available=subprocess.check_output([ff,'-hide_banner','-encoders'],text=True,errors='replace')
 hevc=not (args.h264 or args.bitrate) and 'libx265' in available
 enc=['-c:v','libx265','-tag:v','hvc1','-x265-params','log-level=error:pools=4'] if hevc else ['-c:v','libx264','-threads','4']
 quality=args.crf if args.crf is not None else (19 if hevc else 18)
 rate=['-b:v',args.bitrate] if args.bitrate else ['-crf',str(quality)]
 return enc+['-preset','medium','-bf','0']+rate

def render():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('source',type=Path);p.add_argument('csv',type=Path);p.add_argument('output',type=Path)
 p.add_argument('--warmup',type=int,default=0,help='Number of opening practice rallies')
 p.add_argument('--pcm',type=Path,help='Optional predecoded 48k stereo signed 16-bit little endian')
 p.add_argument('--cache',type=Path,default=Path('parts'))
 p.add_argument('--fps',type=int,default=30,choices=(24,25,30,48,50,60))
 p.add_argument('--jobs',type=int,default=3)
 mode=p.add_mutually_exclusive_group()
 mode.add_argument('--highlights',type=Path,nargs=2,metavar=('FULL_CSV','STARTS_DIR'),
                   help='Require complete points and reviewed serves for a match highlight reel')
 mode.add_argument('--excerpt',action='store_true',help='User explicitly requested partial points')
 rate=p.add_mutually_exclusive_group()
 rate.add_argument('--bitrate',help='Explicit H.264 bitrate override, e.g. 4M')
 rate.add_argument('--crf',type=int,choices=range(0,52),metavar='0..51',help='Constant quality, lower is finer. Default HEVC 19 or AVC 18')
 p.add_argument('--h264',action='store_true',help='Use AVC for compatibility')
 p.add_argument('--cpu',action='store_true')
 p.add_argument('--scoreboard',type=Path,help='Pre-serve tennis-scoreboard/1 JSON by stable point ID')
 p.add_argument('--score-preview',action='store_true',help='Permit explicitly provisional decisions')
 p.add_argument('--score-tail',type=float,default=0,help='Seconds of verified dead time at each set end to display the result')
 p.add_argument('--score-font',type=Path,help='Local font covering the player names')
 args=p.parse_args()
 if not math.isfinite(args.score_tail) or args.score_tail<0:p.error('Invalid --score-tail')
 if not args.scoreboard and (args.score_preview or args.score_font or args.score_tail):
  p.error('Score options require --scoreboard')
 src=args.source.resolve(strict=True);dst=args.output.resolve()
 if dst.exists() or dst.with_suffix('.csv').exists():sys.exit('Choose a new output path')
 with args.csv.open(encoding='utf-8-sig') as f:
  records=list(csv.DictReader(f))
 if args.highlights:
  from starts import check_highlights
  try:
   check_highlights(src,records,*args.highlights)
  except (OSError,KeyError,TypeError,ValueError) as exc:
   p.error(str(exc))
 elif not args.excerpt:
  named_highlight=any('集锦' in path.stem or 'highlight' in path.stem.lower() for path in (args.csv,dst))
  highlight_table=records and ('全回合编号' in records[0] or '集锦开始' in records[0])
  if named_highlight or highlight_table:
   p.error('Highlights require --highlights FULL_CSV STARTS_DIR. Use --excerpt only for explicitly requested partial points.')
 cuts=[(float(r['start']),float(r['end'])) for r in records]
 labels=[r.get('point') or r.get('回合编号') or r.get('全回合编号') or str(i) for i,r in enumerate(records)]
 import itertools
 blocks=[(key,len(list(block))) for key,block in itertools.groupby(labels)]
 if len({key for key,n in blocks})!=len(blocks):sys.exit('Keep all segments of a point together')
 ordered=sorted(cuts) if args.highlights else cuts
 if not cuts or any(not 0<=s<e or not math.isfinite(e) or round((e-s)*args.fps)<2 for s,e in cuts):
  sys.exit('Invalid cuts')
 if any(current[0]<previous[1] for previous,current in zip(ordered,ordered[1:])):
  sys.exit('Overlapping or out-of-order cuts')
 ff=os.environ.get('FF') or shutil.which('ffmpeg')
 if not ff:
  import imageio_ffmpeg
  ff=imageio_ffmpeg.get_ffmpeg_exe()
 fps=args.fps
 base=[ff,'-nostdin','-v','error','-y']
 duration=source_info(ff,src)
 encoder=video_encoder(ff,args)
 tag=['-tag:v','hvc1'] if 'libx265' in encoder else []
 print('Encoding',' '.join(encoder),flush=True)
 root=args.cache.resolve();root.mkdir(parents=True,exist_ok=True)
 overlays=[None]*len(cuts)
 if args.scoreboard:
  from scorecards import prepare
  if any(not (r.get('point') or r.get('回合编号') or r.get('全回合编号')) for r in records):
   sys.exit('Explicit point IDs required for scoreboard')
  overlays=prepare(args,src,blocks,root)
 stat=src.stat();key=str(('video-only-gop8',src,stat.st_size,stat.st_mtime_ns,fps,encoder))
 def make(item):
  (s,e),overlay=item
  frames=round((e-s)*fps);length=frames/fps
  signature=f'{key} {s} {frames}'
  if overlay:
   normal,final=overlay
   signature+=' scoreboard-v3 '+normal[1]
   if final:
    tail=round(args.score_tail*fps)
    if not 0<tail<frames:raise ValueError('Check --score-tail against final segment')
    signature+=f' {final[1]} {tail}'
  sh=hashlib.sha256(signature.encode()).hexdigest()[:20]
  path=root/(sh+'.mov')
  if not path.exists():
   tmp=path.with_suffix('.tmp.mov')
   vf=f'fps={fps}:start_time=0,tpad=stop_mode=clone:stop_duration=0.1,trim=end_frame={frames},format=yuv420p'
   inputs=['-ss',str(s),'-threads','4','-t',str(length+.12),'-i',str(src)]
   filters=['-map','0:v:0','-vf',vf]
   if overlay:
    inputs+=['-i',str(normal[0])]
    position='overlay=main_w*0.025:main_h*0.037:repeatlast=1'
    graph=f'[0:v]{vf}[clip];[clip][1:v]{position}'
    if final:
     inputs+=['-i',str(final[0])]
     graph+=f":enable='lt(n,{frames-tail})'[live];[live][2:v]{position}:enable='gte(n,{frames-tail})'"
    filters=['-filter_complex',graph+'[v]','-map','[v]']
   subprocess.run(base+inputs+filters+['-an']+encoder+['-g',str(8*fps),'-video_track_timescale','48000',str(tmp)],check=True)
   tmp.replace(path)
  return path,frames
 with ThreadPoolExecutor(args.jobs) as pool:
  parts=[]
  for j,part in enumerate(pool.map(make,zip(cuts,overlays)),1):
   parts.append(part)
   if j%20==0:print(j,len(cuts),flush=True)
 concat=root/'list.txt';meta=root/'chapters.ffmeta'
 cur=0;rows=[]
 with concat.open('w') as f,meta.open('w') as m:
  m.write(';FFMETADATA1\n')
  pos=0
  for j,(key,count) in enumerate(blocks,1):
   ident=key if args.scoreboard or args.highlights else j
   label='热身回合' if j<=args.warmup else '回合'
   begin=cur
   for idx in range(pos,pos+count):
    path,n=parts[idx]
    s,e=cuts[idx]
    f.write(f"file '{path.name}'\n")
    rows.append([ident,label,stamp(cur/fps),stamp((cur+n)/fps),stamp(s),stamp(e),round(n/fps,3),s,e])
    cur+=n
   pos+=count
   number=str(ident) if args.scoreboard or args.highlights else f'{j:03d}'
   if '\n' in number or '\r' in number:raise ValueError('Single-line ID required')
   number=''.join(('\\' if ch in '\\;#=' else '')+ch for ch in number)
   m.write(f'[CHAPTER]\nTIMEBASE=1/{fps}\nSTART={begin}\nEND={cur}\ntitle={label} {number}\n')
 tmp=root/'joined.mp4'
 # One continuous audio decode keeps cuts independent of AAC seek preroll.
 import numpy as np
 pcm=args.pcm or root/'decoded.s16'
 if not args.pcm:
  subprocess.run(base+['-i',str(src),'-vn','-af','aresample=48000:async=1:first_pts=0','-ac','2','-f','s16le',str(pcm)],check=True)
 audio=root/'edited.s16'
 with pcm.open('rb') as inp,audio.open('wb') as out:
  for (s,e),(_,n) in zip(cuts,parts):
   inp.seek(round(s*48000)*4)
   size=n*(48000//fps)*4
   raw=inp.read(size)
   if len(raw)+192000<size: raise ValueError('Audio shorter than cuts')
   buf=np.frombuffer(raw.ljust(size,b'\0'),'<i2').reshape(-1,2).copy()
   ramp=np.linspace(0,1,min(len(buf)//2,700))[:,None]
   buf[:len(ramp)]=(buf[:len(ramp)]*ramp)
   buf[-len(ramp):]=(buf[-len(ramp):]*ramp[::-1])
   out.write(buf.tobytes())
 subprocess.run(base+['-f','concat','-safe','1','-i',str(concat),'-i',str(meta),'-f','s16le','-ar','48000','-ac','2','-i',str(audio),'-map','0:v:0','-map','2:a:0','-map_chapters','1','-c:v','copy']+tag+['-c:a','aac','-b:a','192k','-movflags','+faststart',str(tmp)],check=True)
 audio.unlink()
 if not args.pcm: pcm.unlink()
 dst.parent.mkdir(exist_ok=True,parents=True);shutil.move(tmp,dst)
 with dst.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow(['回合编号','类型','成片开始','成片结束','原片开始','原片结束','时长（秒）','start','end']);w.writerows(rows)
 print(len(blocks),"chapters",len(rows),"clips",stamp(cur/fps),cur,'frames',dst)
 size=dst.stat().st_size
 print(f'Output {size/1e6:.2f} MB, {size*60*fps/cur/1e6:.2f} MB/min')
 if duration:
  ratio=size*duration*fps/(cur*stat.st_size)
  print(f'Source {stat.st_size*60/duration/1e6:.2f} MB/min, output/source per minute {ratio:.2f}x')
  if ratio>1.25 or (cur/fps<duration and size>=stat.st_size):
   print('Review storage: compare a higher CRF on fast action and check ball detail before delivery.')
if __name__=='__main__':render()
