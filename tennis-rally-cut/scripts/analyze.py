"""Detect and review tennis points on a fixed baseline shot. All CSV times are source seconds."""
import argparse,csv,os,subprocess,shutil,hashlib
from pathlib import Path
from engine import np,cv2,features,measure,predict
def peaks(p,threshold):
 pool=np.flatnonzero((p>=threshold)&(p>=np.roll(p,1))&(p>=np.roll(p,-1)))
 keep=[]
 for i in pool[np.argsort(-p[pool])]:
  if all(abs(i-j)>=33 for j in keep):keep.append(int(i))
 return sorted(keep)
def suggest(m,amp,level=.47):
 srv=predict(features(m,amp,'serve'),'serve')
 live=predict(features(m,amp,'live'),'live')
 smooth=np.convolve(live,np.ones(11)/11,'same')
 marks=peaks(srv,min(.32,level))
 serve=[i for i in marks if srv[i]>=level]
 out=[]; audit=[]
 for i in marks:
  j=next((s for s in serve if s>i),len(m))
  hard=min(len(m),max(i+16,j-16))
  end=next((k for k in range(i+20,hard) if smooth[k]<.39 and smooth[k:k+9].mean()<.41),hard)
  end=min(end+2,hard,len(m))
  strength=float(np.mean(live[max(0,i-4):min(len(m),i+23)]))
  tag=[]
  if srv[i]<level:tag.append('possible')
  if strength<.48:tag.append('fault?')
  if strength<.61 or end-i<32:tag.append('short')
  if end-i>260 or end>=hard:tag.append('tail')
  start=max(0,i-15)
  take=i in serve and strength>=.48 and end>start+12
  if take and out and out[-1][1]>start/10:take=False;tag.append('overlap')
  if take:out.append((start/10,end/10))
  audit.append([start/10,end/10,i/10,round(float(srv[i]),3),round(strength,3),int(take),' '.join(tag)])
 gaps=smooth.copy()
 for s,e in out:gaps[max(0,round(s*10)-20):round(e*10)+20]=0
 for a in np.flatnonzero((gaps>.53)&(np.roll(gaps,1)<=.53)):
  if np.mean(gaps[a:a+30])>.53:
   audit.append([max(0,a/10-1.5),min(len(m)/10,a/10+4),a/10,0,round(float(gaps[a]),3),0,'gap'])
 return out,sorted(audit)
def scan(source,root,offset,length,vf):
 ff=os.environ.get('FF') or shutil.which('ffmpeg')
 if not ff:
  import imageio_ffmpeg
  ff=imageio_ffmpeg.get_ffmpeg_exe()
 stat=source.stat()
 sig=hashlib.sha256(str((source.resolve(),stat.st_size,stat.st_mtime_ns,offset,length,vf)).encode()).hexdigest()[:16]
 path=root/(sig+'.npz')
 if path.exists():
  d=np.load(path)
  return d['m'],d['a'],d['v']
 cmd=[ff,'-v','error','-nostdin','-ss',str(offset)]
 if length:cmd+=['-t',str(length)]
 cmd+=['-i',str(source)]
 proc=subprocess.Popen(cmd+['-an','-vf',vf+'fps=10:start_time=0,scale=720:406:flags=fast_bilinear,crop=720:270:0:112','-pix_fmt','gray','-f','rawvideo','-'],stdout=subprocess.PIPE)
 m=[];v=[]
 while True:
  raw=proc.stdout.read(720*270*600)
  if not raw:break
  frames=np.frombuffer(raw,'u1').reshape(-1,270,720)
  m.append(measure(frames))
  v.extend(cv2.resize(f,(240,90),interpolation=cv2.INTER_AREA) for f in frames[::2])
 if proc.wait() or not m:raise RuntimeError('No video decoded')
 m=np.vstack(m);v=np.stack(v)
 audio=subprocess.check_output(cmd+['-vn','-af','aresample=8000:async=1:first_pts=0','-ac','1','-f','s16le','-'])
 a=np.frombuffer(audio,'<i2')
 a=np.abs(np.pad(a[:len(m)*800],(0,max(0,len(m)*800-len(a)))).reshape(-1,800).astype('i4')).max(1)
 np.savez(path,m=m,a=a,v=v)
 return m,a,v
def sheets(root,audit,v):
 flagged=[r for r in audit if r[-1]]
 for j in range(0,len(flagged),24):
  rows=[]
  for r in flagged[j:j+24]:
   s,e,k=r[:3]
   strip=np.hstack([v[int(np.clip(round(t*5),0,len(v)-1))] for t in [k-.45,k+.1,k+1.35,e-.4,e+1.2]])
   strip=cv2.resize(strip,(800,60),interpolation=cv2.INTER_AREA)
   label=np.zeros((60,118),'u1')
   cv2.putText(label,str(k+args.offset),(0,20),0,.48,255,1,cv2.LINE_AA)
   cv2.putText(label,r[-1][:18],(0,42),0,.35,255,1,cv2.LINE_AA)
   rows.append(np.hstack([label,strip]))
  cv2.imwrite(str(root/f'review-{j//24:02d}.jpg'),np.vstack(rows))
if __name__=='__main__':
 p=argparse.ArgumentParser(description=__doc__)
 p.add_argument('source',type=Path);p.add_argument('folder',type=Path)
 p.add_argument('--offset',type=float,default=0);p.add_argument('--length',type=float)
 p.add_argument('--level',type=float,default=.47);p.add_argument('--crop',default='',help='optional width:height:x:y with a 16:9 court')
 args=p.parse_args();root=args.folder;root.mkdir(parents=True,exist_ok=True)
 m,a,v=scan(args.source,root,args.offset,args.length,'crop='+args.crop+',' if args.crop else '')
 out,audit=suggest(m,a,args.level)
 sheets(root,audit,v)
 for name,cols,rows in [('draft',['start','end'],out),('audit',['start','end','serve','score','activity','keep','flag'],audit)]:
  with (root/(name+'.csv')).open('w',newline='') as f:
   w=csv.writer(f);w.writerow(cols)
   for r in rows:w.writerow([round(t+args.offset,3) if ix<3 else t for ix,t in enumerate(r)])
 print(len(m)/10,'seconds;',len(out),'draft clips;',sum(bool(r[-1]) for r in audit),'to inspect;',root)
