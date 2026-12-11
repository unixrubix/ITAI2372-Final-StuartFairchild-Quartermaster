import cv2
import numpy as np
from PIL import Image

def detect_labels(im, brightness=175, saturation=65, mode="white"):
    rgb=np.asarray(im)
    h,w=rgb.shape[:2]
    hsv=cv2.cvtColor(rgb,cv2.COLOR_RGB2HSV)
    mask=cv2.inRange(hsv,(0,0,brightness),(179,saturation,255))
    if mode=="dark": mask=cv2.inRange(hsv,(0,0,0),(179,255,85))
    if mode=="auto":
        light=detect_labels(im,brightness,saturation,"white")
        dark=detect_labels(im,brightness,saturation,"dark")
        return light+dark
    k=max(3,round(min(h,w)*.009))|1
    mask=cv2.morphologyEx(mask,cv2.MORPH_CLOSE,np.ones((k,k),np.uint8))
    contours,_=cv2.findContours(mask,cv2.RETR_EXTERNAL,cv2.CHAIN_APPROX_SIMPLE)
    candidates=[]
    for c in contours:
        x,y,a,b=cv2.boundingRect(c)
        if min(a,b)<12 or a*b<max(250,w*h*.00015) or a*b>w*h*.95: continue
        if cv2.contourArea(c)/(a*b)<.38: continue
        pad=max(2,round(min(a,b)*.035))
        box=(max(0,x-pad),max(0,y-pad),min(w,x+a+pad),min(h,y+b+pad))
        crop=im.crop(box)
        quad=cv2.approxPolyDP(c,.025*cv2.arcLength(c,True),True)
        if len(quad)==4 and cv2.isContourConvex(quad) and cv2.contourArea(c)/(a*b)>.55:
            pts=quad.reshape(4,2).astype(np.float32)
            sums=pts.sum(1); diffs=np.diff(pts,axis=1).ravel()
            q=np.array([pts[sums.argmin()],pts[diffs.argmin()],pts[sums.argmax()],pts[diffs.argmax()]],np.float32)
            ww=int(max(np.linalg.norm(q[1]-q[0]),np.linalg.norm(q[2]-q[3])))
            hh=int(max(np.linalg.norm(q[3]-q[0]),np.linalg.norm(q[2]-q[1])))
            if len(np.unique(q,axis=0))==4 and min(ww,hh)>20:
                dst=np.array([[0,0],[ww-1,0],[ww-1,hh-1],[0,hh-1]],np.float32)
                crop=Image.fromarray(cv2.warpPerspective(rgb,cv2.getPerspectiveTransform(q,dst),(ww,hh)))
        crop.info["source_box"]=box
        crop.info["source_index"]=im.info.get("source_index")
        candidates.append((a*b,box,crop))
    return [crop for _,box,crop in sorted(candidates,key=lambda v:v[0],reverse=True)]

def contact_sheet(crops):
    # Preserve aspect ratio; rotate tall labels for a more compact sheet.
    tiles=[]
    for crop in crops:
        crop=crop.copy()
        if crop.height>crop.width*1.5: crop=crop.rotate(90,expand=True)
        crop.thumbnail((1100,500),Image.Resampling.LANCZOS)
        tiles.append(crop)
    width=max(t.width for t in tiles)+24
    height=sum(t.height+12 for t in tiles)+12
    sheet=Image.new('RGB',(width,height),'#dddddd')
    y=12
    for t in tiles:
        sheet.paste(t,(12,y)); y+=t.height+12
    sheet.thumbnail((1400,1400),Image.Resampling.LANCZOS)
    return sheet
