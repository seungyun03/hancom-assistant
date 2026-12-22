import _bootstrap
import json,tempfile,time,sys
import pythoncom,win32com.client
from app_core import ROOT,Engine,reserve_copy
from live_validation import check_labeled_document,LiveValidator
def main():
 pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject');rows=[]
 try:
  h.XHwpWindows.Active_XHwpWindow.Visible=False;h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule')
  with tempfile.TemporaryDirectory(ignore_cleanup_errors=True) as temp:
   items=Engine().catalog
   if len(sys.argv)>1:items=[items[int(sys.argv[1])]]
   for item in items:
    path=reserve_copy(ROOT/item['path'],temp,item['id']);assert h.Open(str(path),'HWPX','')
    validator=LiveValidator();validator.set_source(ROOT/item['path'])
    pos=tuple(h.GetPos());start=time.monotonic();issues=check_labeled_document(h,validator,item['name'])
    rows.append({'name':item['name'],'seconds':round(time.monotonic()-start,2),'issues':issues,'caret_preserved':tuple(h.GetPos())==pos})
    report='qa_manual_scan.json' if len(sys.argv)==1 else 'qa_manual_single_'+sys.argv[1]+'.json'
    (ROOT/'user_data'/report).write_text(json.dumps(rows,ensure_ascii=False,indent=2),encoding='utf-8')
    print(len(rows),len(issues),rows[-1]['seconds'],flush=True);h.Clear(1)
 finally:h.Clear(1);h.Quit();pythoncom.CoUninitialize()
if __name__=='__main__':main()
