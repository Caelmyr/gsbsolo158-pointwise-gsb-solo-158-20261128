"""Small native-feature checks for photographed gear and shaft test coupons."""
import numpy as np
from scipy.ndimage import binary_erosion, label

from .colour import luminance_from_frame
from .cover import share,summaries
from .spatial import read_polygon
from .values import integer, rounded, value_range


def bore_openings(frame,params):
    outline,marked=read_polygon(params.get("points"),frame.shape)
    light,native=luminance_from_frame(frame)
    supported=marked & native
    limit=value_range(params.get("maximum_bore_light",.13),"Maximum original bore light",.005,.8)
    size_min=integer(params.get("minimum_pixels",6),"Minimum detectable opening size",1,30000)
    dark=supported&(light<=limit)
    ids,count=label(dark)
    rows=summaries(ids,light,frame.metadata.mm_per_pixel,size_min,80)
    selection=np.isin(ids,[row["patch"] for row in rows])
    return {
        "title":"Visible shaft bore regions","annotation":outline.tolist(),
        "statistics":{"original_pixels":int(supported.sum()),"detected_openings":count,"retained_openings":len(rows)},
        "bores":rows,"legend":"Labels dark opening cues on original optical samples; no bore depth is inferred.",
    },{"main":np.where(supported,light,np.nan),"support":supported,"selection":selection,"uncertain":marked&~native}


def fixture_rim(frame,params):
    outline,area=read_polygon(params.get("points"),frame.shape)
    light,native=luminance_from_frame(frame)
    width=integer(params.get("rim_px",2),"Rim width in original pixels",1,20)
    bright=value_range(params.get("minimum_rim_light",.4),"Bright burr cue",.01,.9)
    rim=area & ~binary_erosion(area,iterations=width)
    observed=rim & native
    peaks=observed & (light>=bright)
    rows=[]
    for y in np.flatnonzero(rim.any(axis=1)):
        count=int(observed[y].sum())
        total=int(rim[y].sum())
        rows.append({"original_row":int(y),"original_pixels":count,"measured_fraction":share(count,total),
                     "bright_cue_pixels":int(peaks[y].sum())})
    return {
        "title":"Fixture rim highlights","annotation":outline.tolist(),
        "statistics":{"rim_original_pixels":int(observed.sum()),"rim_expected_pixels":int(rim.sum()),
                      "highlight_pixels":int(peaks.sum())},"rows":rows,
        "legend":"Shows original bright changes on a photographed fixture rim; absence of detector support stays distinct.",
    },{"main":np.where(observed,light,np.nan),"support":observed,"selection":peaks,"uncertain":rim&~native}


def face_marks(frame,params):
    outline,area=read_polygon(params.get("points"),frame.shape)
    light,native=luminance_from_frame(frame)
    depth=integer(params.get("edge_px",2),"Exclude outer evidence strip",1,24)
    cutoff=value_range(params.get("face_mark_light",.17),"Dark toolmark cue",.01,.95)
    inner=binary_erosion(area,iterations=depth)
    kept=inner & native
    marks=kept & (light<=cutoff)
    labelled,n=label(marks)
    size=integer(params.get("minimum_pixels",3),"Minimum apparent mark",1,500)
    rows=summaries(labelled,light,frame.metadata.mm_per_pixel,size,70)
    support=np.isin(labelled,[item["patch"] for item in rows])
    return {
        "title":"Dark toolmarks on a gear face","annotation":outline.tolist(),
        "statistics":{"measured_interior":int(kept.sum()),"dark_original_cues":n,
                      "reported_toolmarks":len(rows),"reported_area_mm2":rounded(support.sum()*frame.metadata.mm_per_pixel**2,5)},
        "marks":rows,"legend":"Only a dark optical cue is recorded; this does not measure a scratch or toolmark in depth.",
    },{"main":np.where(kept,light,np.nan),"support":kept,"selection":support,"uncertain":inner&~native}
