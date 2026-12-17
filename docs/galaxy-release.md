# ablestack.mold 배포 운영 가이드

[Galaxy release 워크플로](../.github/workflows/publish.yml)는 현재 모의 검증만 허용한다. [#3](https://github.com/ablecloud-team/ansible-collection-ablestack/issues/3)에서 조직 네임스페이스와 게시 권한이 확인되기 전에는 게시 스위치를 켜거나 릴리스 태그를 발행하지 않는다. 최초 공개와 공개 설치 확인은 [#18](https://github.com/ablecloud-team/ansible-collection-ablestack/issues/18)에서 진행한다.

## 모의 실행

| 실행 경로 | 수행 작업 |
|---|---|
| main 대상 PR | 일반 CI, 문서 빌드, 후보 패키지 생성, 다운로드·검증·격리 설치, 모의 게시 |
| Actions → Galaxy release → Run workflow | 선택한 ref에서 빌드와 모의 게시만 실행. candidate_tag를 비우면 galaxy.yml에서 계산 |
| 조직 저장소의 v* 태그 push | main 포함 여부 및 버전 확인, 후보 빌드·모의 검사, 재사용 CI와 문서 빌드. 게시 스위치가 true일 때만 환경 승인 단계로 진행 |

수동 실행은 태그를 선택해도 게시하지 않는다. PR에서는 ci, docs 재사용 호출과 publish 단계가 건너뛰어지며 기존 PR 워크플로가 CI와 문서를 별도로 검사한다. 실제 태그에서는 필수 작업 중 하나라도 실패하거나 건너뛰면 publish가 실행되지 않는다.

Python 3.12 가상환경에서 다음 명령으로 외부 게시 없이 검증한다. 빌드 디렉터리는 저장소 밖에 둔다.

```bash
python -m pip install -r requirements-dev.txt
candidate=$(mktemp -d)
python .github/release/package.py --tag v0.1.0 --out "$candidate"
(cd "$candidate" && sha256sum --check SHA256SUMS)
ANSIBLE_COLLECTIONS_PATH="$candidate/collections" ansible-galaxy collection install \
  "$candidate"/ablestack-mold-*.tar.gz --offline -p "$candidate/collections"
python -m pytest -q .github/release/test_publish.py
```

버전은 galaxy.yml과 정확히 일치하는 vX.Y.Z 형식으로 제한한다. 후보의 파일 순서와 시간 정보를 정규화하고 FILES.json, MANIFEST.json 및 각 파일의 체크섬을 검증한다. 빌드 작업이 올린 단일 Actions 아티팩트의 ID와 SHA-256을 후속 작업에 전달한다. 실제 게시 작업은 재빌드하지 않는다. Actions 보존 기간은 14일이다.

## 최초 게시 전 확인

1. [Ansible Forum 신청](https://forum.ansible.com/t/ansible-galaxy-how-to-request-a-custom-namespace/45689) 승인 및 Galaxy의 My namespaces에서 ablestack 관리 권한을 확인한다. 개인 네임스페이스로 대체하지 않는다.
2. [GitHub 배포 환경](https://github.com/ablecloud-team/ansible-collection-ablestack/settings/environments)에서 galaxy-production의 필수 검토자 dhslove, 관리자 우회 금지, v* 태그만 허용하는 정책을 확인한다. 단독 검토자가 본인 실행을 승인할 수 있다. 검토 전 태그 커밋, CI 결과, 후보 SHA-256을 대조한다.
3. 게시 권한이 있는 계정의 [Galaxy API 토큰](https://galaxy.ansible.com/ui/token/)을 galaxy-production의 환경 Secret GALAXY_API_TOKEN으로 등록한다. 저장소 범위의 동명 Secret, 명령행 인수, 설정 파일 또는 로그에 넣지 않는다. Ansible CLI에는 전용 서버 환경변수로만 전달한다.
4. [저장소 변수](https://github.com/ablecloud-team/ansible-collection-ablestack/settings/variables/actions) GALAXY_PUBLISH_ENABLED는 기본 false이다. 실제 공개를 승인한 뒤에만 true로 바꾼다. 스위치를 바꿔도 과거 실행이 자동으로 게시되지는 않는다.
5. 공식 main에 병합한 소스와 조직 원격의 태그를 확인한다. 기존 원본 CloudStack 저장소에서 가져온 로컬 v0.1.0은 다른 커밋일 수 있다. 로컬 태그를 일괄 전송하거나 강제 이동하지 않는다. 릴리스 담당자가 검토한 조직 main 커밋을 대상으로 새 태그를 생성한다.

## 게시 및 재시도

- 승인 내역, 조직 저장소, 태그 대상, main 포함 여부 및 Galaxy 네임스페이스를 다시 확인한다. GitHub Release 초안에 tar.gz와 SHA256SUMS를 올리고 서버가 보고한 digest를 비교한다.
- Galaxy 버전 조회가 404일 때만 새 업로드를 시도한다. 가져오기 완료 후 같은 버전의 SHA-256이 일치해야 GitHub Release를 공개한다. 다른 HTTP 오류나 해시 불일치가 있으면 중지한다.
- 게시 오류가 발생하면 먼저 Galaxy Imports와 GitHub 초안의 상태를 확인한다. 가져오기가 아직 처리 중이면 기다린다. 기존 태그 실행에서 실패 작업만 재실행하면 보존된 아티팩트를 다시 사용한다. 재실행 시에도 환경 승인이 필요하다.
- Galaxy에 같은 버전과 해시가 이미 있으면 재업로드를 생략한다. GitHub 초안은 일치하는 파일을 유지하고 누락된 파일만 추가한다. 이미 양쪽에서 확인된 릴리스는 수정하지 않는다. 다른 해시, 다른 대상 커밋, 불완전한 자산은 수동 점검 후 필요 시 새 버전으로 처리한다.
- 계정 제한이나 토큰 노출이 의심되면 게시 스위치를 false로 바꾸고 진행 중인 배포는 별도로 확인한다. 공개한 버전의 덮어쓰기나 자동 삭제는 수행하지 않는다.
