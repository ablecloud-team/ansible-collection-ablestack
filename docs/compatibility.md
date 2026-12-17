# ABLESTACK Mold 호환성 정책안

[English summary](#english-summary) · [정식 릴리스 점검표](release-readiness.md) · [0.1.0 공개 범위](../releases/0.1.0/scope.yml)

**상태는 검토 중이다.** 0.1.0 최초 공개와 사용자 피드백 검토가 끝나면 #19에서 정책과 지원 범위를 확정한다. 이 문서는 1.0.0 출시나 장기 지원 약속을 의미하지 않는다.

## 적용 범위

| 인터페이스 | 유지할 동작 |
|---|---|
| `ablestack.mold.zone_info` | 접근 가능한 Zone의 이름과 UUID, 범위 조회 |
| `ablestack.mold.instance_info` | Zone 내 VM 이름·표시명 선택과 상태, 오퍼링, 볼륨 반환 |
| `ablestack.mold.instance` | VM 생성, 시작, 정지, 재시작, 정지 VM의 오퍼링 변경, 삭제와 영구 삭제 |
| 인벤토리 `ablestack.mold.instance` | 필터, cloudstack 그룹, mold_id, 기본 NIC와 미할당 주소 처리, 동명 VM 구분 |

개발 저장소의 71개 모듈 중 위 3개와 인벤토리 플러그인 1개가 기준이다. 추가 모듈 도입은 별도 계획으로 심사한다. API 명령이 존재한다는 사실만으로 해당 기능을 지원 범위에 추가하지 않는다. 모듈과 인벤토리는 같은 이름의 instance라도 플러그인 유형을 구분한다.

## 검증 매트릭스

| 컨트롤러 Python | ansible-core | Python cs | 검증 환경 |
|---|---|---|---|
| 3.12 | 2.19.15 | 5.2.0 | Linux / WSL, Mold 4.23.0.0 KVM |
| 3.13 | 2.20.12 | 5.2.0 | Linux / WSL, Mold 4.23.0.0 KVM |
| 3.14 | 2.21.7 | 5.2.0 | Linux / WSL, Mold 4.23.0.0 KVM |

공개 패키지의 `requires_ansible >=2.19.0`과 `cs>=5.2.0,<6`은 설치 제약이다. 표의 조합만 회귀 시험 대상이며 모든 교차 조합이나 향후 버전의 동작을 보증하지 않는다. 버전 변경 시 requirements-dev.txt, CI 매트릭스, 설치 문서와 이 표를 함께 검토한다. 다른 Mold 버전, SHA1 전용 CloudStack, KVM 외 하이퍼바이저 및 게스트 내부 서비스 가용성은 별도 검증이 필요하다.

## 버전과 호환성

- 0.x는 초기 검증 기간이다. 0.1.0 공개 후 실제 배포 파일의 SHA-256과 FILES.json 해시를 확인하고, 후보와 다르면 공식 배포본으로 비교 기준을 다시 설정한다. 1.0.0에서는 동일한 Playbook과 인벤토리가 그대로 동작하는 것을 목표로 한다.
- 1.x 패치 버전은 호환되는 버그·보안 수정과 문서 보완에 사용한다. 마이너 버전은 기존 실행 결과를 바꾸지 않는 선택 인수와 반환 필드 추가 등 하위 호환 변경에 사용한다.
- FQCN이나 별칭 제거, 선택 인수의 필수화, 기본값·자료형·허용값 축소, 반환 키 삭제, 최소 실행 버전 상향은 호환성 파괴로 분류한다. 1.0.0 이후에는 다음 메이저 버전에서만 허용하는 것을 원칙으로 한다.
- 이름·UUID 해석, 계정 및 프로젝트 범위, 인벤토리 호스트명, 인증 환경변수 우선순위, 인증서 검증 기본값, check mode의 비변경 보장, 멱등성과 삭제 의미도 검토 대상이다. 재시작처럼 의도적으로 매번 수행하는 작업을 구분한다. 문서 구조 비교만으로는 이 동작을 확정할 수 없다.
- API 키와 시크릿은 로그에 노출하지 않는다. HMAC-SHA256 서명과 TLS 검증을 유지한다. 호환성을 이유로 자동으로 약한 인증 방식으로 전환하지 않는다.

## 폐기와 복구

폐기 제안에는 영향 대상, 대체 문법, 최초 경고 버전, 제거 예정 메이저 버전과 이전 예제를 기록한다. 1.x부터는 제거 전 최소 한 번의 마이너 릴리스에서 문서와 실행 경고를 제공하는 안을 적용한다. 보안·데이터 손실을 막기 위한 예외는 별도 검토와 영향 공지가 필요하다. 승인 전에는 이 방침을 확정된 지원 기한으로 안내하지 않는다.

문제가 발생하면 후속 게시를 중지하고 기존 정상 버전을 새 격리 경로에 고정 설치한다. 같은 버전의 산출물을 덮어쓰지 않는다. 컬렉션을 되돌려도 이미 변경된 VM·디스크·네트워크는 복구되지 않는다. 진행 중인 작업 ID와 리소스 상태를 확인하고 복구 절차를 따로 승인받는다.

## English summary

This is a proposed policy pending public 0.1.0 feedback and #19 review. The baseline covers zone_info, instance_info, instance and the instance inventory plugin. The matrix above lists tested combinations. Package minimum versions are installation constraints.

After 1.0.0, patches should preserve behavior and minor releases may add compatible optional features. Reserve breaking changes for the next major release. Announce replacements and migration examples at least one minor release before removal. Review urgent security exceptions explicitly. Preserve lookup scope, check mode, idempotency and credential handling. A package rollback does not reverse infrastructure changes.
