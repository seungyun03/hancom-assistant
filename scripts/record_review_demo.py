"""Capture real validation colors and sentence assessment on a disposable original form."""
from record_service_demo import *

def main():
    pythoncom.CoInitialize();h=None;app=None;root=tk.Tk();root.withdraw()
    report=json.loads((OUT/'capture_report.json').read_text(encoding='utf-8'))
    original_focus=win32gui.GetForegroundWindow()
    try:
        with patch('app_core.Profile.load',return_value={}),patch('hwp_assistant.Keys'),patch.object(root,'after',return_value='demo'):
            app=App(root)
        app.keys.revision=0;w=app.workspace;w.pending=None;w.created={}
        w.store=Profile(DEMO/'profile.dpapi');w.live_validator.store=None
        w.field_draft_busy=True
        root.geometry('760x920+40+80');root.deiconify();root.update()
        tabs=next(x for x in descendants(root) if isinstance(x,ttk.Notebook));tabs.select(1)
        hwnd_app=win32gui.GetAncestor(root.winfo_id(),win32con.GA_ROOT)
        item=next(x for x in w.engine.catalog if x['id']=='169bb2081817d731')
        source=ROOT/item['path'];doc=DEMO/'문장평가_시연.hwpx';shutil.copy2(source,doc)
        h=win32com.client.DispatchEx('HWPFrame.HwpObject');h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule')
        h.XHwpWindows.Active_XHwpWindow.Visible=True;assert h.Open(str(doc),'HWPX','')
        app.hwp=h;w.created[str(doc.resolve())]=item;w.active=item;w.live_validator.set_source(source)
        hwnd_hwp=int(h.XHwpWindows.Active_XHwpWindow.WindowHandle)
        focus(hwnd_hwp);win32gui.MoveWindow(hwnd_hwp,820,80,1440,1040,True)
        positions=table_positions(h)[0]
        for key,value in PROFILE.items():
            if key in w.profile_vars:w.profile_vars[key].set(value)
        w.save_profile()
        def pump(seconds=.2):
            end=time.monotonic()+seconds
            while time.monotonic()<end:
                root.update();pythoncom.PumpWaitingMessages();time.sleep(.03)
        frames=[]
        def shot(duration=1800,document_only=False):
            pump();rect=win32gui.GetWindowRect(hwnd_hwp)
            canvas=Image.new('RGB',(1800,1400),'white');canvas.paste(window_image(hwnd_hwp),(0,0))
            if w.tooltip.visible:
                popup=w.tooltip.hwnd;pr=win32gui.GetWindowRect(popup)
                canvas.paste(window_image(popup),(pr[0]-rect[0],pr[1]-rect[1]))
            if document_only:im=canvas.crop((160,400,1400,950))
            else:
                a=window_image(hwnd_app);a=a.crop((10,44,a.width-10,a.height-10))
                b=canvas.crop((160,270,1400,1000))
                im=Image.new('RGB',(a.width+b.width+24,max(a.height,b.height)),'#f4faff');im.paste(a,(0,0));im.paste(b,(a.width+24,0))
            if im.width>1800:im=im.resize((1800,round(im.height*1800/im.width)),Image.Resampling.LANCZOS)
            frames.append((im,duration))
        def save(name,poster=1):
            images=[im.quantize(colors=128) for im,_ in frames]
            images[0].save(MEDIA/(name+'.gif'),save_all=True,append_images=images[1:],duration=[d for _,d in frames],loop=0,disposal=2,optimize=False)
            frames[-1][0].save(MEDIA/(name+'.png'));frames[poster][0].save(MEDIA/(name+'_poster.png'))
            report[name]={'frames':len(frames),'size':frames[0][0].size,'duration_ms':sum(d for _,d in frames)}
            frames.clear();print('CAPTURED',name,flush=True)
        def replace(value):
            h.Run('MoveParaBegin');h.Run('MoveSelParaEnd');insert(h,value);h.Run('MoveParaEnd');focus(hwnd_hwp);pump()
        validator=w.live_validator
        scorers=(validator.semantic,validator.relevance,validator.flow)
        validator.semantic=validator.relevance=validator.flow=None
        h.SetPos(*positions[(4,4)]);h.Run('MoveListEnd');replace('010-ABCD-1234')
        shot(1100)
        errors=validator.check(h,item['name'],label='전화번호');assert errors
        w.check_document(auto=False);pump();focus(hwnd_hwp)
        shot(2800)
        report['red_phone_issues']=errors
        replace('010-1234-5678');validator.check(h,item['name'],label='전화번호')
        w.check_document(auto=False);pump();focus(hwnd_hwp);shot(2200);save('05_validation')
        validator.semantic,validator.relevance,validator.flow=scorers
        h.SetPos(*positions[(8,1)]);h.Run('MoveListEnd');insert(h,'\r\n');focus(hwnd_hwp)
        examples=['오늘 저녁에는 친구와 피자를 먹고 영화를 보러 갑니다.',
                  '제출한 시험성적서가 평가에 반영되지 않아 해당 항목의 재검토를 요청합니다.']
        report['sentence_assessment']=[]
        for value in examples:
            w.tooltip.clear();replace(value);shot(1000,True)
            deadline=time.monotonic()+120;result=None
            while time.monotonic()<deadline:
                validator.check(h,item['name'],label='신청사유')
                result=validator.relevance_for(h)
                if result and result.get('text')==value and not validator.relevance.pending and not validator.relevance.queued:break
                pump(.3)
            assert result and result.get('text')==value,repr(result)
            focus(hwnd_hwp);assert w.tooltip.show_below(hwnd_hwp,result['reason'],result['level'])
            shot(3200,True);report['sentence_assessment'].append(result)
            print(json.dumps(result,ensure_ascii=True),flush=True)
        assert report['sentence_assessment'][0]['level']=='error'
        assert report['sentence_assessment'][1]['level']=='ok'
        save('06_sentence',1)
        h.SaveAs(str(doc),'HWPX','')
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
