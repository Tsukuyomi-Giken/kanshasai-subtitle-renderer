# 파일과 폴더

실행 폴더는 `kanshasai-subtitle-renderer.exe`가 있는 폴더입니다. 소스에서 실행할 때는 저장소 루트입니다.

## 배포 패키지에 들어 있는 파일

| 경로 | 내용 |
| --- | --- |
| `kanshasai-subtitle-renderer.exe`, `_internal/` | 콘솔 프로그램. 둘을 함께 두어야 합니다 |
| `subtitles/` | 빈 폴더. [직접 준비한 자막](web-console.md#자막)을 넣습니다 |
| `subtitle-renderer/` | 자막을 그리는 구성 요소와 그 라이선스. 없거나 변경되면 자막이 표시되지 않습니다 |
| `steamvr-overlay/` | SteamVR 구성 요소: SteamVR 패널, 그리고 헤드셋과 VRChat 창의 자막. 삭제해도 되며, 삭제하면 OBS나 브라우저에서만 자막을 표시할 수 있습니다 |
| `plugin.json`, `panel/` | [이 도구를 불러오는 다른 프로그램](../../maintenance/plugin.md) (중국어 간체)이 사용합니다. 직접 실행할 때는 필요 없습니다 |
| `README.txt` | 간단한 사용 설명 |
| `LICENSE.txt` | 이 소프트웨어의 라이선스: MPL-2.0 |

`steamvr-overlay/`를 삭제하기 전에 먼저 [SteamVR과 함께 자동 시작](web-console.md#steamvr과-함께-자동-시작)의 체크를 해제하세요.

새 버전으로 바꿀 때는 `subtitles`에 있는 자막과 `kanshasai-subtitle-renderer.config.json`을 새 폴더로 복사합니다.

## 도구가 기록하는 파일

| 위치 | 내용 |
| --- | --- |
| 실행 폴더의 `kanshasai-subtitle-renderer.config.json` | [저장되는 설정](web-console.md#저장되는-설정) |
| 실행 폴더의 `subtitles/` | [가져온 자막](web-console.md#자막-가져오기). 가져오는 동안에는 `.import-`로 시작하는 임시 폴더가 안에 있으며, 가져오기가 끝나면 삭제됩니다 |
| `%LocalAppData%\Kanshasai-Subtitle-Renderer\overlay-webview` | SteamVR 구성 요소가 웹 페이지를 표시할 때 생기는 브라우저 파일 |
| 임시 폴더의 `kanshasai-subtitle-renderer-overlay-*` | SteamVR 구성 요소의 실행 상태. 종료하면 자동으로 삭제됩니다 |

도구를 삭제할 때는 먼저 콘솔을 닫은 다음, 도구의 폴더와 `%LocalAppData%\Kanshasai-Subtitle-Renderer`를 삭제합니다.

## 읽기만 하는 파일

도구는 아래 파일을 읽기만 하고 수정하지 않습니다:

| 위치 | 용도 |
| --- | --- |
| `%USERPROFILE%\AppData\LocalLow\VRChat\VRChat`에 있는 가장 최신 `output_log_*.txt` | 라이브 월드에 있는지, 공연이 어디까지 진행됐는지 알아냅니다 |
| 같은 폴더의 `config.json` | VRChat의 캐시 위치를 찾습니다 |
| 감사제 라이브 월드의 캐시 | 공연 시작 시간을 알아냅니다 |

가장 최신 로그는 파일 이름에 적힌 시각으로 판단합니다. 폴더에 날짜가 미래인 로그가 있으면 도구는 이번 공연의 기록을 읽지 못합니다. [공연이 시작됐는데도 “공연 시작 대기 중”으로 표시됩니다](faq.md#공연이-시작됐는데도-공연-시작-대기-중으로-표시됩니다)를 참고하세요.

로그에 있는 플레이어 이름과 ID는 보관하지 않습니다.

### 라이브 캐시의 위치

캐시는 `Cache-WindowsPlayer` 폴더 안에 있는 `__data` 파일 하나입니다. VRChat에서 감사제 라이브 월드에 한 번 들어간 뒤에야 생깁니다. 기본 위치는 다음과 같습니다:

```text
%USERPROFILE%\AppData\LocalLow\VRChat\VRChat\Cache-WindowsPlayer\<폴더>\<폴더>\__data
```

VRChat의 `config.json`에서 `cache_directory`로 캐시 위치를 바꿨으면 바꾼 위치를 자동으로 사용합니다.

자동으로 감지하지 못하면 콘솔의 “VRChat 캐시 위치”에 전체 경로를 입력합니다. 아래 중 어느 것이든 됩니다:

- `Cache-WindowsPlayer` 폴더, 또는 그 폴더가 바로 들어 있는 폴더
- 라이브 월드의 `__data` 파일, 또는 그 파일이 있는 폴더
- VRChat의 `config.json`, 또는 그 파일이 있는 폴더

## 관련 문서

- [콘솔](web-console.md)
- [자주 묻는 질문](faq.md)
