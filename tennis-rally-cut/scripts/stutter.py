"""Flag source timestamp gaps and optionally frozen frames in a matching CFR rough cut."""
import argparse, csv, os, shutil, subprocess
from pathlib import Path
from fractions import Fraction
import numpy as np

def timestamps(ff, source):
    cmd = [ff, '-nostdin', '-v', 'error', '-i', str(source), '-map', '0:v:0',
           '-c:v', 'copy', '-f', 'framecrc', '-']
    pts = []
    with subprocess.Popen(cmd, stdout=subprocess.PIPE, text=True) as proc:
        for line in proc.stdout:
            if line.startswith('#tb 0:'):
                unit = float(Fraction(line.split(':')[1].strip()))
            elif line.startswith('0,'):
                pts.append(int(line.split(',')[2]))
    if proc.returncode or len(pts) < 2:
        raise ValueError('Cannot parse video timestamps')
    return np.sort(pts) * unit

def repeats(ff, rough, lengths):
    import cv2
    cmd = [ff, '-nostdin', '-v', 'error', '-xerror', '-i', str(rough), '-an',
           '-vf', 'scale=384:216:flags=fast_bilinear,format=gray',
           '-fps_mode', 'passthrough', '-f', 'rawvideo', '-']
    result = []
    with subprocess.Popen(cmd, stdout=subprocess.PIPE) as proc:
        for count in lengths:
            prev = None
            run = longest = pos = 0
            for i in range(count):
                frame = proc.stdout.read(384*216)
                if len(frame) != 384*216:
                    raise ValueError('Rough cut too short. Check cut list and fps.')
                x = np.frombuffer(frame,np.uint8).reshape(216,384)[43:211,28:-28]
                if prev is not None:
                    diff = cv2.absdiff(x, prev)
                    same = cv2.countNonZero(cv2.threshold(diff,8,255,cv2.THRESH_BINARY)[1]) < 15
                    run = run+1 if same else 0
                    if run > longest:
                        longest, pos = run, i-run
                prev = x
            result.append((longest,pos))
        if proc.stdout.read(1):
            proc.kill()
            raise ValueError('Rough cut too long. Check cut list and fps.')
    if proc.returncode:
        raise ValueError('Rough cut decode failed')
    return result

def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('source',type=Path)
    p.add_argument('cuts',type=Path)
    p.add_argument('report',type=Path)
    p.add_argument('--rough',type=Path)
    p.add_argument('--fps',type=int,default=30)
    p.add_argument('--seconds',type=float,default=.20)
    args = p.parse_args()
    if args.report.exists() or args.fps < 1 or args.seconds <= 0:
        p.error('Use a new report name and positive fps/seconds')
    ff = os.environ.get('FF') or shutil.which('ffmpeg')
    if not ff:
        import imageio_ffmpeg
        ff = imageio_ffmpeg.get_ffmpeg_exe()
    with args.cuts.open(encoding='utf-8-sig') as f:
        cuts = [(float(r['start']), float(r['end'])) for r in csv.DictReader(f)]
    t = timestamps(ff, args.source)
    lengths = [round((e-s)*args.fps) for s,e in cuts]
    if not cuts or min(lengths)<2 or max(e for s,e in cuts)>t[-1]+1:
        p.error('Check source and cut ranges')
    frozen = repeats(ff,args.rough,lengths) if args.rough else [None]*len(cuts)
    flagged = []
    with args.report.open('x',newline='',encoding='utf-8-sig') as f:
        w = csv.writer(f)
        w.writerow(['index','start','end','gap_s','gap_at_source','freeze_s','freeze_at_source','review'])
        for n,((s,e),repeat) in enumerate(zip(cuts,frozen),1):
            i,j = np.searchsorted(t,[s,e])
            seg = np.r_[s,t[i:j],e]
            gaps = np.diff(seg)
            k = gaps.argmax()
            duration = repeat[0]/args.fps if repeat else 0
            flag = max(gaps[k],duration) >= args.seconds-1e-6
            if flag:
                flagged.append(n)
            w.writerow([n,s,e,round(gaps[k],4),round(seg[k],4),
                        round(duration,4) if repeat else '',
                        round(s+repeat[1]/args.fps,4) if duration else '',int(flag)])
    print(f'{len(flagged)}/{len(cuts)} candidates',flagged[:40],args.report)
if __name__ == '__main__':
    main()
