"""Embedding-based relevance of typed text to the original form (local only).

Score = 0.6 * (mean top-5 cosine to the public form corpus)
      + 0.4 * (mean top-3 cosine to the current original form's own texts)
      - 0.5 * (max cosine to off-topic chatter anchors)

Thresholds were calibrated with embeddinggemma on the collected forms:
related answers scored 0.16~0.41, everyday chatter / keyboard mashing -0.11~0.11.
"""
import re
import threading
from collections import OrderedDict
from pathlib import Path

import numpy as np

GREEN = 0.18   # >= : 적합(초록)
RED = 0.12     # <  : 경고(빨강), 그 사이는 주의(주황)

OFF_TOPIC = (
    '오늘 점심 메뉴와 맛집 이야기', '게임하고 놀았던 이야기', '친구와 연애 데이트 주말 약속',
    '날씨가 좋고 기분이 좋다는 잡담', '배고프고 졸리고 집에 가고 싶다', '아이돌 노래 가사와 드라마 감상',
    '반려동물 고양이 강아지 이야기', '의미 없는 글자 반복 ㅋㅋㅋ ㅎㅎㅎ',
)


def compact(text):
    return re.sub(r'\s+', '', text or '')


def eligible(text):
    """Only score prose long enough to carry meaning."""
    body = compact(text)
    letters = re.findall(r'[가-힣A-Za-z]', body)
    return len(body) >= 8 and len(letters) >= 5


def percent(score):
    """Display value: red 0~39, orange 40~59, green 60~100."""
    return int(round(float(np.interp(score, [-0.1, RED, GREEN, 0.45], [0, 40, 60, 100]))))


def level_of(score):
    return 'ok' if score >= GREEN else 'error' if score < RED else 'warning'


def message(level, score, template='', field=''):
    """Short (<= 7 words) text for the box under the caret."""
    value = percent(score)
    if level == 'ok':
        return f'● 적합 (관련도 {value})'
    if level == 'warning':
        return f'● 주의 (관련도 {value}) 더 구체적으로 작성하세요'
    return f'● 경고 (관련도 {value}) 서식과 무관한 내용'


