"""Read reflected original tooth marking dye and compare witness repetitions."""
import numpy as np
from scipy.ndimage import label

from .colour import luminance_from_frame
from .cover import share, summaries
from .spatial import image_points, read_polygon
from .values import InputError, integer, mapping, rounded, value_range


def dye_signal(frame):
    colour=frame.rgb.astype(float)/255
    red,green,blue=np.moveaxis(colour,-1,0)
    return red-np.maximum(green,blue)


def dye_cutoff(params):
    return value_range(params.get("dye_cutoff",.25),"Visible red marking dye cutoff",.02,.99)


def witness_strip(frame,params):
    height,width=frame.shape
    opening=params.get("tooth")
    if opening is None:
        raw=params.get("points") or [[width//3,height//2],[width//2,height//2]]
    else:
        guide=mapping(opening,"Saved tooth")
        root=mapping(guide.get("root"),"Saved root row")
        if guide.get("grid")!=list(frame.shape):
            raise InputError("Choose a test photo on the same detector grid as the saved tooth.")
        scale=value_range(guide.get("scale_mm"),"Saved tooth pixel spacing",.001,10)
        if abs(scale/frame.metadata.mm_per_pixel-1)>.005:
            raise InputError("The saved tooth and witness need the same pixel spacing.")
        raw=[[root.get("left"),root.get("row")],[root.get("right"),root.get("row")]]
    marks=image_points(raw,frame.shape,"Horizontal tooth witness strip",2,2)
    row=np.clip(np.rint(marks[:,1]).astype(int),0,height-1)
    if row[0]!=row[1]:
        raise InputError("Use one horizontal row through the original contact witness.")
    x=sorted(np.clip(np.rint(marks[:,0]).astype(int),0,width-1).tolist())
    return int(row[0]),x[0],x[1]


def witness_check(frame,params):
    row,left,right=witness_strip(frame,params)
    expected=np.zeros(frame.shape,dtype=bool)
    expected[row,left:right+1]=True
    measured=expected & frame.valid
    signal=dye_signal(frame)
    contact=measured & (signal>=dye_cutoff(params))
    spans=np.flatnonzero(np.diff(np.r_[False,contact[row],False]))
    bands=[]
    for first,end in zip(spans[::2],spans[1::2],strict=True):
        bands.append({"first":[int(first),row],"last":[int(end)-1,row],"original_pixels":int(end-first)})
    centre=(left+right)/2
    crossing_bands=[band for band in bands if band["first"][0]<centre<band["last"][0]]
    crosses_centre=bool(crossing_bands)
    centre_columns=[column for column in range(left,right+1)
                    if column==centre or column<centre<column+1]
    missing_at_centre=[int(column) for column in centre_columns if not frame.valid[row,column]]
    missing_columns=int((expected & ~frame.valid)[row].sum())
    return {
        "title":"Tooth witness check","annotation":[[left,row],[right,row]],
        "statistics":{"expected_pixels":int(expected.sum()),"observed_pixels":int(measured.sum()),
                      "dye_pixels":int(contact.sum()),"observed_coverage":share(measured.sum(),expected.sum()),
                      "dye_fraction":share(contact.sum(),measured.sum()),"dye_bands":len(bands),
                      "root_centre_x":rounded(centre,3),"crosses_root_centre":crosses_centre,
                      "centre_missing_scan":bool(missing_at_centre),"missing_scan_pixels":missing_columns},
        "contact_bands":bands,
        "legend":"Reports original measured red witness dye inside the selected tooth root row. A centre crossing needs one continuous original dye band reaching both sides of the saved root centre axis; a missing scan near the axis keeps the original dye segments separate.",
    },{"main":np.where(measured,signal,np.nan),"support":measured,"selection":contact,"uncertain":expected&~frame.valid}


def contact_coverage(frame,params):
    polygon,area=read_polygon(params.get("points"),frame.shape)
    actual=area & frame.valid
    dye=dye_signal(frame)
    colour=actual & (dye>=dye_cutoff(params))
    mm=frame.metadata.mm_per_pixel
    return {
        "title":"Witness dye footprint","annotation":polygon.tolist(),
        "statistics":{"observed_pixels":int(actual.sum()),"red_dye_pixels":int(colour.sum()),
                      "red_dye_area_mm2":rounded(colour.sum()*mm**2,6),"coverage":share(actual.sum(),area.sum())},
        "legend":"Measures projected visible dye only. Contact pressure or load is not measured.",
    },{"main":np.where(actual,dye,np.nan),"support":actual,"selection":colour,"uncertain":area&~frame.valid}


def contact_repeat(first,second,params):
    if first.shape!=second.shape or abs(first.metadata.mm_per_pixel/second.metadata.mm_per_pixel-1)>.005:
        raise InputError("Use two original prints on the same grid and scale.")
    polygon,area=read_polygon(params.get("points"),first.shape)
    measured=area & first.valid & second.valid
    first_dye,second_dye=dye_signal(first),dye_signal(second)
    minimum=dye_cutoff(params)
    old=measured & (first_dye>=minimum)
    repeat=measured & (second_dye>=minimum)
    lost=old & ~repeat
    added=repeat & ~old
    return {
        "title":"Repeat witness dye","annotation":polygon.tolist(),
        "statistics":{"paired_pixels":int(measured.sum()),"dye_in_both":int((old&repeat).sum()),
                      "dye_first_only":int(lost.sum()),"dye_repeat_only":int(added.sum())},
        "legend":"Compares red dye visibility only where both original detector images have support.",
    },{"main":np.where(measured,second_dye-first_dye,np.nan),"support":measured,
        "selection":lost|added,"uncertain":area&~measured}


def witness_cells(frame,params):
    polygon,area=read_polygon(params.get("points"),frame.shape)
    measured=area & frame.valid
    dye=dye_signal(frame)
    threshold=dye_cutoff(params)
    bin_width=integer(params.get("cell_px",12),"Witness reading cell size",3,100)
    identified=measured & (dye>=threshold)
    records=[]
    for top in range(0,frame.shape[0],bin_width):
        for left in range(0,frame.shape[1],bin_width):
            recordslice=np.s_[top:top+bin_width,left:left+bin_width]
            n=int(measured[recordslice].sum())
            if not n:
                continue
            keep=int(identified[recordslice].sum())
            records.append({"top":top,"left":left,"original_pixels":n,
                            "dye_pixels":keep,"dye_fraction":share(keep,n)})
    return {
        "title":"Witness cell coverage","annotation":polygon.tolist(),
        "statistics":{"measured_cells":len(records),"original_pixels":int(measured.sum()),"dye_pixels":int(identified.sum())},
        "cells":records,"legend":"Visible marking dye and original detector support remain separate.",
    },{"main":np.where(measured,dye,np.nan),"support":measured,"selection":identified}
