from pathlib import Path
import numpy as np,cv2
cv2.setNumThreads(1)
def extract(v,i):
 data=[]
 for st in range(0,len(v),600):
  clip=v[st:st+600]
  bg=np.median(clip[::15],axis=0).astype('uint8')
  for j,f in enumerate(clip):
   d=cv2.absdiff(bg,f)
   def locate(x1,y1,x2,y2,thr,scale):
    r=d[y1:y2,x1:x2]
    a=cv2.threshold(r,thr,255,cv2.THRESH_BINARY)[1]
    if scale>1:a=cv2.resize(a,None,fx=1/scale,fy=1/scale,interpolation=cv2.INTER_AREA)
    a=cv2.dilate(a,np.ones((3,3),np.uint8))
    n,_,stats,cent=cv2.connectedComponentsWithStats(a)
    if n<=1: return [0]*7
    k=1+stats[1:,4].argmax()
    x,y,w,h,area=stats[k]
    cx,cy=cent[k]
    return [cx*scale+x1,cy*scale+y1,x*scale+x1,y*scale+y1,w*scale,h*scale,area*scale**2]
   near=locate(0,62,720,270,34,2)
   far=locate(255,68,475,122,21,1)
   def height(x,y,w,h,thr,lim):
    r=d[y:y+h,x:x+w]
    m=(r>thr).sum(axis=1)
    a=np.where(m>=lim)[0]
    return [y+a[0] if len(a) else y+h,m.sum()]
   data.append(near+far+height(260,20,222,72,35,6)+height(308,72,110,20,23,2)+[np.mean(d),np.mean(d[90:120,280:450])])
 return np.array(data)
def scan(v):
 res=[]
 for st in range(0,len(v),500):
  f=v[st:st+500,69:96,309:415].astype('int16')
  bg=np.median(f[::10],axis=0).astype('int16')
  m=f-bg
  spots=np.where(m[:,:22,:]>25,m[:,:22,:],0)
  spots=np.minimum(spots,110)
  near=v[st:st+500,0:79,205:520].astype('int16')
  bgn=np.median(near[::15],axis=0).astype('int16')
  for j,im in enumerate(spots):
   mask=im.astype('uint8')
   im2=cv2.boxFilter(mask,cv2.CV_16U,(3,3),normalize=False)
   _,maxv,_,loc=cv2.minMaxLoc(im2)
   n=near[j]-bgn
   dark=(n<-34)
   z=np.where(dark.sum(1)>2)[0]
   res.append((maxv,loc[0]+309,loc[1]+69,z[0] if len(z) else 79,dark[:66].sum()))
 return res
def measure(v):
 tracks=extract(v,0)
 motion=[]
 for j,f in enumerate(v):
  d=cv2.absdiff(v[max(0,j-2)],f)
  motion.append([(d[121:225]>37).sum(),(d[82:116,268:465]>22).sum()])
 return np.column_stack([tracks,scan(v),motion])
def window(v,start,stop):
 n=stop-start
 return np.lib.stride_tricks.sliding_window_view(np.pad(v,(-min(start,0),max(stop,0)),mode='edge'),n)[max(start,0):max(start,0)+len(v)]
def features(measures,amp,mode):
 x,y,l,t,w,h,a,fx,fy,fl,ft,fw,fh,fa,top,count,ftop,fc,_,_,z,zx,zy,ntop,nd,m,fm=measures.T
 sound=amp.astype(float)/(max(np.percentile(amp,93),40))
 base=np.array([abs(x-360),y,w,h,t+h,a,abs(fx-363),fy,ft,fw,fh,fa,top,count,ftop,fc,z*(abs(zx-fx)<13)*(zy<90),ntop,nd,m,fm,sound])
 out=[]
 if mode=='serve':
  out.extend(base)
  spans=[(-17,-6),(-6,-1),(-1,3),(3,8),(8,15)]
 else:
  spans=[(-30,-10),(-10,1),(1,12),(12,30)]
 for st,en in spans:
  for u in [x,fx,t+h,y,fy]:
   out.append(window(u,st,en).std(1))
  for i in (range(len(base)) if mode=='serve' else [0,1,2,4,5,6,7,9,11,19,20,21]):
   r=window(base[i],st,en)
   out.extend([r.mean(1),r.max(1),r.min(1)])
 return np.array(out,dtype='f').T.copy()
def predict(X,model):
 data=np.load(Path(__file__).with_name(model+'.npz'))
 tree=data['tree'];roots=data['roots'];depth=int(data['depth'])
 out=np.zeros(len(X));rows=np.arange(len(X))
 for root in roots:
  pos=np.full(len(X),root,np.int32)
  for _ in range(depth):
   col,thr,l,r,v=tree[pos].T
   pos=np.where(X[rows,col.astype(int)]<=thr,l,r).astype(np.int32)
  out+=tree[pos,4]
 return out/len(roots)
