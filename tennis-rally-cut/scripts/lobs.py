"""Screen every boundary for high balls including apexes along the upper edge."""
import argparse,csv,os,shutil,subprocess,hashlib
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np

def high_ball(frames,pivot):
    # Allow the ball to slow down, touch the upper edge or reverse direction.
    z=frames[:,:195]
    pts=[]
    for i,im in enumerate(z):
        if abs(i-pivot)>13:continue
        yellow=cv2.inRange(cv2.cvtColor(im,cv2.COLOR_BGR2HSV),(18,36,126),(58,255,255))
        diff=cv2.absdiff(im,z[(i+10)%len(z)])
        yellow[diff[:,:,1]<22]=0
        for x,y,w,h,a in cv2.connectedComponentsWithStats(yellow)[2][1:]:
            if 2<=a<=145 and w<=20 and h<=20:
                pts.append((i,float(x+w/2),float(y+h/2)))
    for i,x,y in pts:
        if abs(i-pivot)>5:continue
        near=[(j,u,v) for j,u,v in pts if abs(j-i)<=7 and
              (u-x)**2+(v-y)**2<=(2+abs(j-i)*22)**2]
        if len(set(j for j,_,_ in near))<5:continue
        if min(j for j,_,_ in near)>pivot or max(j for j,_,_ in near)<pivot-1:continue
        if max(abs(v-y) for j,u,v in near)>=6:return True
    return False

def examine(ff,src,t,path):
    before=min(18,int(t*30))
    raw=subprocess.check_output([ff,'-nostdin','-v','error','-threads','2','-ss',str(t-before/30),'-i',str(src),'-an','-vf','fps=30:start_time=0,scale=960:540:flags=bilinear,crop=960:196:0:0','-frames:v',str(before+18),'-pix_fmt','bgr24','-f','rawvideo','-'])
    z=np.frombuffer(raw,'u1').reshape(-1,196,960,3)
    if len(z)<=before+5:return 'short'
    if not high_ball(z,before):return 'clear'
    proof(ff,src,t,path)
    return 'high'

def proof(ff,src,t,path):
    raw=subprocess.check_output([ff,'-nostdin','-v','error','-threads','2','-ss',str(max(0,t-.5)),'-i',str(src),'-an','-vf','fps=6:start_time=0,scale=384:216','-frames:v','24','-pix_fmt','bgr24','-f','rawvideo','-'])
    z=np.frombuffer(raw,'u1').reshape(-1,216,384,3)
    tiles=np.zeros((24,216,384,3),np.uint8)
    tiles[:len(z)]=z
    for i,a in enumerate(tiles):
        if i==3:a[:,:3]=(0,160,255)
        cv2.putText(a,f'{max(0,t-.5)+i/6:.2f}',(5,210),0,.45,(0,235,255),1)
    if not cv2.imwrite(str(path),np.vstack([np.hstack(tiles[i:i+4]) for i in range(0,24,4)]),[1,94]):raise OSError(path)

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path);p.add_argument('cuts',type=Path);p.add_argument('folder',type=Path)
    p.add_argument('--jobs',type=int,default=3)
    p.add_argument('--check',action='store_true')
    a=p.parse_args()
    ff=os.environ.get('FF') or shutil.which('ffmpeg')
    if not ff:
        import imageio_ffmpeg
        ff=imageio_ffmpeg.get_ffmpeg_exe()
    cv2.setNumThreads(1)
    with a.cuts.open(encoding='utf-8-sig') as f:rows=list(csv.DictReader(f))
    if not rows:p.error('No cuts')
    a.folder.mkdir(exist_ok=True,parents=True)
    report=a.folder/'lobs.csv'
    st=a.source.stat()
    sig=(str(a.source.resolve()),st.st_size,st.st_mtime_ns,'lob1')
    old={}
    if report.exists():
        with report.open(encoding='utf-8-sig') as f:old={r['id']:r for r in csv.DictReader(f)}
    def scan(r):
        j=r.get('point') or r.get('回合编号')
        t=float(r['end'])
        key=hashlib.sha256(repr((sig,j,float(r['start']),t)).encode()).hexdigest()[:20]
        if key in old:return old[key]
        if a.check:p.error(f'Missing screen {j}@{t}')
        path=a.folder/(key+'.jpg')
        tag=examine(ff,a.source,t,path)
        return dict(id=key,point=j,end=t,flag=tag,image=path.name if tag=='high' else '',resolution='',evidence='')
    if a.check:result=list(map(scan,rows))
    else:
        with ThreadPoolExecutor(a.jobs) as pool:result=list(pool.map(scan,rows))
        tmp=report.with_suffix('.tmp')
        with tmp.open('w',encoding='utf-8-sig',newline='') as f:
            w=csv.DictWriter(f,fieldnames=list(result[0]));w.writeheader();w.writerows(result)
        tmp.replace(report)
    flagged=[str(r['point'])+'@'+str(r['end']) for r in result if r['flag']!='clear' and
             (r['resolution'] not in ('unrelated','result_visible') or not r['evidence'].strip())]
    print(len(result),'cut screens. Pending:',flagged)
    if a.check and flagged:p.error('Review unresolved high balls')
if __name__=='__main__':main()
