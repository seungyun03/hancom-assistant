"""Integration smoke test: writes only to a separate temporary Hancom instance."""
import _bootstrap
import win32com.client
from hwp_assistant import connect, snapshot, insert

def main():
    original=int(connect().XHwpWindows.Active_XHwpWindow.WindowHandle)
    h=win32com.client.DispatchEx('HWPFrame.HwpObject')
    assert int(h.XHwpWindows.Active_XHwpWindow.WindowHandle)!=original
    try:
        h.Run('FileNew')
        insert(h,'출장 업무 협의')
        assert snapshot(h)[2]=='출장 업무 협의'
        h.Run('MoveLeft')
        assert snapshot(h) is None, 'Mid-paragraph suggestions must be blocked'
        h.Run('MoveRight')
        insert(h,'를 진행합니다.')
        assert snapshot(h)[2]=='출장 업무 협의를 진행합니다.'
        print('PASS: Korean read, end detection, insertion', flush=True)
    finally:
        h.Clear(1)
        h.Quit()

if __name__=='__main__':
    main()
