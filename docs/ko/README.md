# Kanshasai Subtitle Renderer

[简体中文](../../README.md) | [繁體中文](../zh-TW/README.md) | [日本語](../ja/README.md) | [English](../en/README.md) | **한국어** | [Tiếng Việt](../vi/README.md)

한국어 문서는 기계 번역으로 작성되었습니다.

VRChat에서 츠쿠요미 감사제 라이브를 볼 때 직접 준비한 자막을 표시하고, 공연 시간에 자동으로 맞춥니다.

- SteamVR로 플레이할 때는 자막이 헤드셋 안에 표시됩니다.
- SteamVR 없이 플레이할 때는 자막이 VRChat 창 위에 표시됩니다.
- 브라우저나 OBS에 표시할 수도 있으며, 배경을 투명하게 할 수 있습니다.

도구는 VRChat의 로그와 라이브 월드의 캐시를 읽기만 하고, VRChat의 파일은 수정하지 않습니다.

도구에는 자막이 들어 있지 않으므로 직접 준비해야 합니다.

다른 프로그램에서 이 도구를 실행하고, 그 프로그램의 페이지에 “자막” 항목을 표시할 수도 있습니다. [다른 프로그램에서 불러오기](../maintenance/plugin.md) (중국어 간체)를 참고하세요.

## 필요한 것

- 64비트 Windows와 VRChat Windows 클라이언트.
- 직접 준비한 자막 파일: `.ass`, `.ssa`, `.srt` 또는 `.vtt`. 요건은 [자막 파일 형식](reference/web-console.md#자막-파일-형식)을 참고하세요.
- 헤드셋이나 VRChat 창에 표시하려면 [WebView2 런타임](https://developer.microsoft.com/microsoft-edge/webview2/)이 필요합니다. Windows 11에는 기본으로 들어 있고, Windows 10에도 대개 이미 설치되어 있습니다.
- 헤드셋 안에 표시하려면 SteamVR로 VRChat을 실행해야 합니다.

## 빠른 시작

1. [GitHub Releases](https://github.com/Tsukuyomi-Giken/kanshasai-subtitle-renderer/releases)에서 `kanshasai-subtitle-renderer@<버전>-windows-x64.7z`를 내려받아 7-Zip으로 “다운로드” 같은 일반 폴더에 압축을 풉니다.
2. `kanshasai-subtitle-renderer.exe`를 실행합니다. 브라우저에 콘솔이 열립니다. 공연이 끝날 때까지 명령 창을 닫지 마세요.
3. “자막” 항목에서 “파일 선택…”을 눌러 자막 파일을 가져옵니다.
4. VRChat에서 감사제 라이브 월드에 들어갑니다. 공연이 시작되면 자막이 자동으로 나타납니다.

각 단계에서 무엇이 보이는지는 [빠른 시작](guide/getting-started.md)을 참고하세요.

## 문서

전체 목록은 [문서 목록](../README.md) (중국어 간체)에 있습니다. 자주 쓰는 문서:

- [빠른 시작](guide/getting-started.md)
- [콘솔](reference/web-console.md): 페이지, 설정, 자막이 표시되는 조건, API
- [자주 묻는 질문](reference/faq.md)
- [자막 팩과 자막 형식](../maintenance/subtitles.md) (중국어 간체): 자막 팩 만들기
- [개발과 테스트](../maintenance/development.md) (중국어 간체)

## 소스에서 실행

Python 3.9 이상과 [uv](https://docs.astral.sh/uv/)가 필요합니다. 저장소 루트에서 실행합니다:

```powershell
uv sync
uv run python packaging/build_renderer.py
uv run python -m kanshasai_subtitle_renderer
```

가져온 자막은 저장소 루트의 `subtitles` 폴더에 들어갑니다. 헤드셋이나 VRChat 창에 자막을 표시하려면 [SteamVR 구성 요소 빌드](../maintenance/steamvr-overlay.md#构建) (중국어 간체)도 필요합니다.

## 폴더 구성

| 경로 | 내용 |
| --- | --- |
| [`kanshasai_subtitle_renderer/`](../../kanshasai_subtitle_renderer/) | 콘솔: Python 프로그램, 페이지, 번역 |
| [`steamvr-overlay/`](../../steamvr-overlay/) | SteamVR 구성 요소: 헤드셋과 VRChat 창에 자막을 표시하는 Windows 프로그램(C++) |
| [`packaging/`](../../packaging/) | 빌드 및 패키징 스크립트, 배포 패키지에 함께 들어가는 설명서, 전체 제목 글꼴 |
| [`scripts/`](../../scripts/) | 버전 번호와 변경 기록을 갱신하는 스크립트 |
| [`.changeset/`](../../.changeset/README.md) (중국어 간체) | 아직 릴리스하지 않은 변경 설명 |
| [`tests/`](../../tests/) | 테스트 |
| [`docs/`](../README.md) (중국어 간체) | 문서 |

## 라이선스

Copyright (C) 2027 月读技研（Tsukuyomi-Giken）× 上海辉夜幻乐团（Team Shanghai Kaguya）

Kanshasai Subtitle Renderer는 오픈 소스 소프트웨어이며, [Mozilla 공용 라이선스 2.0](../../LICENSE)(MPL-2.0)에 따라 배포되고 어떠한 보증도 제공하지 않습니다.

도구와 함께 배포되는 다른 구성 요소에는 각각의 라이선스가 있습니다:

| 구성 요소 | 라이선스 |
| --- | --- |
| 자막 렌더러(JASSUB) | [`packaging/subtitle-renderer/LICENSES.txt`](../../packaging/subtitle-renderer/LICENSES.txt) |
| SteamVR 구성 요소가 사용하는 OpenVR과 WebView2 | 배포 패키지의 `steamvr-overlay/LICENSES.txt`. [SteamVR 구성 요소](../maintenance/steamvr-overlay.md) (중국어 간체) 참고 |
| 제목 글꼴 Kaguya Pop Sans | [`OFL.txt`](../../kanshasai_subtitle_renderer/static/fonts/OFL.txt) |
