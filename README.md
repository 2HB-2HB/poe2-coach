# release-base

릴리스를 만들 때 쓰는 큰 파일 묶음이에요 (앱 코드는 기본 브랜치에 있어요).
- `POE2Coach-base/runtime/`: conda-forge Python 3.12.16 + Tcl/Tk 8.6.13 (PSF / Tcl 라이선스)
- `POE2Coach-base/pob2/`: 공식 Path of Building Community PoE2 v0.26.0 (MIT, `pob2/LICENSE.md`)
- `POE2Coach-base/tree-1.0.0.json`: GGG 공식 패시브 트리 공개 데이터
- `POE2Coach-base/base.json`: 이 묶음의 id. 앱은 id가 같으면 작은 앱 zip만 받아 업데이트해요.

`.github/workflows/release.yml`이 이 브랜치를 체크아웃해서 설치 파일을 만들어요.
