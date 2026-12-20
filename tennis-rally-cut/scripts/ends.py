"""Inspect both players around each cut. Motion selects views, never approves a point."""
from pathlib import Path
import argparse, csv, os, subprocess, shutil, hashlib
from concurrent.futures import ThreadPoolExecutor
import cv2, numpy as np
from flight import screen, trajectory, boundary_issue, REVIEW_FIELDS

def classify(frames, pivot):
    counts=[]
    for j in range(max(2,pivot-3), min(len(frames),pivot+14)):
        d=cv2.absdiff(frames[j],frames[j-2]).max(axis=2)
        counts.append([int((d[y:b,x:r]>32).sum()) for y,b,x,r in
                       [(85,124,315,645),(125,180,220,740),(180,360,0,960)]])
    far,net,base=map(int,np.median(counts,axis=0)) if counts else (0,0,0)
    if len(counts)<17: tag='short'
    elif base<160: tag='net' if net>160 or far>135 else 'offscreen'
    elif base>9000: tag='close'
    elif net>900 and far>240: tag='both'
    else: tag='court'
    return tag,far,net,base

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('cuts',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--jobs',type=int,default=3)
    p.add_argument('--check',action='store_true',help='Require a reviewed reason for every current boundary')
    p.add_argument('--lookback',type=float,default=18,help='Seconds before cut to inspect for dead time')
    selection=p.add_mutually_exclusive_group()
    selection.add_argument('--points',nargs='+',help='Review all segments of these points, including retries')
    selection.add_argument('--end-points',nargs='+',help='Local revision only. Select final boundaries by point ID')
    args=p.parse_args()
    if not np.isfinite(args.lookback) or args.lookback<2: p.error('Look back at least 2 seconds')
    with args.cuts.open(encoding='utf-8-sig') as f: rows=list(csv.DictReader(f))
    if not rows: p.error('Empty cut list')
    labels=[r.get('point') or r.get('回合编号') or str(i+1) for i,r in enumerate(rows)]
    dst=args.folder
    dst.mkdir(exist_ok=True,parents=True)
    indices=list(range(len(rows)))
    report=dst/'review.csv'
    if args.end_points or args.points:
        selected=set(args.end_points or args.points)
        if selected-set(labels): p.error('Unknown point IDs: '+', '.join(sorted(selected-set(labels))))
        indices=[i for i,k in enumerate(labels) if k in selected and
                 (args.points or i+1==len(labels) or labels[i+1]!=k)]
        suffix=hashlib.sha256(repr(sorted(selected)).encode()).hexdigest()[:10]
        dst=dst/(('points-' if args.points else 'partial-')+suffix)
        dst.mkdir(exist_ok=True)
        report=dst/'review.csv'
    stat=args.source.stat()
    source=(str(args.source.resolve()),stat.st_size,stat.st_mtime_ns)
    def identity(i):
        s,e=float(rows[i]['start']),float(rows[i]['end'])
        same=i+1<len(rows) and labels[i]==labels[i+1]
        nxt=float(rows[i+1]['start']) if i+1<len(rows) else None
        key=hashlib.sha256(repr(('full-height-1',source,s,e,nxt,labels[i],same)).encode()).hexdigest()[:20]
        return key,labels[i],'serve' if same else 'end',s,e,nxt
    old={}
    if report.exists():
        with report.open(encoding='utf-8-sig') as f: old={r['id']:r for r in csv.DictReader(f)}
    if args.check:
        missing=[]
        for i in indices:
            key,point,kind,s,e,_=identity(i)
            r=old.get(key,{})
            issue=boundary_issue(dict(r,kind=kind),s,e)
            if r.get('trajectory')!=f'path-{key}.jpg' or not (dst/f'path-{key}.jpg').is_file():
                issue='trajectory image missing'
            if not issue and (r.get('status')!='ok' or not (r.get('evidence') or '').strip()):
                issue='unreviewed'
            if issue: missing.append(f'{point}/{kind} {issue}')
        if missing: p.error(f'{len(missing)} unconfirmed cuts: '+', '.join(missing[:20]))
        print(len(indices),'verified boundaries', 'partial (ends only)' if args.end_points else ('partial (all segments)' if args.points else 'full list'))
        return
    ff=os.getenv('FF') or shutil.which('ffmpeg')
    if not ff:
        import imageio_ffmpeg
        ff=imageio_ffmpeg.get_ffmpeg_exe()
    def row(i):
        key,point,kind,s,t,nxt=identity(i)
        # Keep the 10 fps grid aligned to the cut even for short clips.
        available=min(args.lookback,t-s)
        start=max(0,t-int(round(available*10))/10)
        pivot=round((t-start)*10)
        src=subprocess.check_output([ff,'-nostdin','-v','error','-threads','3','-ss',str(start),'-i',str(args.source),'-an','-vf','fps=10:start_time=0,scale=960:540:flags=bilinear','-frames:v',str(pivot+81),'-f','rawvideo','-pix_fmt','bgr24','-'])
        full=np.frombuffer(src,np.uint8).reshape(-1,540,960,3)
        frames=full[:,172:532]
        if len(frames)<=pivot: raise RuntimeError(f'No cut frame at {t}')
        tag,far,net,base=classify(frames,pivot)
        def tile(dt,detail):
            j=pivot+dt
            im=frames[j] if 0<=j<len(frames) else np.zeros_like(frames[0])
            if detail: a=im[32:212,230:730].copy()
            else: a=cv2.resize(full[j] if 0<=j<len(full) else np.zeros_like(full[0]),(272,153),interpolation=cv2.INTER_AREA)
            if dt==0: a[:,:3]=(0,170,255)
            if nxt is not None and t+dt/10>=nxt: a[:3]=(55,200,65)
            cv2.putText(a,point+(' S' if kind=='serve' else '')+f' {dt/10:+.1f}',(5,14),0,.41,(0,220,255),1)
            return a
        sheet=np.vstack([np.hstack([tile(d,False) for d in group]) for group in
                   ([-16,-8,-3,0,3,6],[9,12,15,18,22,26],[30,35,40,48,55,80])])
        # Look backward to the last live exchange, not just beyond the proposed cut.
        earlier=[round(d) for d in np.linspace(-pivot,-min(pivot,3),12)]
        strip=np.hstack([cv2.resize(tile(d,False),(160,90),interpolation=cv2.INTER_AREA)
                         for d in earlier])
        detail=dst/f'detail-{key}.jpg'
        # Compare the last retained frame sample with the follow-through
        # even when most movement came from the near player.
        grid=np.vstack([np.hstack([tile(d,True) for d in group]) for group in
              ([-8,-5,-3,-2],[-1,0,1,2],[3,4,5,6],[8,10,13,16],[20,25,32,42])])
        if not cv2.imwrite(str(detail),grid): raise RuntimeError(str(detail))
        prev=old.get(key,{})
        flight_file=dst/f'flight-{key}.jpg'
        path=dst/f'path-{key}.jpg'
        trajectory(ff,args.source,t,path)
        state=screen(ff,args.source,t,flight_file)
        info=[state,flight_file.name if state in ('motion','high') else '',
              prev.get('outcome',''),prev.get('event_s',''),prev.get('ball_evidence',''),
              prev.get('continuation',''),prev.get('after_evidence',''),
              prev.get('response',''),prev.get('resolved_s',''),prev.get('response_evidence','')]
        # Never display an unverified legacy decision as approved.
        status=prev.get('status','pending')
        info+=[path.name]+[prev.get(k,'') for k in REVIEW_FIELDS]
        if boundary_issue(dict(prev,flight=state,kind=kind),s,t) or not prev.get('evidence','').strip():
            status='pending'
        return sheet,strip,[key,point,kind,s,t,tag,far,net,base,detail.name,
                      status,prev.get('evidence','')]+info
    cv2.setNumThreads(1)
    result=[]
    with ThreadPoolExecutor(args.jobs) as pool:
        for i in range(0,len(indices),7):
            batch=list(pool.map(row,indices[i:i+7]))
            file=dst/f'ends-{i//7:03}.jpg'
            if not cv2.imwrite(str(file),np.vstack([a for a,strip,r in batch])): raise RuntimeError(str(file))
            tails=dst/f'tails-{i//7:03}.jpg'
            if not cv2.imwrite(str(tails),np.vstack([b for a,b,r in batch])): raise RuntimeError(str(tails))
            result.extend(r+[file.name,tails.name] for a,strip,r in batch)
    tmp=report.with_suffix('.tmp')
    with tmp.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.writer(f)
        w.writerow('id point kind start end focus far net baseline detail status evidence flight flight_image outcome event_s ball_evidence continuation after_evidence response resolved_s response_evidence trajectory'.split()+REVIEW_FIELDS+['overview','tails'])
        w.writerows(result)
    tmp.replace(report)
    print(len(result),'cuts,',sum(r[10]!='ok' for r in result),'pending',report)
if __name__=='__main__':main()
