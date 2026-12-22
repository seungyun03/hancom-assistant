"""Render in desktop PowerPoint and confirm embedded GIF playback in slideshow."""
import ctypes
ctypes.windll.shcore.SetProcessDpiAwareness(2)
import json,time,hashlib
from pathlib import Path
import pythoncom,win32com.client,win32gui,win32con,win32process,psutil
from PIL import Image,ImageGrab,ImageChops,ImageDraw

ROOT=Path(__file__).resolve().parent.parent
OUT=ROOT/'deliverables/service_intro';PREVIEW=OUT/'preview';PREVIEW.mkdir(exist_ok=True)
pythoncom.CoInitialize();app=None;presentation=None;show=None
try:
    app=win32com.client.DispatchEx('PowerPoint.Application')
    app.Visible=True
    presentation=app.Presentations.Open(str(OUT/'한글작성도우미_서비스소개_수정본.pptx'),True,False,True)
    for index in range(1,presentation.Slides.Count+1):
        presentation.Slides(index).Export(str(PREVIEW/f'slide_{index:02}.png'),'PNG',1600,900)
    settings=presentation.SlideShowSettings;settings.ShowType=2
    show=settings.Run();show.View.GotoSlide(9)
    time.sleep(1);windows=[];diagnostic=[]
    def find_show(hwnd,_):
        if not win32gui.IsWindowVisible(hwnd):return
        if psutil.Process(win32process.GetWindowThreadProcessId(hwnd)[1]).name().lower()!='powerpnt.exe':return
        cls=win32gui.GetClassName(hwnd);title=win32gui.GetWindowText(hwnd);diagnostic.append((cls,title))
        if cls=='screenClass' or '슬라이드 쇼' in title or 'Slide Show' in title:windows.append(hwnd)
    win32gui.EnumWindows(find_show,None)
    assert windows,repr(diagnostic)
    hwnd=windows[-1];win32gui.MoveWindow(hwnd,70,70,1500,900,True)
    win32gui.ShowWindow(hwnd,win32con.SW_SHOW)
    try:win32gui.SetForegroundWindow(hwnd)
    except Exception:pass
    samples=[]
    for i in range(4):
        time.sleep(2);pythoncom.PumpWaitingMessages()
        rect=win32gui.GetWindowRect(hwnd);image=ImageGrab.grab(rect)
        image.save(PREVIEW/f'gif_playback_{i}.png');samples.append(image)
    changed=[]
    for a,b in zip(samples,samples[1:]):
        diff=ImageChops.difference(a,b).convert('L')
        changed.append(sum(n for value,n in enumerate(diff.histogram()) if value>20))
    assert max(changed)>5000,changed
    report={'powerpoint_opened':True,'slides_rendered':presentation.Slides.Count,
            'slideshow_gif_verified':True,'frame_changed_pixels':changed}
    (OUT/'powerpoint_verification.json').write_text(json.dumps(report,indent=2),encoding='utf-8')
    sheet=Image.new('RGB',(1280,((presentation.Slides.Count+1)//2)*382),'#eaf6ff')
    for i in range(presentation.Slides.Count):
        im=Image.open(PREVIEW/f'slide_{i+1:02}.png');im.thumbnail((620,349))
        x=10+(i%2)*640;y=12+(i//2)*382;sheet.paste(im,(x,y))
    sheet.save(OUT/'슬라이드_미리보기.png')
    print(json.dumps(report),flush=True)
finally:
    if show:
        try:show.View.Exit()
        except Exception:pass
    if presentation:
        try:presentation.Close()
        except Exception:pass
    if app:
        try:
            if app.Presentations.Count==0:app.Quit()
        except Exception:pass
    pythoncom.CoUninitialize()
