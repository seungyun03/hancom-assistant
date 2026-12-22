"""100 varied prose prefixes x 10 real-original-cell UI flows.

Model candidates are generated once per prefix, then replayed as arrival events.
No document, application, popup, selection or undo adapter is mocked.
"""
import _bootstrap
import argparse,hashlib,json,tempfile,time,queue
from unittest.mock import patch
import tkinter as tk
import pythoncom,win32com.client,win32gui
from PIL import ImageGrab
import app_core
app_core.MODEL='exaone3.5:7.8b'
from app_core import ROOT,Engine,reserve_copy,save_json
from hwp_assistant import App,insert,snapshot
from qa_original_blank_completion import locate_blank,focus_test_window
from qa_completion_cases import cases

def main():
    parser=argparse.ArgumentParser();parser.add_argument('--resume',action='store_true');parser.add_argument('--case-ids',default='');parser.add_argument('--report',default='qa_original_ui_1000.json');args=parser.parse_args()
    matrix=[c for i,c in enumerate(cases()) if i%20 in (5,12)]
    if args.case_ids:
        selected={int(x) for x in args.case_ids.split(',')};matrix=[c for c in matrix if c['id'] in selected]
    target=len(matrix)*10
    modes=['choose0','choose1','choose2','choose3','down_accept','up_accept','escape','edited_text','other_cell','stale_result']
    rows=[];samples=[];h=None;app=None;original=win32gui.GetForegroundWindow();captured_fields=set()
    if args.resume:
        prior=json.loads((ROOT/'user_data'/args.report).read_text(encoding='utf-8'))
        complete=len(prior['cases'])//10
        rows=prior['cases'][:complete*10];samples=prior['samples'][:complete];matrix=matrix[complete:]
    pythoncom.CoInitialize()
    item=next(t for t in Engine().catalog if t['id']=='593a9e4bc404f4e1')
    source=ROOT/item['path'];digest=hashlib.sha256(source.read_bytes()).hexdigest()
    def report():
        return {'model':app_core.MODEL,'total':len(rows),'target':target,'completed':len(rows)==target,'distinct_prefixes':len({(s['field'],s['prefix']) for s in samples}),
          'passed':sum(r.get('passed',False) for r in rows),'failed':sum(not r.get('passed',False) and not r.get('skipped',False) for r in rows),
          'skipped_no_candidate':sum(r.get('skipped',False) for r in rows),
          'source':item['name'],'original_hash_unchanged':digest==hashlib.sha256(source.read_bytes()).hexdigest(),
          'real_original_blank_cells':True,'candidate_generation':'one live request per prefix; captured choices replayed for 10 UI flows',
          'resumed':args.resume,
          'input_method':'COM input; application event routing; actual native dropdown and Hancom application/undo',
          'selection_slots':'requested slots wrap modulo available candidate count; not every prefix has four choices',
          'semantic_quality_certified':False,'samples':samples,'cases':rows}
    def save():save_json(ROOT/'user_data'/args.report,report())
    try:
        h=win32com.client.DispatchEx('HWPFrame.HwpObject');h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule');h.XHwpWindows.Active_XHwpWindow.Visible=True
        with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
            path=reserve_copy(source,temp,'original-ui-flows');assert h.Open(str(path),'HWPX','')
            positions={f:locate_blank(h,f)[1] for f in ('개발 목표','개발 방법','기대효과')}
            root=tk.Tk();root.withdraw()
            with patch('app_core.Profile.load',return_value={}),patch.object(root,'after',return_value='qa'):app=App(root)
            app.hwp=h;app.workspace.created[str(path.resolve())]=item;app.workspace.live_validator.store=None
            hwnd=int(h.XHwpWindows.Active_XHwpWindow.WindowHandle);focus_test_window(hwnd)
            def pump():
                app.last_document_check=time.monotonic()
                with patch.object(root,'after',return_value='qa'):app.tick()
                root.update();pythoncom.PumpWaitingMessages();time.sleep(.015)
                if app.hwp is None:raise RuntimeError(app.status.get())
            def clear(field):
                app.reset();h.SetPos(*positions[field]);h.Run('MoveParaEnd');end=tuple(h.GetPos())
                if end[2]:h.SelectText(end[1],0,end[1],end[2]);h.Run('Delete')
                h.SetPos(*positions[field]);assert not snapshot(h)[2].strip()
            for case in matrix:
                field=case['field'];clear(field);focus_test_window(hwnd)
                app.workspace.field_draft_busy=False;app.last=None;app.previous_location=None
                insert(h,case['prefix']);h.Run('MoveParaEnd');inserted_prefix=snapshot(h)[2];start=time.monotonic();requested=False
                while time.monotonic()-start<45:
                    pump();requested=requested or app.requested is not None
                    if app.ghost.visible and app.choices.items:break
                    if requested and not app.busy:break
                items=list(app.choices.items)
                assert snapshot(h)[2]==inserted_prefix,'Live checking changed the typed paragraph before acceptance'
                samples.append({'case_id':case['id'],'field':field,'prefix':case['prefix'],'inserted_prefix':inserted_prefix,'actual_prefix':snapshot(h)[2],
                    'expected_in_document_text':case['prefix'] in h.GetTextFile('TEXT',''),
                    'choices':[x['insert'] for x in items],'previews':[x['preview'] for x in items],'seconds':round(time.monotonic()-start,2)})
                app.workspace.field_draft_busy=True
                for mode in modes:
                    clear(field);focus_test_window(hwnd);insert(h,case['prefix']);h.Run('MoveParaEnd')
                    app.last=snapshot(h);app.changed=time.monotonic();app.previous_location=None
                    token=(snapshot(h),app.keys.revision);app.requested=token
                    row={'id':len(rows)+1,'case_id':case['id'],'mode':mode,'field':field,'prefix':case['prefix'],'passed':False}
                    try:
                        if not items:
                            row['skipped']=True;rows.append(row);continue
                        if mode=='stale_result':app.keys.revision+=1
                        app.events.put(('choices',(token[0],token[1],items)));pump()
                        if mode=='stale_result':
                            assert not app.ghost.visible and snapshot(h)[2]==case['prefix']
                        else:
                            assert app.ghost.visible and app.choices.items
                            if field not in captured_fields:
                                ImageGrab.grab(win32gui.GetWindowRect(hwnd)).save(ROOT/'user_data/qa_ui'/('original_'+field.replace(' ','_')+'.png'))
                                captured_fields.add(field)
                            if mode.startswith('choose') or mode.endswith('accept'):
                                index=int(mode[-1])%len(items) if mode.startswith('choose') else (1 if mode=='down_accept' else -1)%len(items)
                                row['selected_index']=index;row['available_choices']=len(items)
                                if mode.endswith('accept'):
                                    app.events.put(('navigate',1 if mode=='down_accept' else -1));pump()
                                    assert app.choices.selected==index
                                    app.events.put(('accept',app.keys.revision))
                                else:app.events.put(('choose',(token,index)))
                                pump();assert snapshot(h)[2]==case['prefix']+items[index]['insert']
                                h.Run('Undo');h.Run('MoveParaEnd');assert snapshot(h)[2]==case['prefix']
                            elif mode=='escape':
                                app.events.put(('dismiss',None));pump();assert not app.ghost.visible and snapshot(h)[2]==case['prefix']
                            elif mode=='edited_text':
                                insert(h,' 추가');app.events.put(('choose',(token,0)));pump()
                                assert snapshot(h)[2]==case['prefix']+' 추가' and not app.ghost.visible
                            elif mode=='other_cell':
                                other=next(f for f in positions if f!=field);h.SetPos(*positions[other]);app.events.put(('choose',(token,0)));pump()
                                assert snapshot(h)[2]=='' and not app.ghost.visible
                                h.SetPos(*positions[field]);h.Run('MoveParaEnd');assert snapshot(h)[2]==case['prefix']
                        row['passed']=True
                    except Exception as exc:row['error']=repr(exc)
                    rows.append(row)
                clear(field);save()
                print(len(rows),'/',target,'; failed',report()['failed'],'skipped',report()['skipped_no_candidate'],flush=True)
            h.Clear(1)
    finally:
        save()
        if app:app.close()
        if h is not None:h.Clear(1);h.Quit()
        try:win32gui.SetForegroundWindow(original)
        except Exception:pass
        pythoncom.CoUninitialize()

if __name__=='__main__':main()
