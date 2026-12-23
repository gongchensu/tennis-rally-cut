"""Source-time start review for tennis cuts. Never infer a serve from timing alone."""
import argparse,csv,hashlib,math,os,shutil,subprocess
from pathlib import Path
from concurrent.futures import ThreadPoolExecutor
import cv2
import numpy as np

def foreground(img):
    # A player walking past the lens produces a large change at the
    # very bottom of the full view. This is a review flag only.
    tiles=img.reshape(2,204,8,206,3).transpose(0,2,1,3,4).reshape(16,204,206,3)
    front=tiles[:,167:204].astype(np.int16)
    return float(np.max(np.mean(np.max(np.abs(front[2:]-front[:-2]),axis=3)>32,axis=(1,2))))

def issue(r,s,e):
    if r.get('flag') not in ('foreground','normal'):return 'missing start screen'
    if r.get('flag')=='foreground' and not (r.get('context') or '').strip():
        return 'verify foreground movement and both players'
    if r.get('action') not in ('serve','underarm','practice_feed'):
        return 'unconfirmed start or ball return'
    if r.get('action')=='practice_feed' and r.get('kind')=='retry':
        return 'feed cannot establish a fault'
    if r.get('server') not in ('near','far') or not (r.get('evidence') or '').strip():
        return 'missing server or evidence'
    try:
        release,hit=map(float,(r['release_s'],r['hit_s']))
    except (ValueError,KeyError,TypeError):
        return 'missing release or contact time'
    if not (s<=release<hit<e):return 'release and contact must be inside this clip in order'
    if r.get('direction')!='toward_receiver':return 'verify direction off racket'
    if r.get('status')!='ok':return 'pending'
    return ''

def point_id(row):
    return row.get('point') or row.get('回合编号') or row.get('全回合编号')

def review_id(source, point, start, end, next_start):
    stat = source.stat()
    signature = (str(source.resolve()), stat.st_size, stat.st_mtime_ns)
    data = (signature, point, start, end, next_start)
    return hashlib.sha256(repr(data).encode()).hexdigest()[:20]

def point_segments(rows):
    groups = {}
    previous = None
    for row in rows:
        point = point_id(row)
        if not point or not point.strip():
            raise ValueError('Highlights require original point IDs')
        if point != previous and point in groups:
            raise ValueError(f'Keep all serves of point {point} together')
        start, end = float(row['start']), float(row['end'])
        segments = groups.setdefault(point, [])
        if not 0 <= start < end or not math.isfinite(end) or (segments and start < segments[-1][1]):
            raise ValueError(f'Invalid segment order or times for point {point}')
        segments.append((start, end))
        previous = point
    if not groups:
        raise ValueError('No points')
    return groups

def check_highlights(source, rows, full_cuts, folder):
    """Check the actual edit against reviewed serves and the complete point list."""
    selected = point_segments(rows)
    with full_cuts.open(encoding='utf-8-sig') as f:
        full = point_segments(csv.DictReader(f))
    review_file = folder / 'starts.csv'
    with review_file.open(encoding='utf-8-sig') as f:
        reviews = {r['id']: r for r in csv.DictReader(f)}
    errors = []
    for point, segments in selected.items():
        expected = full.get(point, [])
        if len(segments) != len(expected):
            errors.append(f'{point}: expected {len(expected)} segments, got {len(segments)}')
            continue
        for i, (start, end) in enumerate(segments):
            original_start, original_end = expected[i]
            next_start = segments[i+1][0] if i+1 < len(segments) else None
            key = review_id(source, point, start, end, next_start)
            review = reviews.get(key, {})
            problem = issue(review, start, end)
            if start > original_start + 0.000001 or end < original_end - 0.000001:
                problem = 'cut excludes part of the full segment'
            elif not problem and review['action'] not in ('serve', 'underarm'):
                problem = 'match highlights require a verified serve'
            elif not problem and float(review['release_s']) - start < 0.299999:
                problem = 'keep 0.3 seconds before ball release'
            if problem:
                errors.append(f'{point}@{start}: {problem}')
    if errors:
        raise ValueError('Incomplete highlights: ' + ', '.join(errors))

