# Mold 실환경 통합 테스트

승인된 내부 Linux 또는 WSL 컨트롤러에서 검토한 소스를 직접 실행한다. 공개 저장소의 PR은 단위 테스트, 구문 검사와 패키지 검증만 수행한다. GitHub Actions 내부 러너 등록, 배포 Secret 등록, 예약 실행은 필요 없다. 기존 CloudStack 시뮬레이터 워크플로와 분리되어 있다.

## 실행 환경

저장소 루트에서 아래 명령으로 버전별 가상환경을 한 번 준비한다. 이미 준비되어 있다면 해당 상위 경로를 MOLD_TEST_VENVS로 지정한다. 각 디렉터리에서 실제 Python, ansible-core 계열 및 cs 버전을 검사한 후 순차 실행한다.

```bash
export MOLD_TEST_VENVS="$HOME/mold-venvs"
for py in 3.12 3.13 3.14; do
  python"$py" -m venv "$MOLD_TEST_VENVS/ci$py"
  "$MOLD_TEST_VENVS/ci$py/bin/python" -m pip install -r requirements-dev.txt
done
```

| Python | ansible-core | cs |
|---|---|---|
| 3.12 | 2.19 | 5.2.0 |
| 3.13 | 2.20 | 5.2.0 |
| 3.14 | 2.21 | 5.2.0 |

MOLD_ENDPOINT, MOLD_KEY, MOLD_SECRET을 보호된 자격 증명 도구에서 자식 프로세스 환경으로 전달한다. HTTPS와 신뢰할 수 있는 인증서를 권장한다. 사설 CA 번들은 MOLD_VERIFY로 전달할 수 있다. 키를 명령 인수, 저장소, 인벤토리, 로그에 적지 않는다. 실행기는 명령 출력과 오류를 메모리에서 검사하고 원문을 출력하지 않는다. 테스트 전용 권한으로 실행하며 공개 PR에서 전달받은 검증되지 않은 소스에 자격 증명을 제공하지 않는다.

| 환경변수 | 조건 |
|---|---|
| MOLD_TEST_ZONE | 기본 조회와 변경 시나리오 모두에서 접근 가능한 Zone 이름 또는 UUID |
| MOLD_TEST_TEMPLATE | 실행 가능한 준비 완료 KVM 사용자 템플릿의 이름 또는 UUID |
| MOLD_TEST_POOL | Up 상태인 SharedMountPoint 또는 RBD 풀의 이름 또는 UUID |
| MOLD_TEST_NETWORK_OFFERING | 활성화된 비 VPC 격리 오퍼링 이름 또는 UUID. VLAN 수동 지정이 없는 오퍼링 사용 |
| MOLD_TEST_GATEWAY | 테스트용으로 확보한 사설 /24 대역의 .1 주소. 기존 네트워크와 겹치지 않게 선택 |

변경 시나리오에는 Enabled 상태의 Advanced Zone과 오퍼링 생성 권한이 필요하다. 1 vCPU, 1 GiB RAM의 정지 VM과 템플릿 크기의 ROOT, 1 GiB 데이터 디스크, 별도 네트워크를 사용한다. 테스트는 같은 환경에서 동시에 실행하지 않는다.

## 명령

```bash
# 기본값은 조회 전용이다. 인증과 풀, SharedFS, 백업 목록 접근을 확인한다.
bash tests/mold/matrix.sh

# 세 환경을 순서대로 검증한다. 하나라도 실패하면 다음 환경으로 넘어가지 않는다.
bash tests/mold/matrix.sh --apply

# 특정 가상환경에서 한 번만 실행한다.
"$MOLD_TEST_VENVS/ci3.12/bin/python" tests/mold/run.py --apply

# 일반 삭제 단계 전에 의도적으로 중단해 예외 정리를 시험한다.
"$MOLD_TEST_VENVS/ci3.12/bin/python" tests/mold/run.py --apply --inject-failure
```

마지막 명령은 종료 코드 1과 함께 `Injected failure after attachment` 및 `PASS cleanup, residual resources=0`이 모두 있어야 의도한 결과다. 그 밖의 실패는 정상으로 취급하지 않는다. lifecycle.yml은 실행기의 내부 단계이므로 직접 실행하지 않는다.

## 검증 순서와 정리

1. 매 실행마다 새 임시 경로에서 컬렉션을 빌드하고 오프라인 설치한다. 인증된 API로 준비 상태와 이름 충돌 여부를 확인한다.
2. 고유한 moldci- 접두사로 컴퓨트·디스크 오퍼링, 격리 네트워크, 정지 VM과 볼륨을 만든다. check mode와 실제 생성, 재실행 결과를 대조한다.
3. Mold의 CD-ROM 예약 슬롯 3에 테스트 DATA 디스크 연결을 요청한다. 로컬 파라미터 오류로는 통과하지 않는다. 비동기 실패 메시지와 jobid를 확보하고 queryAsyncJobResult에서 jobstatus=2를 확인한다.
4. 유효한 슬롯에 연결한 후 VM 표시명을 변경한다. 재실행의 변경 없음, 독립된 API 조회의 풀·캐시·VM ID와 실제 ansible-inventory --list 및 --graph 결과를 비교한다. 게스트에 SSH로 접속하지 않는다.
5. 정상 삭제 후 중복 삭제 결과를 확인한다. 예외 발생 시에도 종료 전에 SDK로 해당 실행의 잔여 리소스를 확인하고 분리·삭제한다. 정확한 이름과 확보한 UUID가 일치하지 않거나 예상 밖의 디스크가 연결된 경우 삭제를 중단한다. 원본 인증정보와 API 응답을 저장하지 않는다.

강제 종료(SIGKILL), 정전, 장기 API 장애 또는 서버에서 뒤늦게 완료된 작업까지 정리를 보장할 수 없다. 정리 통과 문구가 없으면 실행 시작 시 출력된 고유 접두사로 작업 상태와 소유권을 확인한다. 확인되지 않은 리소스는 일괄 삭제하지 않는다. 이 테스트는 릴리스 공통 회귀 범위를 다루며 NAS 복구, SharedFS 생성 및 라이브 마이그레이션은 [별도 검증 범위](mold-extensions.md)에 있다.
