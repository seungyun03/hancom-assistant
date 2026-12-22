"""Apply only the selected expression to an unchanged paragraph, in one undo step."""
def apply_choice(h, snap, choice):
    from hwp_assistant import snapshot, insert
    if snapshot(h)!=snap:
        raise ValueError('입력 위치나 내용이 바뀌었습니다. 새 추천을 선택하세요.')
    if choice.get('mode')!='append' or choice.get('remove') or choice.get('preview')!=snap[2]+choice.get('insert',''):
        raise ValueError('자동완성은 작성한 문장을 유지하는 이어쓰기만 적용할 수 있습니다.')
    remove=choice.get('remove','');text=choice['insert']
    # Replace the final character with itself + suffix to create an atomic edit.
    # Consecutive InsertText actions otherwise merge with the user's typing undo.
    if not remove and snap[2]:
        # A whitespace-only selection may be coalesced with the previous typing
        # action by Hancom. Include the preceding character as the undo anchor.
        anchor=max(0,len(snap[2].rstrip())-1)
        remove=snap[2][anchor:];text=remove+text
    original=tuple(h.GetPos())
    try:
        if remove:
            if not snap[2].endswith(remove):
                raise ValueError('바꿀 문장이 현재 입력과 다릅니다.')
            # Resolve text length to native HWP offsets, including inline controls.
            target=len(snap[2])-len(remove);lo=0;hi=original[2]
            while lo<hi:
                mid=(lo+hi)//2
                h.InitScan(0,0x11,original[1],0,original[1],mid)
                try:size=len(h.GetText()[1].rstrip('\r\n'))
                finally:h.ReleaseScan()
                if size<target:lo=mid+1
                else:hi=mid
            if not h.SelectText(original[1],lo,original[1],original[2]):
                raise ValueError('바꿀 문장을 선택하지 못했습니다.')
        if not insert(h,text):raise ValueError('선택한 표현을 입력하지 못했습니다.')
    except Exception:
        h.SetPos(*original);raise