def panel(ff,src,s,e):
    # Far baseline enlarged over the whole court. Include the toss above the head.
    raw=subprocess.check_output([ff,'-nostdin','-v','error','-threads','2','-ss',str(s),'-i',str(src),'-an','-vf','fps=10:start_time=0,scale=960:540:flags=bilinear','-frames:v','31','-pix_fmt','bgr24','-f','rawvideo','-'])
    z=np.frombuffer(raw,'u1').reshape(-1,540,960,3)
    tiles=[]
    for k in (0,4,7,9,11,12,13,14,15,16,17,18,20,23,26,30):
        if k<len(z):
            a=z[k]
            tile=np.vstack([cv2.resize(a[192:310,342:618],(206,88),interpolation=cv2.INTER_AREA),
                            cv2.resize(a,(206,116),interpolation=cv2.INTER_AREA)])
        else:tile=np.zeros((204,206,3),'u1')
        if s+k/10>=e:tile[:,:3]=(0,0,255)
        cv2.putText(tile,f'{s+k/10:.2f}',(2,13),0,.40,(0,240,255),1)
        tiles.append(tile)
    return np.vstack([np.hstack(tiles[i:i+8]) for i in (0,8)])

def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('cuts',type=Path)
    p.add_argument('folder',type=Path)
    p.add_argument('--check',action='store_true')
    p.add_argument('--full-cuts',type=Path,help='Check every highlight against complete source points')
    p.add_argument('--jobs',type=int,default=3)
    p.add_argument('--points',nargs='+',help='Limit review to these points')
    a=p.parse_args()
    with a.cuts.open(encoding='utf-8-sig') as f:rows=list(csv.DictReader(f))
    if a.full_cuts:
        if not a.check or a.points:
            p.error('--full-cuts requires --check on the entire selection')
        try:
            check_highlights(a.source, rows, a.full_cuts, a.folder)
        except (OSError, KeyError, TypeError, ValueError) as exc:
            p.error(str(exc))
        print(len(rows), 'verified highlight segments')
        return
    labels=[point_id(r) or str(i+1) for i,r in enumerate(rows)]
    if not labels:p.error('No clips')
    subset=set(a.points or labels)
    if subset-set(labels):p.error('Unknown point')
    dst=a.folder
    dst.mkdir(parents=True,exist_ok=True)
    file=dst/'starts.csv'
    old={}
    if file.exists():
        with file.open(encoding='utf-8-sig') as f:old={r['id']:r for r in csv.DictReader(f)}
    check=[];active=[];missing=[]
    for i,r in enumerate(rows):
        j=labels[i]
        s,e=float(r['start']),float(r['end'])
        if not math.isfinite(e) or not 0<=s<e:p.error('Invalid cut')
        nxt=float(rows[i+1]['start']) if i+1<len(rows) and labels[i+1]==j else None
        kind='retry' if nxt is not None else 'last'
        key=review_id(a.source,j,s,e,nxt)
        rec=dict(old.get(key,dict(status='pending')))
        rec.update(id=key,point=j,kind=kind,start=s,end=e,image=key+'.jpg')
        if j in subset:
            problem=issue(rec,s,e)
            if problem:
                missing.append(f'{j}@{s} {problem}')
                if rec['status']=='ok':rec['status']='pending'
            check.append(rec)
        active.append(rec)
    if a.check:
        if missing:p.error(f'{len(missing)} unresolved starts: '+', '.join(missing[:10]))
        print(len(check),'verified starts', 'partial' if a.points else 'full list')
        return
    ff=os.getenv('FF') or shutil.which('ffmpeg')
    if not ff:
        import imageio_ffmpeg
        ff=imageio_ffmpeg.get_ffmpeg_exe()
    def make(rec):
        target=dst/rec['image']
        if not target.is_file():
            im=panel(ff,a.source,rec['start'],rec['end'])
            if not cv2.imwrite(str(target),im,[1,92]):raise OSError(target)
        if not rec.get('flag'):
            rec['flag']='foreground' if foreground(cv2.imread(str(target)))>.20 else 'normal'
        if issue(rec,rec['start'],rec['end']) and rec['status']=='ok':rec['status']='pending'
    cv2.setNumThreads(1)
    with ThreadPoolExecutor(a.jobs) as pool:list(pool.map(make,check))
    tmp=file.with_suffix('.tmp')
    with tmp.open('w',encoding='utf-8-sig',newline='') as f:
        w=csv.DictWriter(f,fieldnames='id point kind start end image flag context action server release_s hit_s direction evidence status'.split())
        w.writeheader();w.writerows(active)
    tmp.replace(file)
    print(len(check),'screened,',sum(bool(issue(r,r['start'],r['end'])) for r in check),'unresolved',file)
    print('Review foreground first:', [r['point']+'@'+str(r['start']) for r in check if r['flag']=='foreground'])
if __name__=='__main__':main()
