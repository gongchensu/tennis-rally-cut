"""Full-frame, short-window tennis ball screening. Candidates require visual review."""
from pathlib import Path
import subprocess
from lobs import high_ball, proof
import cv2
import numpy as np

def dots(im,bg):
    mask=cv2.inRange(cv2.cvtColor(im,cv2.COLOR_BGR2HSV),(20,36,127),(55,255,255))
    delta=cv2.absdiff(im,bg)
    mask &= cv2.threshold(cv2.max(delta[:,:,1],delta[:,:,2]),24,255,cv2.THRESH_BINARY)[1]
    stats=cv2.connectedComponentsWithStats(mask)[2][1:]
    # Reject detections on a moving body, uniform or court signage.
    blobs=[]
    changed=cv2.threshold(cv2.max(delta[:,:,1],delta[:,:,2]),28,1,cv2.THRESH_BINARY)[1]
    for x,y,w,h,a in stats:
        if not (3<=a<=135 and w<=22 and h<=22): continue
        if y<60 or y>526 or x<12 or x>948: continue
        if changed[y-9:y+h+9,x-9:x+w+9].sum()-a>65+a: continue
        blobs.append((int(x+w/2),int(y+h/2)))
    return blobs[:100]

def track(z,cut):
    # Find a moving, compact yellow-green object close to the cut. Fit
    # short constant-velocity arcs, allowing missing frames and a bounce.
    obs=[dots(im,z[(i+10)%len(z)]) for i,im in enumerate(z)]
    best=None
    for i in range(max(0,cut-7),min(cut,len(z)-4)):
        for x,y in obs[i]:
            for u,v in obs[i+2]:
                dx,dy=(u-x)/2,(v-y)/2
                if dy<3 or not 5<=np.hypot(dx,dy)<=65: continue
                pts=[]
                for j in range(max(0,i-3),min(len(obs),i+8)):
                    dt=j-i
                    dist,a,b=min((((a-x-dt*dx)**2+(b-y-dt*dy)**2,a,b) for a,b in obs[j]),default=(1e8,0,0))
                    if dist<=(2+.14*dt**2+.04*abs(dt)*np.hypot(dx,dy))**2:
                        pts.append((j,a,b))
                if len(pts)<5 or pts[0][0]>cut-1 or pts[-1][0]<cut: continue
                if max(p[1] for p in pts)-min(p[1] for p in pts)<10 and abs(dy)<6: continue
                score=(len(pts),abs(dy),abs(dx))
                if best is None or score>best[0]: best=(score,pts)
    return best[1] if best else []

def screen(ff,source,t,file):
    cut=min(18,int(t*30))
    raw=subprocess.check_output([ff,'-nostdin','-v','error','-threads','2','-ss',str(t-cut/30),'-i',str(source),'-an','-vf','fps=30:start_time=0,scale=960:540:flags=bilinear','-frames:v',str(cut+31),'-pix_fmt','bgr24','-f','rawvideo','-'])
    z=np.frombuffer(raw,'u1').reshape(-1,540,960,3)
    if len(z)<cut+5 or cut<6: return 'short'
    if high_ball(z,cut):
        proof(ff,source,t,file)
        return 'high'
    pts=track(z,cut)
    if not pts: return 'no_track'
    _,x,y=min(pts,key=lambda p:abs(p[0]-cut))
    left=max(0,min(960-416,x-208))
    top=max(0,min(540-232,y-116))
    tiles=[]
    for dt in [-8,-4,-2,-1,0,1,2,3,4,5,6,7,9,12,16,22]:
        k=cut+dt
        a=z[k,top:top+232,left:left+416].copy() if k<len(z) else np.zeros((232,416,3),np.uint8)
        if dt==0: a[:,:4]=(0,153,255)
        cv2.putText(a,f'{dt:+d}/30',(4,17),0,.5,(0,230,255),1)
        tiles.append(a)
    if not cv2.imwrite(str(file),np.vstack([np.hstack(tiles[j:j+4]) for j in range(0,16,4)])):
        raise OSError(file)
    return 'motion'

def review_issue(row,s,e):
    # Flight detection flags moving objects near the cut. Even an empty
    # screen or a distractor cannot establish when the live ball died.
    if row.get('flight') not in ('motion','short','no_track','high'):
        return 'screen missing'
    if row.get('outcome') not in ('bounce','net','second_bounce','offscreen'):
        return 'live ball outcome missing'
    if not (row.get('ball_evidence') or '').strip():
        return 'ball evidence missing'
    try:
        event=float(row['event_s'])
    except (KeyError,TypeError,ValueError):
        return 'result time missing'
    if not np.isfinite(event) or event<s:
        return 'invalid result time'
    # A valid bounce can still be followed by another stroke, especially
    # when a player steps in and the microphone misses a soft pickup.
    if row.get('continuation') == 'live':
        return 'rally continues'
    if row.get('continuation') not in ('stopped','reset','retry'):
        return 'continuation unchecked'
    if not (row.get('after_evidence') or '').strip():
        return 'post-cut evidence missing'
    if (row.get('kind') == 'serve' and row['continuation'] != 'retry') or (
            row.get('kind') == 'end' and row['continuation'] == 'retry'):
        return 'serve transition mismatch'
    # Post-cut footage can establish that play stopped without showing
    # the viewer the end of the last defensive attempt. Check both clocks.
    response=row.get('response')
    if response not in ('clear','reach','chase','obscured'):
        return 'receiver response unchecked'
    if not (row.get('response_evidence') or '').strip():
        return 'visible response evidence missing'
    anchor=event
    if response=='clear':
        if str(row.get('resolved_s','')).strip():
            return 'clear result cannot extend tail'
    else:
        try:
            resolved=float(row['resolved_s'])
        except (KeyError,TypeError,ValueError):
            return 'response time missing'
        if not np.isfinite(resolved) or resolved<s:
            return 'invalid response time'
        anchor=max(event,resolved)
    tail=e-anchor
    if tail<.40-1e-7:
        return f'early ({tail:+.3f}s)'
    if tail>.60+1e-7:
        return f'late ({tail:+.3f}s)'
    return ''


