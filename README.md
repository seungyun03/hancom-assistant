# 한글 작성 도우미

원본 HWPX 서식을 보존하며 내 정보 자동입력, 문맥 이어쓰기, 오류 검사를 제공하는 Windows 데스크톱 앱입니다.

## 설치해서 사용하기

[전체 설치 파일 다운로드](https://github.com/seungyun03/hancom-assistant/releases/tag/v1.0.0)

릴리스에서 아래 5개 파일을 **모두 같은 폴더**에 다운로드한 뒤 `HancomAssistant-Setup.exe`를 실행하세요.

- `HancomAssistant-Setup.exe`
- `HancomAssistant-Setup-1.bin`
- `HancomAssistant-Setup-2.bin`
- `HancomAssistant-Setup-3.bin`
- `HancomAssistant-Setup-4.bin`

설치 묶음은 약 7.02GB이며 로컬 AI 실행기, EXAONE·EmbeddingGemma 모델, 서식과 앱 실행 파일을 포함합니다. Python·Ollama를 별도로 설치할 필요가 없습니다. Windows 10/11 64비트와 Windows용 한컴 한글은 별도로 필요합니다. 모델 이용 조건은 `packaging/licenses/`를 확인하세요.

저장소의 `HancomAssistant.exe`는 개발 폴더용 실행 파일입니다. 같은 폴더의 `src/`, `data/`와 로컬 AI 실행 환경이 필요하므로, 일반 사용자는 위 설치 묶음을 사용하세요. GitHub의 **Download ZIP**에는 대용량 모델이 포함되지 않습니다.

## 개발

실행은 `HancomAssistant.exe` 또는 `start_assistant.cmd`, 개발 실행은 `python launch.py`입니다.

- [사용 방법](ASSISTANT_USAGE.txt)
- [아키텍처](docs/ARCHITECTURE.md)
- [변경 내용과 검증 범위](docs/IMPLEMENTATION_REPORT.md)
- [빌드 안내](docs/APP_BUILD.txt)

핵심 코드는 `src/hancom_assistant/`, 개발 도구는 `scripts/`, 회귀 검사는 `tests/`에 있습니다.

```powershell
python scripts/qa_suite.py
python scripts/qa_dropdown_flows.py
python scripts/qa_completion_hancom.py
```

한글 COM 검사는 동시에 실행하지 마세요. 사용자 문서와 별도의 임시 문서로 검사합니다.
