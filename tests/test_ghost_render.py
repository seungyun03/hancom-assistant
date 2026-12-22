"""No visible windows, foreground changes, hooks, or key events; one hidden HWND test."""
import _bootstrap
import unittest
from unittest.mock import patch
from ghost_render import render_preview,render_suggestion_box, premultiplied_bgra
from ghost_text import GhostText

class RenderTests(unittest.TestCase):
    def test_suggestion_box_has_background_and_exact_acceptance(self):
        text,image=render_suggestion_box('추천 문장을 입력합니다.',20,280)
        self.assertEqual(text,'추천 문장을 입력합니다.')
        self.assertLessEqual(image.width,280)
        self.assertGreater(image.height,40)
        self.assertGreater(image.getpixel((2,2))[3],200)

    def test_box_at_right_edge_moves_inside_document(self):
        import win32gui
        previous=win32gui.GetForegroundWindow();ghost=GhostText(box_mode=True)
        try:
            with patch('ghost_text.caret_rect',return_value=(780,570,781,590,800,600)),patch('ghost_text.win32gui.GetWindowRect',return_value=(0,0,800,600)),patch('ghost_text.win32gui.SetWindowPos'):
                self.assertTrue(ghost.show(previous,'문서 안에 추천 박스를 표시합니다.'))
            x,y,w,h=ghost.position
            self.assertLessEqual(x+w,800);self.assertLessEqual(y+h,600)
            self.assertFalse(win32gui.IsWindowVisible(ghost.hwnd))
        finally:ghost.close()

    def test_empty_and_tiny_space_hidden(self):
        for text,width in [('',200),('   ',200),('추천',8)]:
            self.assertEqual(render_preview(text,18,width),('',None))

    def test_korean_preserved(self):
        text,image=render_preview(' 지원할 예정입니다.',18,400)
        self.assertEqual(text,' 지원할 예정입니다.')
        self.assertEqual(image.mode,'RGBA')
        self.assertLessEqual(image.width,400)

    def test_accepted_text_exactly_fits_preview(self):
        source=' 지원할 예정입니다. 신청서와 증빙자료를 제출해 주세요.'
        text,image=render_preview(source,20,100)
        self.assertTrue(source.startswith(text))
        self.assertLess(len(text),len(source))
        self.assertLessEqual(image.width,100)

    def test_no_magenta_color_fringes(self):
        _,image=render_preview('추천 테스트',20,400)
        raw=image.tobytes()
        pixels=[raw[i:i+4] for i in range(0,len(raw),4)]
        self.assertTrue(any(p[3]>0 for p in pixels))
        self.assertTrue(any(p[3]==0 for p in pixels))
        self.assertTrue(all(r==g==b and 0<=a<=175 for r,g,b,a in pixels))

    def test_native_alpha_is_premultiplied(self):
        _,image=render_preview('추천',20,100)
        raw=premultiplied_bgra(image)
        self.assertEqual(len(raw),image.width*image.height*4)
        for i in range(0,len(raw),4):
            b,g,r,a=raw[i:i+4]
            self.assertLessEqual(max(b,g,r),a)
            self.assertEqual(b,g);self.assertEqual(g,r)

    def test_newline_is_single_line(self):
        text,_=render_preview('첫째\n둘째',18,400)
        self.assertEqual(text,'첫째 둘째')

    def test_missing_caret_fails_closed(self):
        ghost=GhostText.__new__(GhostText)
        ghost.visible=False;ghost.hwnd=123
        with patch('ghost_text.caret_rect',return_value=None), patch('ghost_text.win32gui.ShowWindow') as show:
            self.assertFalse(ghost.show(123,'추천'))
            show.assert_not_called()

    def test_same_layout_does_not_redraw(self):
        ghost=GhostText.__new__(GhostText)
        rect=(100,100,101,120,800,600)
        ghost.vertical_offset=0;ghost.visible=True
        ghost.cache_key=('추천',rect,0)
        with patch('ghost_text.caret_rect',return_value=rect),patch('ghost_text.render_preview') as render:
            self.assertTrue(ghost.show(123,'추천'))
            render.assert_not_called()

    def test_native_bitmap_upload_without_showing_window(self):
        import win32gui
        previous=win32gui.GetForegroundWindow()
        ghost=GhostText()
        try:
            with patch('ghost_text.caret_rect',return_value=(100,100,101,120,800,600)), \
                 patch('ghost_text.win32gui.SetWindowPos'):
                self.assertTrue(ghost.show(previous,' 회색 추천'))
            self.assertFalse(win32gui.IsWindowVisible(ghost.hwnd))
            self.assertEqual(win32gui.GetForegroundWindow(),previous)
        finally:
            ghost.close()

if __name__=='__main__':unittest.main()
