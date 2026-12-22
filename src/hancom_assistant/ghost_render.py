"""Pure bitmap/layout functions; safe to test without desktop access."""
from functools import lru_cache
from PIL import Image, ImageDraw, ImageFont

@lru_cache(maxsize=32)
def get_font(height):
    return ImageFont.truetype('C:/Windows/Fonts/malgun.ttf', height)

def render_preview(text, height, available_width, ellipsis=False):
    """Return exact accepted text and transparent RGBA ink, or no preview.
    With ellipsis, a text cut at the line end is drawn with a trailing '…'."""
    text=text.replace('\r',' ').replace('\n',' ')
    if not text.strip() or available_width<12:
        return '',None
    font=get_font(max(10,min(100,height)))
    full=text
    while text and font.getlength(text)>available_width-4:
        text=text[:-1]
    if ellipsis and text!=full:
        while text and font.getlength(text+'…')>available_width-4:
            text=text[:-1]
        text=text+'…' if text.strip() else text
    if not text.strip():
        return '',None
    # Preserve leading spaces, but crop top/bottom font padding to align visible ink.
    bbox=font.getbbox(text)
    width=max(1,int(font.getlength(text)+4))
    mask=Image.new('L',(width,max(1,bbox[3]-bbox[1])),0)
    ImageDraw.Draw(mask).text((0,-bbox[1]),text,font=font,fill=175)
    image=Image.new('RGBA',mask.size,(110,110,110,0))
    image.putalpha(mask)
    return text,image

def premultiplied_bgra(image):
    import numpy as np
    pixels=np.asarray(image,dtype=np.uint8)
    out=pixels[:,:,[2,1,0,3]].copy()
    out[:,:,:3]=(out[:,:,:3].astype(np.uint16)*out[:,:,3:4]//255).astype(np.uint8)
    return out.tobytes()

def render_suggestion_box(text,height,available_width,source_label=''):
    accepted,ink=render_preview(text,height,max(0,available_width-24))
    if ink is None:return '',None
    font=get_font(max(10,min(14,height-2)))
    hint=(source_label+' · ' if source_label else '')+'Tab 입력 · Esc 취소'
    width=min(available_width,max(ink.width+24,int(font.getlength(hint))+24))
    image=Image.new('RGBA',(width,ink.height+44),(249,250,252,245))
    draw=ImageDraw.Draw(image);draw.rectangle((0,0,width-1,image.height-1),outline=(190,196,204,255))
    image.alpha_composite(ink,(12,9))
    draw.text((12,ink.height+18),hint,font=font,fill=(100,110,120,255))
    return accepted,image
