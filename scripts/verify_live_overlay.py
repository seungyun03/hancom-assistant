"""End-to-end through App.tick on a copy of a real body-text form (제품규격서), hidden Hancom.
No keyboard hook, no key injection; the foreground window is patched to the hidden document."""
import _bootstrap
import json,shutil,sys,tempfile,time
from pathlib import Path
import pythoncom,win32com.client,tkinter as tk
from unittest.mock import patch
import hwp_assistant
from hwp_assistant import insert
from app_core import ROOT,read_json

class DummyKeys:
    def __init__(self,events):self.events=events;self.target=0;self.revision=0;self.context_target=0;self.ime_pending=False
    def close(self):pass

def paragraphs(h):
    out=[];para=0
    while para<400:
        h.InitScan(0,0x11,para,0,para,2147483647)
        try:ok,text=h.GetText()
        finally:h.ReleaseScan()
        if ok in (0,1) and not text and para>0 and out and out[-1]==None:break
        out.append(text.rstrip('\r\n') if text else None);para+=1
        if ok==0 and not text:break
    return out

def red_count(h):
    """Characters of the caret paragraph whose colour is the warning red."""
    pos=tuple(h.GetPos());count=0
    h.InitScan(0,0x11,pos[1],0,pos[1],2147483647)
    try:text=h.GetText()[1].rstrip('\r\n')
    finally:h.ReleaseScan()
    assert pos[2]==len(text),'paragraph has controls; offsets would be ambiguous'
    for k in range(len(text)):
        h.SelectText(pos[1],k,pos[1],k+1);a=h.CreateAction('CharShape');p=a.CreateSet();a.GetDefault(p)
        count+=p.Item('TextColor')==h.RGBColor(255,0,0)
    h.SetPos(*pos);return count

def main():
    item=next(x for x in read_json(ROOT/'data/library/catalog.json',[]) if x['name']=='(서식2-1) 제품규격서(일반제품)')
    work=Path(tempfile.mkdtemp())/'제품규격서_시험.hwpx';shutil.copy(ROOT/item['path'],work)
    pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject')
    hwp_assistant.Keys=DummyKeys;root=tk.Tk();root.withdraw();app=None;results={}
    try:
        h.XHwpWindows.Active_XHwpWindow.Visible=False
        h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule')
        assert h.Open(str(work),'HWPX','')
        with patch('hwp_assistant.App.attach',lambda self:None):app=hwp_assistant.App(root)
        app.hwp=h;app.enabled.set(False)
        # Never write the user's real colour-restore records from a test.
        app.workspace.live_validator.store=None;app.workspace.live_validator.history={}
        app.workspace.created[str(work.resolve())]=item   # as if created by the app
        shown=[]
        app.workspace.tooltip.show_below=lambda target,reason,level='error':shown.append((level,reason)) or True
        hwnd=int(h.XHwpWindows.Active_XHwpWindow.WindowHandle)
        def run(label,seconds=2.5):
            shown.clear();app.changed=time.monotonic()-5;end=time.monotonic()+seconds
            while time.monotonic()<end:
                app.tick();assert app.hwp is h,app.status.get();time.sleep(.15)
            results[label]=shown[-1] if shown else None
            print(label,'->',results[label],flush=True)
        texts=[]
        for para in range(200):
            h.InitScan(0,0x11,para,0,para,2147483647)
            try:texts.append(h.GetText()[1].strip())
            finally:h.ReleaseScan()
        company=next(i for i,t in enumerate(texts) if t.startswith('회사명'))
        feature=next(i for i,t in enumerate(texts) if t.replace(' ','')=='1.2특징')
        with patch('hwp_assistant.USER32.GetForegroundWindow',return_value=hwnd),patch('hwp_assistant.composing',return_value=False):
            h.SetPos(0,company,0);h.Run('MoveParaEnd');run('원본 회사명 줄(입력 전)')
            insert(h,'4565');run('회사명: 4565')
            h.SetPos(0,feature,0);h.Run('MoveParaEnd');insert(h,'\r\n');run('1.2 특징 아래 빈 줄')
            insert(h,'오늘 점심에 짜장면을 먹었는데 너무 맛있었다');run('특징: 짜장면 잡담',4)
            pos=tuple(h.GetPos());h.SelectText(pos[1],0,pos[1],pos[2])
            insert(h,'방수 등급 IP67을 만족하며 알루미늄 합금 외함으로 내구성이 높습니다.');run('특징: 제품 설명',4)
            results['제품 설명 빨간 글자 수']=red_count(h)
            # Red junk -> delete everything -> retype a good sentence: must not stay red.
            pos=tuple(h.GetPos());h.SelectText(pos[1],0,pos[1],pos[2])
            insert(h,'어제 친구들이랑 노래방 가서 놀았다');run('특징: 노래방 잡담',4)
            results['잡담 빨간 글자 수']=red_count(h)
            pos=tuple(h.GetPos());h.SelectText(pos[1],0,pos[1],pos[2]);h.Run('Delete');run('삭제 후 빈 줄',1.5)
            insert(h,'고강도 알루미늄 외함과 방수 패킹으로 옥외 설치에 적합합니다.');run('삭제 후 다시 쓴 제품 설명',4)
            results['다시 쓴 문장 빨간 글자 수']=red_count(h)
            # Red junk -> Enter -> good sentence on the next line: must not inherit red.
            pos=tuple(h.GetPos());h.SelectText(pos[1],0,pos[1],pos[2])
            insert(h,'주말에 여자친구랑 영화 보러 갈 예정입니다');run('특징: 영화 잡담',4)
            insert(h,'\r\n'+'소비전력은 기존 제품 대비 30% 낮은 저전력 설계입니다.');run('Enter 후 제품 설명',4)
            results['Enter 후 문장 빨간 글자 수']=red_count(h)
    finally:
        if app:
            try:app.workspace.tooltip.close();app.ghost.close()
            except Exception:pass
        root.destroy();h.Clear(1);h.Quit();pythoncom.CoUninitialize()
    expect={'원본 회사명 줄(입력 전)':None,'회사명: 4565':'warning','1.2 특징 아래 빈 줄':'info','특징: 짜장면 잡담':'error','특징: 제품 설명':'ok',
            '특징: 노래방 잡담':'error','삭제 후 다시 쓴 제품 설명':'ok','Enter 후 제품 설명':'ok'}
    passed=all((results[k][0] if results[k] else None)==v for k,v in expect.items())
    passed=passed and results['잡담 빨간 글자 수']>0 and results['제품 설명 빨간 글자 수']==0
    passed=passed and results['다시 쓴 문장 빨간 글자 수']==0 and results['Enter 후 문장 빨간 글자 수']==0
    passed=passed and all(len(r[1].split())<=7 for r in results.values() if isinstance(r,tuple))
    Path('user_data/qa_live_overlay.json').write_text(json.dumps({'passed':passed,'results':results},ensure_ascii=False,indent=2),encoding='utf-8')
    print('PASSED' if passed else 'FAILED')
    if not passed:raise SystemExit(1)

if __name__=='__main__':main()
