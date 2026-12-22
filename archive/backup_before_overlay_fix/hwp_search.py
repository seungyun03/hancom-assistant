"""Scoped search without leaving Hancom dialog settings changed."""

def find_next(h,action,params):
    # Hancom's IgnoreMessage alone does not reliably suppress end-of-document prompts.
    # https://forum.developer.hancom.com/t/topic/2386/5
    # A document consisting only of a table positions MoveDocBegin AFTER the
    # table control. Allow wrapping; callers stop on repeated positions.
    previous=h.SetMessageBoxMode(0x00010000)
    try:
        params.SetItem('IgnoreMessage',1)
        return bool(action.Execute(params))
    finally:
        h.SetMessageBoxMode(previous if previous is not None else 0x000F0000)
