"""Read native tooth tips and roots in an optical profile coupon."""
import numpy as np
from scipy.ndimage import label

from .colour import luminance_from_frame
from .cover import summaries
from .spatial import read_polygon
from .values import InputError, integer, member, rounded, value_range


CHOICE_MODES = (
    ("wider_root", "Wider original root"),
    ("even_inset", "Even left/right inset"),
)


def bright_threshold(params):
    return value_range(params.get("metal_light",.38),"Minimum visible metal light",.01,.95)


def inset_limit(params):
    return integer(params.get("max_inset_difference_px",4),"Allowed left/right inset difference",0,10000)


def choice_mode(params):
    return member(params.get("tooth_choice","wider_root"),[key for key,_ in CHOICE_MODES],"Tooth choice rule")


def tooth_inset(tooth):
    """Original-pixel inward shift of the tip row against the root row."""
    left=tooth["tip"]["left"]-tooth["root"]["left"]
    right=tooth["root"]["right"]-tooth["tip"]["right"]
    return {"left_inset_px":left,"right_inset_px":right,
            "inset_difference_px":abs(left-right),"inset_eligible":left>=0 and right>=0}


def choose_tooth(candidates,mode,limit):
    eligible=[item for item in candidates if item["inset"]["inset_eligible"]
              and item["inset"]["inset_difference_px"]<=limit]
    if not eligible:
        return None,eligible
    if mode=="even_inset":
        chosen=min(eligible,key=lambda item:item["inset"]["inset_difference_px"])
    else:
        chosen=max(eligible,key=lambda item:item["root"]["width_px"])
    return chosen,eligible


