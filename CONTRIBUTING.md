# ABLESTACK Mold 개발 환경

## CI 검증 조합

| Python | ansible-core | cs | pytest |
|---|---|---|---|
| 3.12 | 2.19.15 | 5.2.0 | 9.2.0 |
| 3.13 | 2.20.12 | 5.2.0 | 9.2.0 |
| 3.14 | 2.21.7 | 5.2.0 | 9.2.0 |

Python 3.12를 기본 개발 환경으로 권장한다. 이 표는 CI 대상이며 실제 Mold 버전별 지원 범위는 [API 분석](docs/mold-api-compatibility.md)을 참조한다.
모듈을 실행하는 호스트에는 `python -m pip install -r requirements.txt`로 cs를 설치한다. 개발 환경은 이를 포함한 requirements-dev.txt를 사용한다.

## 로컬에서 PR 검사 실행

Linux 또는 WSL의 실제 경로가 `ansible_collections/ablestack/mold`로 끝나야 ansible-test가 컬렉션을 찾는다. 새 환경에서는 아래처럼 구성한다. 이미 체크아웃했다면 해당 경로에서 가상환경을 활성화하고 의존성 설치부터 진행한다.

```bash
mkdir -p ~/mold-dev/ansible_collections/ablestack
cd ~/mold-dev
python3.12 -m venv .venv
source .venv/bin/activate
git clone https://github.com/ablecloud-team/ansible-collection-ablestack.git ansible_collections/ablestack/mold
cd ansible_collections/ablestack/mold
python -m pip install -r requirements-dev.txt
python -m black --check .
bash tests/check.sh
```

3.13과 3.14는 각각 별도 가상환경을 만들고 Black 단계는 생략한다. 같은 사용자 환경에서 최초 검사를 실행할 때는 ansible-test 다운로드 캐시 충돌을 피하도록 한 조합씩 실행한다. 첫 실행에는 PyPI와 Ansible 테스트 도구 다운로드를 위한 인터넷 연결이 필요하다.

## 검사 범위

- pytest는 모듈 라우팅, Zone 응답과 API 요청 인자 처리를 가짜 클라이언트로 검증한다.
- ansible-test는 compile, shebang, import, runtime-metadata, validate-modules, ansible-doc, yamllint를 실행한다. CI는 이어서 Docker 전체 검사도 실행한다. 로컬에서 동일한 전체 검사에는 `ansible-test sanity --docker`를 사용한다.
- 임시 디렉터리에 빌드한 tar.gz를 오프라인 설치한다. 원본 소스와 시스템 컬렉션의 영향을 배제하고 모든 모듈과 인벤토리 및 lookup 플러그인의 로드 경로를 확인한다.

## 기여 및 권한

변경 목적과 테스트를 이슈에 기록하고 개인 Fork에서 조직 main으로 PR을 보낸다. 모듈 동작을 바꾸면 관련 단위 테스트와 통합 시나리오를 추가한다.

Mold CI는 main 대상 PR, main 및 dhslove/** 브랜치 push, 수동 실행을 지원한다. 외부 PR은 GitHub 호스팅 러너에서 읽기 전용 권한으로 검사한다. PR에서 배포 Secret, 내부 러너, 실서버 인증정보를 사용하지 않는다. CloudStack 시뮬레이터는 main에서만 수동 실행하며 실제 Mold 통합 시험과 Galaxy 게시는 별도 작업으로 관리한다.

## 실제 Mold 통합 검사

승인된 내부 컨트롤러에서 [실환경 테스트 안내](docs/mold-integration.md)에 따라 실행한다. 기본 모드는 조회 전용이며 변경 검증에는 명시적인 `--apply`가 필요하다. 일반 PR CI는 실제 클러스터에 연결하지 않는다.
