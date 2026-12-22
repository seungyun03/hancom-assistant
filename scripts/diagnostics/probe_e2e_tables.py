import _bootstrap
import pythoncom,win32com.client
from app_core import Engine,ROOT
from template_baseline import coordinates,first_text
pythoncom.CoInitialize();h=win32com.client.DispatchEx('HWPFrame.HwpObject')
try:
 h.RegisterModule('FilePathCheckDLL','FilePathCheckerModule');h.XHwpWindows.Active_XHwpWindow.Visible=False
 h.Open(str(ROOT/Engine().catalog[4]['path']),'HWPX','')
 ctrl=h.HeadCtrl
 for i in range(10):
  if ctrl is None:break
  print('CTRL',ctrl.CtrlID,flush=True)
  if ctrl.CtrlID=='tbl':
   p=ctrl.GetAnchorPos(0);print('ANCHOR',p.Item('List'),p.Item('Para'),p.Item('Pos'))
   h.SetPosBySet(p);h.FindCtrl();h.Run('ShapeObjTableSelCell')
   print('CELL',h.GetPos(),coordinates(h),first_text(h),flush=True)
   for _ in range(4):h.Run('TableRightCell');print(h.GetPos(),coordinates(h),first_text(h),flush=True)
  ctrl=ctrl.Next
finally:
 h.Clear(1);h.Quit();pythoncom.CoUninitialize()
