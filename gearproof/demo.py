"""Synthetic optical coupons for gear silhouettes and tooth witness dye."""
from datetime import datetime,timedelta,timezone

import numpy as np
from PIL import Image,ImageDraw

from .frame import Frame,Scene


TRAINING_SOURCE="gearproof-gp6-procedural-mesh-v1"
TRAINING_LABEL="GP-6 · Synthetic gear and contact witness"
WIDTH,HEIGHT=466,288
TEETH=((72,25),(118,20),(165,24),(212,21),(258,30),(312,23),(363,24))
CROWN_ROWS=(74,143,210)


def section_rows(draw,base,condition):
    for idx,(left,width) in enumerate(TEETH):
        rake=2+idx%4
        tip=left+rake
        top=base+(idx%2)
        shoulder=left+width-rake-1
        metal=(181+4*(idx%3),178,167)
        point_list=[(tip,top),(shoulder,top),(left+width-1,base+30),
                    (left+width-1,base+41),(left,base+41),(left,base+30)]
        draw.polygon(point_list,fill=metal)
        if condition==1 and idx==4 and base==143:
            draw.line((left+6,base+23,left+11,base+23),fill=(76,68,62),width=1)
        if condition in (2,3):
            mark_l=left+int(width*.3)
            mark_r=left+int(width*.72)
            if condition==3 and idx in (0,3):
                mark_l+=3
                mark_r+=1
            draw.rounded_rectangle((mark_l,base+20,mark_r,base+33),radius=3,fill=(211,66,53))
            draw.line((mark_l+1,base+24,max(mark_l+1,mark_r-1),base+24),fill=(229,80,68),width=1)


def coupon_image(condition):
    stock=(49,49,51) if condition<2 else (58,52,47)
    image=Image.new("RGB",(WIDTH,HEIGHT),stock)
    draw=ImageDraw.Draw(image)
    draw.rectangle((26,45,438,264),fill=(55,56,58),outline=(155,141,122),width=2)
    for index,base in enumerate(CROWN_ROWS):
        section_rows(draw,base,condition)
        draw.line((55,base+43,411,base+43),fill=(114,106,96))
        draw.text((38,base+14),str(index+1),fill=(172,163,151))
    for x,y in ((43,57),(420,57),(43,252),(420,252)):
        draw.ellipse((x-6,y-6,x+6,y+6),fill=(124,119,112),outline=(215,200,183),width=1)
        draw.ellipse((x-3,y-3,x+3,y+3),fill=(40,42,42))
    draw.text((27,19),"GP-6 / SECTION SILHOUETTE" if condition<2 else "GP-6 / TOOTH WITNESS",fill=(230,220,202))
    draw.text((294,272),"SYNTHETIC OPTICAL COUPON",fill=(173,157,137))
    pixels=np.asarray(image).astype(float)
    rng=np.random.default_rng(615+condition)
    pixels+=rng.normal(0,1.7,size=(HEIGHT,WIDTH))[...,None]
    return np.rint(np.clip(pixels,0,255)).astype(np.uint8)


def survey_frames():
    captured=datetime(2026,11,24,9,30,tzinfo=timezone.utc)
    names=["GP-6 · Tooth silhouette","GP-6 · Section repeat","GP-6 · Witness print","GP-6 · Witness repeat"]
    frames=[]
    for index,name in enumerate(names):
        original=np.ones((HEIGHT,WIDTH),dtype=bool)
        if index in (1,3):
            original[215:224,324:328]=False
        section=index<2
        record=Scene.read({"name":name,"captured_at":(captured+timedelta(minutes=index*3)).isoformat(),
            "orientation":"upright","light_mode":"reflected","instrument":"Synthetic gear profile and witness bench",
            "specimen_kind":"tooth-section" if section else "witness-print","specimen_part":"whole-specimen",
            "mm_per_pixel":.02,"notes":"Procedural optical demonstration on a common grid."},synthetic=True)
        frames.append(Frame(coupon_image(index),original,record))
    return frames
