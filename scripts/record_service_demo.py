"""Record actual application/Hancom windows using isolated demo documents/profile."""
import _bootstrap
import ctypes
ctypes.windll.shcore.SetProcessDpiAwareness(2)
import json,time,threading,shutil
from pathlib import Path
from unittest.mock import patch
import tkinter as tk
from tkinter import ttk
import pythoncom,win32com.client,win32gui,win32ui,win32con,win32api,win32process
from PIL import Image,ImageGrab
from app_core import ROOT,Engine,Profile,MODEL
from hwp_assistant import App,insert,snapshot
from qa_all_forms_e2e import table_positions

OUT=ROOT/'deliverables/service_intro'
MEDIA=OUT/'media';MEDIA.mkdir(parents=True,exist_ok=True)
DEMO=OUT/'demo';DEMO.mkdir(exist_ok=True)
PROFILE={'이름':'홍길동','회사명':'새봄테크','직위':'연구원','전화번호':'02-0000-0000',
         '전자우편':'demo@example.com','주소':'서울특별시 중구 세종대로 110','저장폴더':str(DEMO)}

def window_image(hwnd):
    l,t,r,b=win32gui.GetWindowRect(hwnd);width=r-l;height=b-t
    dc=win32gui.GetWindowDC(hwnd);source=win32ui.CreateDCFromHandle(dc);mem=source.CreateCompatibleDC()
    bitmap=win32ui.CreateBitmap();bitmap.CreateCompatibleBitmap(source,width,height);mem.SelectObject(bitmap)
    try:
        assert ctypes.windll.user32.PrintWindow(hwnd,mem.GetSafeHdc(),2)
        return Image.frombuffer('RGB',(width,height),bitmap.GetBitmapBits(True),'raw','BGRX',0,1).copy()
    finally:
        win32gui.DeleteObject(bitmap.GetHandle());mem.DeleteDC();source.DeleteDC();win32gui.ReleaseDC(hwnd,dc)

def focus(hwnd):
    current=win32api.GetCurrentThreadId();fg=win32gui.GetForegroundWindow()
    other=win32process.GetWindowThreadProcessId(fg)[0] if fg else current
    attached=False
    try:
        if current!=other:attached=bool(ctypes.windll.user32.AttachThreadInput(current,other,True))
        win32gui.ShowWindow(hwnd,win32con.SW_RESTORE)
        win32gui.BringWindowToTop(hwnd);win32gui.SetForegroundWindow(hwnd)
    finally:
        if attached:ctypes.windll.user32.AttachThreadInput(current,other,False)

def descendants(widget):
    result=[]
    for child in widget.winfo_children():result.append(child);result.extend(descendants(child))
    return result

