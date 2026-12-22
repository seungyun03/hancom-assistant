# 한글 작성 도우미

원본 HWPX 서식을 보존하며 내 정보 자동입력, 문맥 이어쓰기, 오류 검사를 제공하는 Windows 데스크톱 앱입니다.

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