def trajectory(ff,source,t,file):
    # Full width including the sidelines. Each tile shows ten successive
    # samples, so an upward or faint return need not trigger the dot filter.
    before=min(30,int(t*30))
    cmd=[ff,'-nostdin','-v','error','-threads','2','-ss',str(t-before/30),
         '-i',str(source),'-an','-vf','fps=30:start_time=0,scale=1280:720:flags=area',
         '-frames:v',str(before+90),'-pix_fmt','gray','-f','rawvideo','-']
    tiles=[]
    with subprocess.Popen(cmd,stdout=subprocess.PIPE) as proc:
        with proc.stdout as stream:
            for start in range(-30,90,10):
                offset=max(-before,start)
                count=max(0,start+10-offset)
                raw=stream.read(count*720*1280)
                frames=np.frombuffer(raw,np.uint8).reshape(-1,720,1280)
                tile=np.zeros((360,640,3),np.uint8)
                if len(frames):
                    base=frames[len(frames)//2]
                    peak=frames.max(axis=0)
                    color=cv2.merge([base,peak,cv2.add(peak,cv2.subtract(peak,base))])
                    tile=cv2.resize(color,(640,360),interpolation=cv2.INTER_AREA)
                # The second row starts with the first excluded sample.
                if start==0: tile[:,:5]=(0,80,255)
                label=f'{t+offset/30:.3f}  {len(frames)}/10' if len(frames) else 'unavailable'
                cv2.putText(tile,label,(10,22),0,.58,(0,255,255),1,cv2.LINE_AA)
                tiles.append(tile)
        if proc.wait(): raise subprocess.CalledProcessError(proc.returncode,cmd)
    image=np.vstack([np.hstack(tiles[j:j+3]) for j in range(0,12,3)])
    if not cv2.imwrite(str(file),image,[cv2.IMWRITE_JPEG_QUALITY,95]): raise OSError(file)

REVIEW_FIELDS='last_hit_s hit_evidence last_live_s followup followup_evidence exit_edge serve_result serve_result_s serve_evidence'.split()

def boundary_issue(row,s,e):
    # Compare the final stroke with the claimed result independently of
    # the detector. A bounce preceding a pickup cannot end this rally.
    if row.get('followup') in ('return','reentry','airborne'):
        return 'follow the live ball'
    if row.get('followup')!='dead' or not (row.get('followup_evidence') or '').strip():
        return 'trajectory unchecked'
    if row.get('kind') not in ('serve','end'): return 'boundary type missing'
    try:
        hit=float(row['last_hit_s'])
        event=float(row['event_s'])
    except (KeyError,TypeError,ValueError):
        return 'stroke or result time missing'
    if not s<=hit<event<=e or not (row.get('hit_evidence') or '').strip():
        return 'verify final stroke before result'
    # From the reverse pass, record a frame where the result is still
    # undecided. Reject an earlier apparent bounce even with a valid tail.
    try:
        live=float(row['last_live_s'])
    except (KeyError,TypeError,ValueError):
        return 'last live frame missing'
    if not hit<=live<=event: return 'live ball after apparent result or before stroke'
    if row.get('outcome')=='offscreen':
        if row.get('exit_edge') not in ('left','right','bottom','top'):
            return 'ball exit unconfirmed'
    elif row.get('exit_edge'):
        return 'unexpected ball exit'
    if row['kind']=='serve':
        # A tape deflection alone is not a serve outcome. A soft block
        # after the bounce can make the final event later than the serve.
        if row.get('serve_result') not in ('bounce','net_drop','volley'):
            return 'serve result unresolved'
        if not (row.get('serve_evidence') or '').strip(): return 'serve evidence missing'
        try:
            landed=float(row['serve_result_s'])
        except (KeyError,TypeError,ValueError):
            return 'serve time missing'
        if not s<landed<=event: return 'serve outcome must be visible'
        if row['serve_result']=='net_drop' and row.get('outcome')!='net':
            return 'net drop mismatch'
    return review_issue(row,s,e)

def decision(row,s,e):
    return not boundary_issue(row,s,e)
