"""Insert a saved signature into an empty signature placeholder in the open copy."""
import re
from pathlib import Path
from hwp_search import find_next

def fill_signature(h,profile):
    image=profile.get('서명파일','')
    if not image:return 0
    if not Path(image).is_file():raise ValueError('저장된 서명 이미지 파일을 찾지 못했습니다. 내 정보에서 다시 선택하세요.')
    if h.GetSelectedPos()[0]:return 0
    original=tuple(h.GetPos());count=0
    try:
        for marker in ('(서명 또는 인)','(서명 또는 날인)'):
            h.Run('MoveDocBegin')
            a=h.CreateAction('RepeatFind');p=a.CreateSet();a.GetDefault(p)
            p.SetItem('FindString',marker);p.SetItem('Direction',0);p.SetItem('IgnoreMessage',1)
            if not find_next(h,a,p):continue
            h.Run('MoveParaEnd');pos=tuple(h.GetPos())
            if not pos[0]:continue
            h.Run('MoveListEnd');end=tuple(h.GetPos());parts=[]
            for para in range(end[1]+1):
                h.InitScan(0,0x11,para,0,para,2147483647)
                try:parts.append(h.GetText()[1])
                finally:h.ReleaseScan()
            if re.sub(r'\s+','',''.join(parts))!=re.sub(r'\s+','',marker):continue
            h.SetPos(pos[0],pos[1],0)
            picture=h.InsertPicture(str(Path(image).resolve()),True,1,False,False,0,22,8)
            if not picture:raise ValueError('한글에서 서명 이미지를 삽입하지 못했습니다.')
            # Remove only the consumed placeholder, leaving the original table intact.
            if find_next(h,a,p):
                if h.GetPos()[0]==pos[0]:h.Run('Delete')
                else:raise ValueError('서명은 삽입했지만 안내 문구를 제거하지 못했습니다. 해당 칸을 확인하세요.')
            else:raise ValueError('서명은 삽입했지만 안내 문구를 찾지 못했습니다. 해당 칸을 확인하세요.')
            count+=1
            break
    finally:h.SetPos(*original)
    return count
