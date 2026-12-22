"""Native non-activating, clickable completion menu. Hancom keeps keyboard focus."""
import win32con
import win32gui
from PIL import Image, ImageDraw
from ghost_render import get_font
from ghost_text import GhostText

HEADER = 38
ROW = 76
FOOTER = 94

def wrap(text, font, width, lines=2):
    result=['']
    for char in text:
        if font.getlength(result[-1]+char)>width:
            if len(result)==lines:
                result[-1]=result[-1][:-1]+'…';break
            result.append('')
        result[-1]+=char
    return result

def render_menu(items, selected, width=600):
    image=Image.new('RGBA',(width,HEADER+ROW*len(items)+FOOTER),(255,255,255,255))
    draw=ImageDraw.Draw(image);font=get_font(15);small=get_font(12)
    draw.rectangle((0,0,width-1,image.height-1),outline='#bddff3',width=2)
    draw.rectangle((2,2,width-3,HEADER-1),fill='#edf8ff')
    draw.text((14,10),f'추천 표현  {len(items)}개',font=font,fill='#245775')
    for i,item in enumerate(items):
        y=HEADER+i*ROW
        draw.rectangle((3,y,width-4,y+ROW-1),fill='#e8f5ff' if i==selected else '#ffffff')
        draw.text((14,y+8),str(i+1),font=font,fill='#3384b7')
        for line,text in enumerate(wrap(item['text'],font,width-70)):
            draw.text((38,y+5+line*20),text,font=font,fill='#183c53')
        origin={'original':'원문','augmented':'증강 표현','phrase':'구절 이어쓰기','contextual':'문맥 이어쓰기 · AI','profile':'내 정보','verified':'확인된 작성 사례'}.get(item.get('kind'),'표현')
        action='이어서 입력' if item['mode']=='append' else '현재 문장 바꾸기'
        if '[' in item['text']:action+=' · [빈칸] 보완 필요'
        draw.text((38,y+51),origin+' · '+action,font=small,fill='#51748a')
    y=HEADER+ROW*len(items)
    draw.line((3,y,width-4,y),fill='#bddff3')
    if items:
        preview=items[min(selected,len(items)-1)]['preview']
        if len(preview)>140:preview='…'+preview[-140:]
        draw.text((14,y+6),'적용 후 문장',font=small,fill='#3384b7')
        for line,text in enumerate(wrap(preview,font,width-30)):
            draw.text((14,y+24+line*19),text,font=font,fill='#183c53')
    draw.text((14,image.height-23),'↑↓ 선택 · Enter 적용 · 클릭 적용 · Esc 닫기',font=small,fill='#51748a')
    return image

class CompletionDropdown(GhostText):
    def __init__(self,events):
        self.events=events;self.items=[];self.selected=0;self.token=None
        super().__init__(box_mode=True)
        ex=win32gui.GetWindowLong(self.hwnd,win32con.GWL_EXSTYLE)
        win32gui.SetWindowLong(self.hwnd,win32con.GWL_EXSTYLE,ex & ~win32con.WS_EX_TRANSPARENT)
    def set_choices(self,items,selected,token):
        key=(items,selected,token)
        if key!=(self.items,self.selected,self.token):
            self.items=list(items);self.selected=selected;self.token=token;self.cache_key=None
    def render_choices(self,width):
        return '',render_menu(self.items,self.selected,width)
    def wndproc(self,hwnd,msg,wparam,lparam):
        if msg==win32con.WM_NCHITTEST:return win32con.HTCLIENT
        if msg==win32con.WM_MOUSEACTIVATE:return win32con.MA_NOACTIVATE
        if msg==win32con.WM_LBUTTONDOWN:
            y=(lparam>>16)&0xffff
            index=(y-HEADER)//ROW
            if self.visible and 0<=index<len(self.items):
                self.events.put(('choose',(self.token,index)))
            return 0
        if msg==win32con.WM_MOUSEWHEEL:
            delta=(wparam>>16)&0xffff
            self.events.put(('navigate',-1 if delta<32768 else 1));return 0
        return win32gui.DefWindowProc(hwnd,msg,wparam,lparam)
