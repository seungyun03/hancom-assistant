"""Installed-package diagnostics; no user document is opened or edited."""
import json
import socket
from pathlib import Path
import winreg
from app_core import ROOT, Engine, MODEL, EMBED, ensure_runtime


def run():
    original_connect = socket.socket.connect
    destinations = set()
    def local_connect(sock, address):
        if address[0] not in ('127.0.0.1', '::1'):
            raise RuntimeError('External connection blocked during installation check')
        destinations.add(str(address))
        return original_connect(sock, address)
    socket.socket.connect = local_connect
    try:
        ensure_runtime()
        engine = Engine()
        vectors = engine.embed(['설치된 로컬 모델 작동 확인'])
        reply = engine.post('generate', {'model': MODEL, 'prompt': '한국어로 인사 한 문장만 작성하세요.',
                            'stream': False, 'keep_alive': 0,
                            'options': {'num_predict': 24, 'temperature': 0}}, timeout=240)
        assert vectors.shape[0] == 1 and vectors.shape[1] > 0
        assert reply.get('response', '').strip()
        with winreg.OpenKey(winreg.HKEY_CLASSES_ROOT, r'HWPFrame.HwpObject\CLSID') as key:
            assert winreg.QueryValueEx(key, '')[0]
        result = {'ok': True, 'root': str(ROOT), 'templates': len(engine.catalog),
                  'embedding_shape': list(vectors.shape), 'models': [MODEL, EMBED],
                  'generation': reply['response'], 'python_connections': sorted(destinations),
                  'external_python_connections_blocked': True, 'hancom_registered': True}
        (ROOT/'user_data/installation_check.json').write_text(
            json.dumps(result, ensure_ascii=False, indent=2), encoding='utf-8')
    finally:
        socket.socket.connect = original_connect
