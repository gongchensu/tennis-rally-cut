"""Render frame-aligned cuts from start,end CSV. Cache lossless audio segments for revisions."""
import argparse,csv,os,sys,shutil,subprocess,hashlib,math
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
def stamp(s):
 ms=round(s*1000)
 return f'{ms//3600000:02d}:{ms//60000%60:02d}:{ms//1000%60:02d}.{ms%1000:03d}'
def render():
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('source',type=Path);p.add_argument('csv',type=Path);p.add_argument('output',type=Path)
 p.add_argument('--warmup',type=int,default=0,help='Number of opening practice rallies')
 p.add_argument('--pcm',type=Path,help='Optional predecoded 48k stereo signed 16-bit little endian')
 p.add_argument('--cache',type=Path,default=Path('parts'))
 p.add_argument('--fps',type=int,default=30,choices=(24,25,30,48,50,60))
 p.add_argument('--jobs',type=int,default=3);p.add_argument('--bitrate',default='10M')
 p.add_argument('--cpu',action='store_true')
 args=p.parse_args()
 src=args.source.resolve(strict=True);dst=args.output.resolve()
 if dst.exists() or dst.with_suffix('.csv').exists():sys.exit('Choose a new output path')
 ff=os.environ.get('FF') or shutil.which('ffmpeg')
 if not ff:
  import imageio_ffmpeg
  ff=imageio_ffmpeg.get_ffmpeg_exe()
 fps=args.fps
 base=[ff,'-nostdin','-v','error','-y']
 use_hw=sys.platform=='darwin' and not args.cpu
 encoder=['-c:v','h264_videotoolbox','-b:v',args.bitrate,'-bf','0'] if use_hw else ['-c:v','libx264','-preset','veryfast','-crf','17','-bf','0','-threads','4']
 root=args.cache.resolve();root.mkdir(parents=True,exist_ok=True)
 with args.csv.open(encoding='utf-8-sig') as f:
  records=list(csv.DictReader(f))
  cuts=[(float(r['start']),float(r['end'])) for r in records]
  labels=[r.get('point') or r.get('回合编号') or str(i) for i,r in enumerate(records)]
  import itertools
  blocks=[(key,len(list(block))) for key,block in itertools.groupby(labels)]
  if len({key for key,n in blocks})!=len(blocks):sys.exit('Keep all segments of a point together')
 if not cuts or any(not(0<=s<e and math.isfinite(e)) or round((e-s)*fps)<2 or (j and s<cuts[j-1][1]) for j,(s,e) in enumerate(cuts)):sys.exit('Invalid or overlapping cuts')
 stat=src.stat();key=str((src,stat.st_size,stat.st_mtime_ns,fps,encoder))
 def make(item):
  s,e=item
  frames=round((e-s)*fps);length=frames/fps
  sh=hashlib.sha256(f'{key} {s} {frames}'.encode()).hexdigest()[:20]
  path=root/(sh+'.mov')
  if not path.exists():
   tmp=path.with_suffix('.tmp.mov')
   vf=f'fps={fps}:start_time=0,tpad=stop_mode=clone:stop_duration=0.1,trim=end_frame={frames},format=yuv420p'
   af=f'aresample=48000:async=1:first_pts=0,apad,atrim=end_sample={frames*(48000//fps)},afade=in:d=0.012,afade=out:st={length-.022:.6f}:d=0.022'
   subprocess.run(base+['-ss',str(s),'-threads','4','-t',str(length+.12),'-i',str(src),'-map','0:v:0','-map','0:a:0','-vf',vf,'-af',af]+encoder+['-g',str(2*fps),'-video_track_timescale','48000','-c:a','pcm_s16le','-ac','2',str(tmp)],check=True)
   tmp.replace(path)
  return path,frames
 with ThreadPoolExecutor(args.jobs) as pool:
  parts=[]
  for j,part in enumerate(pool.map(make,cuts),1):
   parts.append(part)
   if j%20==0:print(j,len(cuts),flush=True)
 concat=root/'list.txt';meta=root/'chapters.ffmeta'
 cur=0;rows=[]
 with concat.open('w') as f,meta.open('w') as m:
  m.write(';FFMETADATA1\n')
  pos=0
  for j,(_,count) in enumerate(blocks,1):
   label='热身回合' if j<=args.warmup else '回合'
   begin=cur
   for idx in range(pos,pos+count):
    path,n=parts[idx]
    s,e=cuts[idx]
    f.write(f"file '{path.name}'\n")
    rows.append([j,label,stamp(cur/fps),stamp((cur+n)/fps),stamp(s),stamp(e),round(n/fps,3),s,e])
    cur+=n
   pos+=count
   m.write(f'[CHAPTER]\nTIMEBASE=1/{fps}\nSTART={begin}\nEND={cur}\ntitle={label} {j:03d}\n')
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
 subprocess.run(base+['-f','concat','-safe','1','-i',str(concat),'-i',str(meta),'-f','s16le','-ar','48000','-ac','2','-i',str(audio),'-map','0:v:0','-map','2:a:0','-map_chapters','1','-c:v','copy','-c:a','aac','-b:a','224k','-movflags','+faststart',str(tmp)],check=True)
 audio.unlink()
 if not args.pcm: pcm.unlink()
 dst.parent.mkdir(exist_ok=True,parents=True);shutil.move(tmp,dst)
 with dst.with_suffix('.csv').open('w',encoding='utf-8-sig',newline='') as f:
  w=csv.writer(f);w.writerow(['回合编号','类型','成片开始','成片结束','原片开始','原片结束','时长（秒）','start','end']);w.writerows(rows)
 print(len(blocks),"chapters",len(rows),"clips",stamp(cur/fps),cur,'frames',dst)
if __name__=='__main__':render()