def main():
    pythoncom.CoInitialize();h=None;app=None;root=tk.Tk();root.withdraw();report={}
    original_focus=win32gui.GetForegroundWindow()
    try:
        with patch('app_core.Profile.load',return_value={}),patch('hwp_assistant.Keys'),patch.object(root,'after',return_value='demo'):
            app=App(root)
        app.keys.revision=0;w=app.workspace;w.pending=None
        w.store=Profile(DEMO/'profile.dpapi');w.created={};w.live_validator.store=None
        w.live_validator.semantic=None;w.live_validator.relevance=None;w.live_validator.flow=None
        w.field_draft_busy=True
        tabs=next(x for x in descendants(root) if isinstance(x,ttk.Notebook))
        root.geometry('1180x800+40+80');root.deiconify();root.update()
        hwnd_app=win32gui.GetAncestor(root.winfo_id(),win32con.GA_ROOT)
        frames=[];mode='app'
        def pump(seconds=.15,tick=False):
            end=time.monotonic()+seconds
            while time.monotonic()<end:
                with patch.object(root,'after',return_value='demo'):
                    w.poll()
                    if tick:
                        app.last_document_check=time.monotonic();app.last_validation=time.monotonic();app.tick()
                root.update();pythoncom.PumpWaitingMessages();time.sleep(.03)
        def shot(duration=500):
            pump(.10)
            a=window_image(hwnd_app)
            a=a.crop((10,44,a.width-10,a.height-10))
            if mode=='app':im=a
            else:
                rect=win32gui.GetWindowRect(hwnd_hwp)
                canvas=Image.new('RGB',(1800,1400),'white');canvas.paste(window_image(hwnd_hwp),(0,0))
                # Capture actual floating controls separately so no unrelated desktop is included.
                if app.ghost.visible:
                    popup_rect=win32gui.GetWindowRect(app.ghost.hwnd)
                    canvas.paste(ImageGrab.grab(popup_rect,include_layered_windows=True),(popup_rect[0]-rect[0],popup_rect[1]-rect[1]))
                for popup in root.winfo_children():
                    if isinstance(popup,tk.Toplevel) and popup.winfo_viewable() and any(isinstance(c,tk.Text) for c in descendants(popup)):
                        popup_hwnd=win32gui.GetAncestor(popup.winfo_id(),win32con.GA_ROOT);popup_rect=win32gui.GetWindowRect(popup_hwnd)
                        canvas.paste(window_image(popup_hwnd),(popup_rect[0]-rect[0],popup_rect[1]-rect[1]))
                crop=(200,500,1650,1250) if mode=='completion' else ((160,40,1400,1080) if mode=='draft' else (160,270,1400,1000))
                b=canvas.crop(crop)
                if mode in ('document','completion','draft'):im=b
                else:
                    im=Image.new('RGB',(a.width+b.width+24,max(a.height,b.height)), '#f4faff')
                    im.paste(a,(0,0));im.paste(b,(a.width+24,0))
            if im.width>1800:im=im.resize((1800,round(im.height*1800/im.width)),Image.Resampling.LANCZOS)
            frames.append((im,duration))
        def save(name):
            assert frames
            size=frames[0][0].size
            normalized=[]
            for im,d in frames:
                if im.size!=size:im=im.resize(size,Image.Resampling.LANCZOS)
                normalized.append(im.quantize(colors=128))
            normalized[0].save(MEDIA/(name+'.gif'),save_all=True,append_images=normalized[1:],
                duration=[d for _,d in frames],loop=0,disposal=2,optimize=False)
            frames[-1][0].save(MEDIA/(name+'.png'))
            report[name]={'frames':len(frames),'size':size,'duration_ms':sum(d for _,d in frames)}
            frames.clear();(OUT/'capture_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding='utf-8')
            print('CAPTURED',name,flush=True)

        # Actual natural-language search, without a fixed result list.
        tabs.select(0);app.status.set('서식 검색');shot(1100)
        query='평가 결과에 이의를 제기하고 싶어요'
        for n in range(3,len(query)+3,3):
            w.pending=None;w.query.set(query[:n]);pump(.10);shot(250)
        w.search();shot(500)
        deadline=time.monotonic()+120
        while w.results_version!=w.search_version and time.monotonic()<deadline:pump(.2)
        assert w.results and w.results_version==w.search_version,app.status.get()
        shot(2500);report['search_results']=[x[1]['name'] for x in w.results];save('01_search')

        # Create a disposable original form copy, attach only that COM instance.
        root.geometry('760x920+40+80');root.update()
        item=next(x for x in w.engine.catalog if x['id']=='169bb2081817d731')
        source=ROOT/item['path'];doc=DEMO/'이의신청서_시연.hwpx';shutil.copy2(source,doc)
        h=win32com.client.DispatchEx('HWPFrame.HwpObject');h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule')
        h.XHwpWindows.Active_XHwpWindow.Visible=True;assert h.Open(str(doc),'HWPX','')
        app.hwp=h;w.created[str(doc.resolve())]=item;w.active=item;w.live_validator.set_source(source)
        hwnd_hwp=int(h.XHwpWindows.Active_XHwpWindow.WindowHandle)
        focus(hwnd_hwp);win32gui.MoveWindow(hwnd_hwp,820,80,1440,1040,True)
        positions=table_positions(h)[0]
        h.Run('MoveDocBegin');pump(.3)
        mode='both';tabs.select(2);app.status.set('연결됨');shot(1300)
        for key,value in PROFILE.items():
            if key in w.profile_vars:w.profile_vars[key].set(value)
            if key in ('이름','회사명','전화번호','전자우편'):shot(400)
        w.save_profile();h.Run('MoveDocBegin');focus(hwnd_hwp);pump(.3);shot(2500)
        report['profile_status']=app.status.get();report['profile_document']=h.GetTextFile('TEXT','')
        assert '새봄테크' in report['profile_document'] or '홍길동' in report['profile_document']
        save('02_profile')

        # Actual generated suggestions and actual dropdown selection.
        tabs.select(0);mode='completion';h.SetPos(*positions[(8,1)]);h.Run('MoveListEnd');insert(h,'\r\n')
        prefix='제출한 자료가 평가에 반영되지 않아 재검토를 '
        focus(hwnd_hwp);shot(1000)
        for n in range(0,len(prefix),5):insert(h,prefix[n:n+5]);pump(.1);shot(250)
        h.Run('MoveParaEnd');snap=snapshot(h);app.reset();revision=app.keys.revision
        app.last=snap;app.previous_location=None;app.requested=(snap,revision);app.busy=True
        context=w.context(include_document=True);context['field']='신청사유'
        thread=threading.Thread(target=app.generate,args=(snap,revision,'live',MODEL,context),daemon=True);thread.start()
        deadline=time.monotonic()+100
        while time.monotonic()<deadline:
            if win32gui.GetForegroundWindow()!=hwnd_hwp:focus(hwnd_hwp)
            pump(.15,tick=True)
            if not thread.is_alive() and not app.busy:break
        choices=list(app.choices.items)
        assert choices and app.ghost.visible,app.status.get()
        shot(2000)
        frames[-1][0].save(MEDIA/'03_completion_poster.png')
        index=next((i for i,x in enumerate(choices) if x['insert'].strip().endswith(('다.','요.'))),0)
        for _ in range(index):app.events.put(('navigate',1));pump(.1,tick=True)
        shot(1000);app.events.put(('choose',(app.choices.token,index)));pump(.2,tick=True);shot(2200)
        assert snapshot(h)[2]==prefix+choices[index]['insert']
        report['completion']={'prefix':prefix,'choices':[x['insert'] for x in choices],'selected':index}
        save('03_completion');app.reset()

        # Real draft request, real preview, and the real apply button.
        mode='draft';h.SetPos(*positions[(8,1)]);h.Run('MoveListEnd');h.Run('MoveParaBegin');h.Run('MoveSelParaEnd')
        insert(h,'평가표의 배점이 안내문과 다름. 적용 기준 확인 요청.');h.Run('MoveParaEnd')
        focus(hwnd_hwp);shot(1500);w.field_draft_busy=False;w.request_full_draft()
        deadline=time.monotonic()+100;preview=None
        while time.monotonic()<deadline:
            pump(.2)
            previews=[x for x in root.winfo_children() if isinstance(x,tk.Toplevel) and any(isinstance(c,tk.Text) for c in descendants(x))]
            if previews:preview=previews[-1];break
            if not w.field_draft_busy:break
        assert preview is not None,app.status.get()
        preview.geometry('950x900+1060+150');preview.update()
        focus(win32gui.GetAncestor(preview.winfo_id(),win32con.GA_ROOT));pump(.3);shot(2600)
        frames[-1][0].save(MEDIA/'04_draft_poster.png')
        report['draft_preview']=next(x for x in descendants(preview) if isinstance(x,tk.Text)).get('1.0','end').strip()
        next(x for x in descendants(preview) if isinstance(x,ttk.Button) and x.cget('text')=='현재 칸 교체').invoke()
        focus(hwnd_hwp);pump(.3);shot(2500);save('04_draft');w.field_draft_busy=True

        # Format validation in an actual original phone field.
        tabs.select(1);mode='both';h.SetPos(*positions[(4,4)]);h.Run('MoveListEnd')
        h.Run('MoveParaBegin');h.Run('MoveSelParaEnd');insert(h,'010-ABCD-1234');h.Run('MoveParaEnd')
        focus(hwnd_hwp);shot(1100);w.check_document(auto=False);pump(.2);shot(2200)
        frames[-1][0].save(MEDIA/'05_validation_poster.png')
        report['invalid_issues']=w.current_issues.copy();assert w.current_issues
        h.SetPos(*positions[(4,4)]);h.Run('MoveListEnd');h.Run('MoveParaBegin');h.Run('MoveSelParaEnd');insert(h,'010-1234-5678');h.Run('MoveParaEnd')
        shot(700);w.check_document(auto=False);pump(.2);shot(2500)
        report['corrected_issues']=w.current_issues.copy();save('05_validation')
        h.SaveAs(str(doc),'HWPX','')
        report['scope']='Actual application widgets, original form copy and live local model outputs. Input actions automated; idle waits shortened. Fictional profile only.'
        (OUT/'capture_report.json').write_text(json.dumps(report,ensure_ascii=False,indent=2,default=str),encoding='utf-8')
    finally:
        if app:app.hwp=None;app.close()
        if h:
            try:h.Clear(1);h.Quit()
            except Exception:pass
        try:win32gui.SetForegroundWindow(original_focus)
        except Exception:pass
        pythoncom.CoUninitialize()

if __name__=='__main__':main()