class RelevanceScorer:
    """Asynchronous, cached scorer. The UI thread never waits for embeddings."""

    def __init__(self, engine):
        self.engine = engine
        self.lock = threading.Lock()
        self.ref_lock = threading.Lock()
        self.cache = OrderedDict()
        self.refs = {}
        self.off = None
        self.version = 0
        self.error = ''
        self.pending = None
        self.queued = None
        self.worker = None

    # ---------- public API ----------
    def lookup(self, source, template, field, text):
        """Return a cached result dict, or None while it is computed in the background."""
        return self.lookup_many(source, template, field, [text]).get(text)

    def lookup_many(self, source, template, field, texts):
        """{text: result} for the texts already scored (result may be None for original
        form text); the rest are scored in the background, sentences in one batch."""
        found, missing = {}, []
        with self.lock:
            for text in texts:
                key = (str(source or ''), template or '', field or '', text)
                if key in self.cache:
                    self.cache.move_to_end(key)
                    found[text] = self.cache[key]
                elif key != self.pending and key not in missing:
                    missing.append(key)
            if missing:
                # Latest request wins: typing quickly does not build a backlog.
                self.queued = missing
                if self.worker is None or not self.worker.is_alive():
                    self.worker = threading.Thread(target=self._run, daemon=True)
                    self.worker.start()
        return found

    def similarity(self, texts, candidates):
        """Mean cosine of each candidate to the given original texts (position grounding)."""
        texts = [t for t in texts if t and t.strip()]
        if not texts or not candidates:
            return [0.0] * len(candidates)
        reference = self.engine.embed(texts)
        vectors = self.engine.embed(list(candidates))
        return [float((reference @ v).max()) for v in vectors]

    def score(self, source, template, field, text):
        """Synchronous score (used by the worker and by tests)."""
        vector = self.engine.embed([text[:1500]])[0]
        texts, refs = self._references(source, template)
        if texts and compact(text) in {compact(t) for t in texts}:
            return None  # Unchanged original form text is not the user's answer.
        corpus = self.engine.vectors.get('corpus')
        c5 = float(np.sort(corpus @ vector)[-5:].mean()) if corpus is not None and len(corpus) else None
        t3 = float(np.sort(refs @ vector)[-3:].mean()) if refs is not None and len(refs) else None
        if c5 is None and t3 is None:
            return None
        if c5 is None:
            c5 = t3 - 0.1
        if t3 is None:
            t3 = c5 + 0.1  # Form texts typically score ~0.1 above corpus chunks.
        off = float((self._off_topic() @ vector).max())
        value = 0.6 * c5 + 0.4 * t3 - 0.5 * off
        level = level_of(value)
        nearest = ''
        if refs is not None and len(refs):
            nearest = texts[int(np.argmax(refs @ vector))].strip().splitlines()[0][:60]
        return {'level': level, 'score': value, 'percent': percent(value),
                'reason': message(level, value, template, field), 'nearest': nearest}

    # ---------- internals ----------
    def _run(self):
        while True:
            with self.lock:
                batch = self.queued or []
                key = batch[0] if batch else None
                self.queued = batch[1:] or None
                self.pending = key
                if key is None:
                    return
            try:
                result = self.score(*key)
                with self.lock:
                    self.cache[key] = result
                    while len(self.cache) > 256:
                        self.cache.popitem(last=False)
                    self.error = ''
                    self.version += 1
            except Exception:
                with self.lock:
                    self.error = '관련도 검사 실패 · 로컬 모델 상태를 확인하세요.'
                    self.version += 1
            finally:
                with self.lock:
                    self.pending = None

    def _off_topic(self):
        with self.ref_lock:
            if self.off is None:
                self.off = self.engine.embed(list(OFF_TOPIC))
            return self.off

    def prewarm(self, source, template=''):
        """Embed the original form's texts in the background as soon as a document is attached,
        so the first judgement does not wait several seconds."""
        def work():
            try:
                self._off_topic()
                self._references(source, template)
            except Exception:
                pass
        threading.Thread(target=work, daemon=True).start()

    def _references(self, source, template):
        with self.ref_lock:
            return self._load_references(source, template)

    def _load_references(self, source, template):
        has_file = bool(source) and Path(str(source)).is_file()
        key = (str(source), '') if has_file else ('', template or '')
        if key in self.refs:
            return self.refs[key]
        texts = []
        try:
            from hwpx_preserve import inspect_document
            paths = []
            if source and Path(str(source)).is_file():
                paths.append(Path(str(source)))
            elif template:
                from app_core import ROOT
                name = re.sub(r'\s*\(\d+\)$', '', template).strip()
                paths += [ROOT / x['path'] for x in self.engine.catalog
                          if x['name'] == name or x['name'].split(' · ')[0] == name]
            seen = set()
            for path in paths[:3]:
                for group in inspect_document(path)['groups']:
                    text = group['text'].strip()
                    if len(compact(text)) >= 2 and compact(text) not in seen:
                        seen.add(compact(text))
                        texts.append(text[:1500])
        except Exception:
            texts = []
        vectors = None
        if texts:
            texts = texts[:600]
            vectors = self._cached_vectors(texts)
        self.refs[key] = (texts, vectors)
        return self.refs[key]

    def _cached_vectors(self, texts):
        """Form texts are embedded once and kept on disk (user_data/ref_vectors), so
        restarting the app does not delay the first judgement or suggestion."""
        import hashlib
        from app_core import DATA
        digest = hashlib.sha256('\x1f'.join(texts).encode('utf-8')).hexdigest()[:24]
        folder = DATA / 'ref_vectors'
        path = folder / (digest + '.npy')
        try:
            cached = np.load(path)
            if cached.shape[0] == len(texts):
                return cached
        except (OSError, ValueError):
            pass
        vectors = np.vstack([self.engine.embed(texts[i:i + 24]) for i in range(0, len(texts), 24)])
        try:
            folder.mkdir(exist_ok=True)
            np.save(path, vectors)
        except OSError:
            pass
        return vectors
