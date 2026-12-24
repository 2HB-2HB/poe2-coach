# POE2 Coach (POE2 코치)

Path of Exile 2 개인용 도우미 (Windows). 아이템 평가, 제작 코치, 패시브/아틀라스 길 안내 화살표, 레벨 가이드, 시세.
계산은 공식 Path of Building 2 엔진으로 해요.

## 설치
[최신 릴리스](https://github.com/2HB-2HB/poe2-coach/releases/latest)에서 `POE2Coach-Setup-<버전>.exe`를 받아 실행하세요.
관리자 권한 없이 `%LOCALAPPDATA%\Programs\POE2Coach`에 설치돼요. 켤 때마다 새 버전을 확인하고, 물어본 뒤 업데이트해요.
자세한 사용법은 [docs/사용법.txt](docs/사용법.txt).

## 화면
[화면 모음 · 바뀐 점 전·후 스크린샷](screenshots/README.md)

## 계정 안전 원칙
- 게임에 키보드/마우스 입력을 보내지 않아요 (자동화 없음).
- 게임 메모리, 네트워크를 읽지 않아요. 파일은 설정에서 "게임 로그 읽기"를 켰을 때만 게임의 Client.txt 하나를 읽기만 해요 (기본 꺼짐, 새 줄만).
- 클립보드/화면은 단축키를 누른 순간 한 번만 읽어요.
- "패시브 화살표 따라가기"를 켜면 마우스 움직임(끌기·휠)만 관찰해요. 입력을 막거나 바꾸거나 보내지 않아요 (기본 꺼짐).
- 인터넷: 버튼을 누를 때 + 켤 때 업데이트 확인 한 번 (끌 수 있음).

## 폴더
| 폴더 | 내용 |
|---|---|
| `app/` | 앱 (Python + Tk). `app/poe2coach/update.py` 가 업데이트 |
| `launcher/` | `POE2Coach.exe` (번들 파이썬 실행, 받아 둔 업데이트 적용) |
| `installer/` | NSIS 설치 스크립트 |
| `tools/` | 데이터 생성, `make_release.py` (릴리스 만들기) |
| `tests/` | `python -m unittest discover -s tests` |

## 릴리스 만들기
큰 파일(번들 파이썬, PoB2 엔진, 패시브 트리)은 git에 없고, `base-*` 프리릴리스에 `POE2Coach-base-<id>.zip`으로 올라가 있어요.
```
python tools/make_release.py --base POE2Coach-base-<id>.zip --out dist
```
`dist/`의 `POE2Coach-Setup-<v>.exe`, `POE2Coach-app-<v>.zip`, `update.json`, `SHA256SUMS.txt`를 `v<버전>` 릴리스에 올리면
설치된 앱들이 다음 실행 때 알아서 찾아요. 버전은 `app/poe2coach/__init__.py`의 `VERSION`, 바뀐 점은 `CHANGELOG.md`.

## 출처 / 라이선스
- 계산 엔진·옵션 데이터: [Path of Building Community - PoE2](https://github.com/PathOfBuildingCommunity/PathOfBuilding-PoE2) (MIT)
- 한글 번역 데이터: gw1108/PathOfExile_Translated (MIT)
- 패시브 트리: GGG 공식 공개 트리 데이터
- 젬·아이템 그림: Path of Exile 2 게임 아트 (c) Grinding Gear Games, poe2db.tw에서 받음
- 보조 젬 사용률(★): poe.ninja 빌드 통계 (Conquerors of Wraeclast, 85레벨 이상, 2026-12-18 기준)를 줄여서 넣었어요 (tools/support_usage.py).
- 파이썬 런타임: conda-forge Python 3.12 + Tcl/Tk
- 라이선스 전문: [LICENSES/](LICENSES/)

Path of Exile 2는 Grinding Gear Games의 상표예요. 이 프로젝트는 GGG와 관계없는 개인 팬 도구예요.
