"""Synthetic no-mic dark-photo screenshot oracle; not used by real app."""
import io
from PIL import Image
from product_usability_observer import box,inside
from product_visual_evidence import VisualHold,sanitized_png,need

def title_bounds(tree,image_bounds,safe):
    # Exact owned visible, noninteractive saved title; duplicate saved body is
    # forbidden. The image retains its own accessible content description.
    nodes=[n for n in tree.iter('node') if n.get('package')=='com.inpersonmeetkit.app' and n.get('visible-to-user')!='false' and n.get('text')=='Saved local photo']
    need(len(nodes)==1,'PHOTO_STYLE_TITLE')
    n=nodes[0];bounds=box(n.get('bounds',''))
    need(n.get('class') in {'android.widget.TextView','android.widget.DialogTitle'} and n.get('clickable')!='true' and inside(bounds,safe) and inside(image_bounds,safe) and bounds[3]<=image_bounds[1],'PHOTO_STYLE_TITLE')
    return bounds

def dark_title(png,bounds,width,height):
    # The exact title node is inside the modal, not the dimmed screen behind
    # it. Require both dark surface dominance and actual cream glyph pixels.
    data=sanitized_png(png,width,height)
    with Image.open(io.BytesIO(data)) as image:
        x1,y1,x2,y2=bounds
        need(all(type(v) is int for v in bounds) and 0<=x1<x2<=width and 0<=y1<y2<=height and (x2-x1)>=80 and (y2-y1)>=20,'PHOTO_STYLE_TITLE')
        crop=image.convert('RGB').crop(bounds);total=0;surface=0;cream=0
        for p in crop.getdata():
            total+=1
            if max(abs(a-b) for a,b in zip(p,(33,28,43)))<=12:surface+=1
            if max(abs(a-b) for a,b in zip(p,(255,240,231)))<=24:cream+=1
        need(total>0 and surface*100>=total*55 and cream*1000>=total*5,'PHOTO_STYLE_PALETTE')
    return True