def reference_rows(region,params):
    present=np.flatnonzero(region.any(axis=1))
    if len(present)<3:
        raise InputError("Choose a tooth sector covering at least three original rows.")
    tip=integer(params.get("tip_row",int(present[len(present)//4])),"Original tip row",0,len(region)-1)
    root=integer(params.get("root_row",int(present[(3*len(present))//4])),"Original root row",0,len(region)-1)
    if tip>=root or not (region[tip].any() and region[root].any()):
        raise InputError("The tip and root must be in the selected area, with tip above root.")
    return tip,root


def measured_boundaries(part,known,bright,row):
    indexes=np.flatnonzero(part[row])
    if not len(indexes):
        return None
    left,right=map(int,(indexes[0],indexes[-1]))
    if left<1 or right>=part.shape[1]-1 or len(indexes)!=right-left+1:
        return None
    if not (known[row,left-1] and known[row,right+1] and not bright[row,left-1] and not bright[row,right+1]):
        return None
    return {"row":row,"left":left,"right":right,"width_px":right-left+1,
            "centre_x":rounded((left+right)/2,3)}


def measured_teeth(frame,params):
    vertices,region=read_polygon(params.get("points"),frame.shape)
    light,native=luminance_from_frame(frame)
    original=region & native
    metal=original & (light>=bright_threshold(params))
    labels,_=label(metal)
    minimum=integer(params.get("minimum_tooth_pixels",8),"Minimum original tooth profile",2,30000)
    tips,roots=reference_rows(region,params)
    count=np.bincount(labels.ravel())
    selected=[]
    for ident in np.flatnonzero(count>=minimum):
        if not ident:
            continue
        part=labels==ident
        tip=measured_boundaries(part,original,metal,tips)
        root=measured_boundaries(part,original,metal,roots)
        if tip is None or root is None:
            continue
        scale=frame.metadata.mm_per_pixel
        tip["width_um"]=rounded(tip["width_px"]*1000*scale,4)
        root["width_um"]=rounded(root["width_px"]*1000*scale,4)
        selected.append({"label":int(ident),"tip":tip,"root":root,
                         "inset":tooth_inset({"tip":tip,"root":root}),
                         "original_pixels":int(count[ident])})
    selected.sort(key=lambda item:item["root"]["left"])
    return vertices,region,light,original,labels,tips,roots,selected


def teeth_planes(light,original,labels,rows):
    by_id=np.isin(labels,[item["label"] for item in rows])
    return {"main":np.where(original,light,np.nan),"support":original,"selection":by_id,
            "tooth_labels":labels}


def tooth_ledger(frame,params):
    vertices,region,light,native,labels,tip,root,candidates=measured_teeth(frame,params)
    mode=choice_mode(params)
    limit=inset_limit(params)
    chosen,eligible=choose_tooth(candidates,mode,limit)
    mode_title=dict(CHOICE_MODES)[mode]
    guide={"root":chosen["root"],"tip":chosen["tip"],"inset":chosen["inset"],"grid":list(frame.shape),
           "scale_mm":frame.metadata.mm_per_pixel} if chosen else None
    return {
        "title":"Tooth section ledger","annotation":vertices.tolist(),
        "statistics":{"original_pixels":int(native.sum()),"listed_teeth":len(candidates),
                      "eligible_teeth":len(eligible),"tip_original_row":tip,"root_original_row":root,
                      "tooth_choice":mode,"tooth_choice_label":mode_title,
                      "max_inset_difference_px":limit,
                      "chosen_root_width_px":chosen["root"]["width_px"] if chosen else None,
                      "chosen_root_um":chosen["root"]["width_um"] if chosen else None,
                      "chosen_inset_difference_px":chosen["inset"]["inset_difference_px"] if chosen else None},
        "teeth":[{"label":x["label"],"original_pixels":x["original_pixels"],
                  "tip":x["tip"],"root":x["root"],"inset":x["inset"],
                  "adopted":bool(chosen is not None and x["label"]==chosen["label"])} for x in candidates],
        "guidance":guide,
        "legend":"Records separate original tooth silhouettes in the marked crown sector. Each measured row is bounded by observed dark background. Inset is the original-pixel inward shift of the tip row against the root row; a saved tooth needs non-negative insets within the allowed left/right difference.",
    },teeth_planes(light,native,labels,candidates)


def row_widths(frame,params):
    vertices,area,light,original,labels,tip,root,candidates=measured_teeth(frame,params)
    reports=[]
    for tooth in candidates:
        profile=[]
        for row in range(tip,root+1):
            section=measured_boundaries(labels==tooth["label"],original,labels>0,row)
            if section is not None:
                profile.append(section)
        reports.append({"tooth":tooth["label"],"original_rows":len(profile),
                        "minimum_measured_px":min([p["width_px"] for p in profile],default=None),
                        "maximum_measured_px":max([p["width_px"] for p in profile],default=None),
                        "sections":profile})
    return {
        "title":"Original tooth width profile","annotation":vertices.tolist(),
        "statistics":{"original_pixels":int(original.sum()),"profiled_teeth":len(reports)},
        "profiles":reports,"legend":"Reports only rows with measured material and darker brackets.",
    },teeth_planes(light,original,labels,candidates)


def tooth_pitch(frame,params):
    vertices,area,light,original,labels,tip,root,candidates=measured_teeth(frame,params)
    target=value_range(params.get("nominal_pitch_um",440),"Reference projected pitch",8,25000)
    factor=frame.metadata.mm_per_pixel*1000
    rows=[]
    for a,b in zip(candidates,candidates[1:]):
        length=(b["root"]["centre_x"]-a["root"]["centre_x"])*factor
        rows.append({"first_tooth":a["label"],"next_tooth":b["label"],
                     "pitch_um":rounded(length,4),"pitch_error_um":rounded(length-target,4)})
    return {
        "title":"Projected root pitch","annotation":vertices.tolist(),
        "statistics":{"original_pixels":int(original.sum()),"measured_root_intervals":len(rows),
                      "nominal_pitch_um":target},"intervals":rows,
        "legend":"Measures projected root-centre pitch on an already aligned optical coupon.",
    },teeth_planes(light,original,labels,candidates)


def tooth_islands(frame,params):
    vertices,area=read_polygon(params.get("points"),frame.shape)
    light,native=luminance_from_frame(frame)
    original=area & native
    metal=original & (light>=bright_threshold(params))
    ids,count=label(metal)
    minimum=integer(params.get("minimum_tooth_pixels",8),"Minimum observed crown",2,30000)
    rows=summaries(ids,light,frame.metadata.mm_per_pixel,minimum,75)
    kept=np.isin(ids,[row["patch"] for row in rows])
    return {
        "title":"Separated crown silhouettes","annotation":vertices.tolist(),
        "statistics":{"seen_original_pixels":int(original.sum()),"separate_metal_regions":count,"reported_teeth":len(rows)},
        "crowns":rows,"legend":"Keeps native connected bright regions. The result describes a planar silhouette.",
    },{"main":np.where(original,light,np.nan),"support":original,"selection":kept,"uncertain":area&~native}
