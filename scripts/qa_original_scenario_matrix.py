"""Replay independent pause scenarios in original blank cells; report absence as absence."""
import _bootstrap
import argparse,hashlib,json,tempfile,time
from unittest.mock import patch
import tkinter as tk
import pythoncom,win32com.client,win32gui
from app_core import ROOT,Engine,reserve_copy,save_json,MODEL
from hwp_assistant import App,insert,snapshot
from qa_original_blank_completion import locate_blank,focus_test_window
from qa_completion_cases import cases

def main():
 parser=argparse.ArgumentParser();parser.add_argument('--limit',type=int,default=1000);parser.add_argument('--start',type=int,default=0);parser.add_argument('--model',default=MODEL)
 args=parser.parse_args();matrix=cases()[args.start:args.start+args.limit]
 import app_core
 app_core.MODEL=args.model
 original=win32gui.GetForegroundWindow();pythoncom.CoInitialize();h=None;app=None;rows=[]
 item=next(t for t in Engine().catalog if t['id']=='593a9e4bc404f4e1');source=ROOT/item['path'];digest=hashlib.sha256(source.read_bytes()).hexdigest()
 report_path=ROOT/'user_data'/f'qa_original_matrix_{args.start}_{len(matrix)}.json'
 def report():
  return {'model':args.model,'scenario_version':2,'source':item['name'],'total':len(rows),'target':len(matrix),'completed':len(rows)==len(matrix),
          'shown':sum(r.get('visible',False) for r in rows),'no_candidate':sum(not r.get('visible',False) for r in rows),
          'application_failures':sum(r.get('application_failure',False) for r in rows),
          'original_hash_unchanged':digest==hashlib.sha256(source.read_bytes()).hexdigest(),
          'real_original_blank_cells':True,'text_entry':'COM; displayed native menu and real application event path',
          'semantic_quality_certified':False,'cases':rows}
 try:
  h=win32com.client.DispatchEx('HWPFrame.HwpObject');h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule');h.XHwpWindows.Active_XHwpWindow.Visible=True
  with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
   path=reserve_copy(source,temp,'original-matrix');assert h.Open(str(path),'HWPX','')
   positions={field:locate_blank(h,field)[1] for field in ('개발 목표','개발 방법','기대효과')}
   root=tk.Tk();root.withdraw()
   with patch('app_core.Profile.load',return_value={}),patch.object(root,'after',return_value='qa'):app=App(root)
   app.hwp=h;app.workspace.created[str(path.resolve())]=item;app.workspace.live_validator.store=None
   hwnd=int(h.XHwpWindows.Active_XHwpWindow.WindowHandle);focus_test_window(hwnd)
   def pump():
    app.last_document_check=time.monotonic()
    with patch.object(root,'after',return_value='qa'):app.tick()
    root.update();pythoncom.PumpWaitingMessages();time.sleep(.02)
   for case in matrix:
    h.SetPos(*positions[case['field']]);assert not snapshot(h)[2].strip()
    if win32gui.GetForegroundWindow()!=hwnd:focus_test_window(hwnd)
    app.reset();app.last=None;app.previous_location=None
    insert(h,case['prefix']);h.Run('MoveParaEnd');started=time.monotonic();requested=False
    while time.monotonic()-started<25:
     pump();requested=requested or app.requested is not None
     if app.ghost.visible and app.choices.items:break
     if requested and not app.busy and not app.choices.items:break
    choices=list(app.choices.items);visible=bool(choices and app.ghost.visible)
    row={k:case[k] for k in ('id','field','prefix','category')}
    row.update(visible=visible,seconds=round(time.monotonic()-started,2),choices=[x['insert'] for x in choices],application_failure=False)
    if visible:
     index=case['id']%len(choices);app.events.put(('choose',(app.choices.token,index)));pump()
     row['prefix_preserved']=snapshot(h)[2]==case['prefix']+choices[index]['insert']
     h.Run('Undo');h.Run('MoveParaEnd');row['undo_restored']=snapshot(h)[2]==case['prefix']
     if not row['undo_restored']:row['undo_actual']=snapshot(h)[2]
     row['application_failure']=not(row['prefix_preserved'] and row['undo_restored'])
    else:row['ui_message']=app.label.cget('text')
    app.reset()
    h.SetPos(*positions[case['field']]);h.Run('MoveParaEnd');end=tuple(h.GetPos())
    if end[2]:h.SelectText(end[1],0,end[1],end[2]);h.Run('Delete')
    h.SetPos(*positions[case['field']]);assert not snapshot(h)[2].strip()
    rows.append(row)
    if len(rows)%10==0:save_json(report_path,report());print(len(rows),'/',len(matrix),'shown',sum(r['visible'] for r in rows),'apply failures',sum(r['application_failure'] for r in rows),flush=True)
   h.Clear(1)
  save_json(report_path,report())
 finally:
  if rows:save_json(report_path,report())
  if app:app.close()
  if h is not None:h.Clear(1);h.Quit()
  try:win32gui.SetForegroundWindow(original)
  except Exception:pass
  pythoncom.CoUninitialize()

if __name__=='__main__':main()
