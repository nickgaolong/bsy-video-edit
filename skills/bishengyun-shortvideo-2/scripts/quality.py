"""Check the visible center of the speaker inset against the same frame."""
import subprocess,re
from core import require
def black_runs(ffmpeg,path):
    r=subprocess.run([ffmpeg,'-hide_banner','-nostats','-i',str(path),'-an','-vf','blackdetect=d=0.20:pix_th=0.08:pic_th=0.96','-f','null','-'],capture_output=True,encoding='utf8',errors='replace')
    require(r.returncode==0,'无法检查黑屏')
    return re.findall(r'black_start:\S+ black_end:\S+ black_duration:\S+',r.stderr)
def compare_pip(master,out,wd,pip):
    """Compare the visible speaker inset against the same master frame (face centre must match).
    pip: circle {cx,cy,r} (top-right round PIP) or rounded {mode:'rounded',cx,cy,r,dest:[x,y,w,h,cr]} (bottom-right card)."""
    import cv2 as cv,numpy as np
    a,b=wd['start_frame']+21,wd['end_frame']-21
    require(b>a,'接管时长不足')
    v1,v2=cv.VideoCapture(str(master)),cv.VideoCapture(str(out))
    rounded=pip.get('mode')=='rounded' and pip.get('dest')
    face=cv.CascadeClassifier(cv.data.haarcascades+'haarcascade_frontalface_default.xml')
    require(not face.empty(),'需要含正脸模型的 OpenCV 4.x')
    mads=[];hits=0;clipped=0
    if rounded:
        cx,cy,r=round(pip['cx']),round(pip['cy']),round(pip['r'])
        rw,rh=int(round(0.80*r)),int(round(1.15*r))
        dx,dy,dw,dh=[int(round(v)) for v in pip['dest'][:4]]
    else:
        cx,cy,r=[round(pip[k]) for k in ('cx','cy','r')]; rw=rh=r
    try:
        for frame in sorted(set(round(a+(b-a)*q/4) for q in range(5))):
            v1.set(cv.CAP_PROP_POS_FRAMES,frame)
            v2.set(cv.CAP_PROP_POS_FRAMES,frame)
            ok,src=v1.read()
            ok2,dst=v2.read()
            require(ok and ok2,'无法解码接管对照帧')
            src=cv.cvtColor(src,cv.COLOR_BGR2GRAY)
            dst=cv.cvtColor(dst,cv.COLOR_BGR2GRAY)
            region=src[cy-rh:cy+rh,cx-rw:cx+rw]
            faces=face.detectMultiScale(region,1.1,5,minSize=(60,60))
            if len(faces):
                x,y,w,h=map(int,max(faces,key=lambda z:int(z[2])*int(z[3])))
                hits+=1
                if (x<w*0.04 or y<h*0.04 or x+w>2*rw-w*0.04 or y+h>2*rh-h*0.04): clipped+=1
            small=lambda f:cv.resize(f,(20,20),interpolation=cv.INTER_AREA)
            if rounded:
                target=dst[dy:dy+dh,dx:dx+dw]
                mads.append(round(float(np.mean(cv.absdiff(small(target),small(region)))),2))
            else:
                ref=cv.resize(region,(190,190),interpolation=cv.INTER_AREA)[36:-36,36:-36]
                target=dst[113-59:113+59,610-59:610+59]
                mads.append(round(float(np.mean(cv.absdiff(small(target),small(ref)))),2))
    finally:
        v1.release();v2.release()
    return dict(source_mad=mads,face_hits=hits,crop_warnings=clipped,
                source_ok=max(mads)<18 and hits>=2 and clipped<=1)

def estimate(master,windows):
    import cv2 as cv,statistics
    det=cv.CascadeClassifier(cv.data.haarcascades+'haarcascade_frontalface_default.xml')
    video=cv.VideoCapture(str(master))
    boxes=[]
    try:
        for a,b in windows:
            found=[]
            for q in (.2,.5,.8):
                video.set(cv.CAP_PROP_POS_FRAMES,round((a+q*(b-a))*30))
                ok,img=video.read()
                if not ok:continue
                faces=det.detectMultiScale(cv.cvtColor(img,cv.COLOR_BGR2GRAY),1.1,5,minSize=(80,80))
                if not len(faces):continue
                x,y,w,h=map(int,max(faces,key=lambda f:int(f[2])*int(f[3])))
                found.append((x+w/2,y+h*.43,w))
            require(len(found)>=2,"正脸不足，需单独设定取景或保留真人")
            boxes.extend(found)
    finally:video.release()
    cx,cy,w=[round(statistics.median(col)) for col in zip(*boxes)]
    r=min(357,round(w*.91),cy-2,1270-cy)
    cx=max(r,min(720-r,cx))
    return dict(cx=cx,cy=cy,r=r)
