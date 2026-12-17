# ABLESTACK Mold Ansible 컬렉션

[English guide](README.md) · [실행 예제](examples/) · [개발 환경](CONTRIBUTING.md)

`ablestack.mold`로 VM, 네트워크, 스토리지, SharedFS와 NAS 백업을 관리할 수 있습니다.
처음 사용한다면 컬렉션 설치와 인증 설정을 마친 뒤 [Zone 조회](#첫-연결)부터 실행하세요.
예제는 컨트롤러에서 Mold API를 호출하므로 게스트에 SSH로 접속할 필요가 없습니다.

**공개 범위** — [0.1.0 Galaxy 후보](releases/0.1.0/README.ko.md)에는 zone_info, instance_info, instance와 동적 인벤토리만 포함됩니다. 이 저장소에서 직접 빌드하면 전체 개발 버전이 생성됩니다. 두 빌드는 설치 경로를 분리하세요.

## 소스에서 설치

현재는 **개발 버전**입니다. [Galaxy 최초 공개](https://github.com/ablecloud-team/ansible-collection-ablestack/issues/18) 전에는 아래와 같이 소스에서 빌드합니다.
이후 명령도 같은 Bash 세션에서 저장소 최상위 경로를 기준으로 실행하세요.

```bash
git clone https://github.com/ablecloud-team/ansible-collection-ablestack.git
cd ansible-collection-ablestack
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install 'ansible-core==2.19.15' -r requirements.txt
export ANSIBLE_COLLECTIONS_PATH="$VIRTUAL_ENV/collections"
ansible-galaxy collection build --force
ansible-galaxy collection install ./ablestack-mold-0.1.0.tar.gz --offline --force -p "$ANSIBLE_COLLECTIONS_PATH"
ansible-galaxy collection list ablestack.mold
ansible-doc ablestack.mold.instance
```

버전이 바뀌면 빌드 출력에 표시된 압축 파일 이름을 사용하세요. 컬렉션에 예제가 포함되며 Python 의존성은 별도로 설치합니다.
모듈을 실행하는 호스트에 `cs>=5.2.0,<6`이 필요합니다. 인벤토리와 조회 플러그인은 컨트롤러의 Python을 사용합니다.
다른 호스트에 작업을 위임하면 해당 호스트의 Python 환경과 인증서 경로도 확인하세요.

### 검증한 버전 조합

| Python | ansible-core | cs | Mold |
|---|---|---|---|
| 3.12 | 2.19.15 | 5.2.0 | 4.23.0.0 KVM |
| 3.13 | 2.20.12 | 5.2.0 | 4.23.0.0 KVM |
| 3.14 | 2.21.7 | 5.2.0 | 4.23.0.0 KVM |

위 조합에서 공통 통합 테스트를 통과했습니다. `meta/runtime.yml`에 남아 있는 원본의 최소 버전만으로 이전 버전의 호환성을 보장할 수 없습니다.
[기능별 검증 범위](docs/mold-extensions.md)는 공급자에 따라 다릅니다. 실제 스토리지는 Glue GFS에서 시험했고 RBD 선택은 모의 응답으로 확인했습니다.

## 첫 연결

작업 범위에 필요한 권한만 가진 Mold API 키와 시크릿을 준비합니다. 예시 주소는 실제 관리 서버 주소로 바꾸세요.
자격 증명 관리 도구로 실행 프로세스에 두 값을 전달할 수 있습니다. 직접 입력한다면 다음 명령으로 셸 기록에 키를 남기지 않고 설정합니다.

```bash
export MOLD_ENDPOINT='https://mold.example.org/client/api'
read -rs -p 'Mold API key: ' MOLD_KEY && echo
read -rs -p 'Mold API secret: ' MOLD_SECRET && echo
export MOLD_KEY MOLD_SECRET
export MOLD_VALIDATE_CERTS=true
# 사설 CA를 사용한다면 아래 줄의 주석을 해제하고 신뢰할 PEM 번들의 절대 경로를 지정하세요.
# export MOLD_VERIFY=/etc/ssl/certs/mold-ca.pem
ansible-playbook -i localhost, examples/mold/zones.yml
```

성공하면 접근 가능한 Zone 이름과 UUID가 표시되고 `changed=0`, `failed=0`으로 끝납니다. 출력한 UUID를 아래 `ZONE` 변수에 사용하세요.
키와 시크릿은 Playbook, 인벤토리, 명령 인수, Git에 저장하지 마세요. 사용자 키 발급이나 게스트 비밀번호 등 민감한 반환값을 다루는 작업에는 `no_log: true`를 지정합니다.
작업이 끝나면 `unset MOLD_KEY MOLD_SECRET`으로 셸에서 제거하세요.

### 연결 옵션

명시적인 모듈·플러그인 인수, `MOLD_*` 환경변수, 같은 접미사의 `CLOUDSTACK_*` 환경변수, 기본값 순으로 적용합니다.

| 인수 | 환경변수 | 기본값 또는 의미 |
|---|---|---|
| `api_url` | `MOLD_ENDPOINT` | 필수 API 주소. 스킴을 생략하면 HTTPS |
| `api_key`, `api_secret` | `MOLD_KEY`, `MOLD_SECRET` | 필수 API 키와 시크릿 |
| `api_http_method` | `MOLD_METHOD` | 기본 `post`. 서버에서 허용하는 경우에만 `get` 사용 |
| `validate_certs` | `MOLD_VALIDATE_CERTS` | 기본 `true` |
| `api_verify_ssl_cert` | `MOLD_VERIFY` | 사설 CA의 PEM 번들 경로. 인증서 검증을 활성화해야 함 |
| `api_timeout` | `MOLD_TIMEOUT` | HTTP 요청당 10초 |
| `api_job_timeout` | `MOLD_JOB_TIMEOUT` | 비동기 작업당 600초 |
| `api_poll_interval` | `MOLD_POLL_INTERVAL` | 진행 상태 확인 간격 2초 |

시간 값은 양의 정수로 지정합니다. 대기 시간이 끝나도 서버의 작업은 계속될 수 있습니다. 다시 실행하기 전에 작업 ID와 현재 리소스 상태를 확인하세요.

## 읽기 전용 예제

Zone UUID와 VM 이름을 실제 값으로 바꾸세요. VM 예제는 해당 Zone에서 이름이 정확히 일치하는 VM 한 대를 찾습니다.

```bash
ZONE='replace-with-zone-uuid'
ansible-playbook -i localhost, examples/compute/show.yml -e "mold_zone=$ZONE" -e vm_name=web-01
ansible-playbook -i localhost, examples/network/list.yml -e "mold_zone=$ZONE"
ansible-playbook -i localhost, examples/storage/pools.yml -e "mold_zone=$ZONE"
ansible-playbook -i localhost, examples/mold/inspect.yml -e "mold_zone=$ZONE"
```

| 예제 | 확인할 내용 |
|---|---|
| [VM 조회](examples/compute/show.yml) | UUID, 전원 상태, 오퍼링, 디스크 수 |
| [네트워크 조회](examples/network/list.yml) | 네트워크 이름과 활성화된 격리 오퍼링 후보 |
| [스토리지 조회](examples/storage/pools.yml) | 풀 유형·상태·물리 여유 용량. `-e pool_type=RBD` 또는 `-e pool_type=SharedMountPoint`로 필터링 |
| [Mold 확장 조회](examples/mold/inspect.yml) | 풀, SharedFS, 백업 오퍼링과 복구 지점 개수 |

스토리지 풀과 인프라 조회에는 관리자 권한이 필요할 수 있습니다. `ansible-doc ablestack.mold.instance`처럼 모듈 이름을 지정해 입력 인수와 반환값을 확인하세요.

## 동적 인벤토리

[인벤토리 설정](examples/inventory/mold-instances.yml)은 실행 중인 VM 중 기본 NIC에 IPv4 주소가 있는 대상만 선택하고 Zone과 상태별 그룹을 구성합니다.
[보고서 Playbook](examples/inventory/report.yml)은 debug 작업만 사용하며 게스트에 접속하지 않습니다.

```bash
ansible-inventory -i examples/inventory/mold-instances.yml --graph
ansible-inventory -i examples/inventory/mold-instances.yml --list
ansible-playbook -i examples/inventory/mold-instances.yml examples/inventory/report.yml
```

파일 이름은 `mold-instances.yml` 또는 `mold-instances.yaml`로 끝나야 합니다.
`filter_by_zone`, `filter_by_account`, `filter_by_domain`, `filter_by_project`, `filter_by_vpc`, `filter_by_state`, `filter_by_tags`로 범위를 지정할 수 있습니다.
기본 그룹은 `cloudstack`입니다. 동명 VM에는 UUID가 붙습니다. 기본 연결 주소는 기본 NIC의 주소입니다.
`skip_missing_address`가 false이면 주소가 없는 VM도 `ansible_host` 없이 남습니다. 인벤토리 출력에는 내부 주소와 태그가 포함될 수 있습니다. [필터 사용법](docs/dynamic-inventory.md)

## 임시 리소스 실습

[실습 Playbook](examples/mold/lab.yml)은 테스트 계정에서만 사용하세요. 무작위 `moldlab-` 접두사로 격리 네트워크, 정지 VM과 1 GiB 디스크를 만듭니다.
같은 VM 선언을 다시 실행하고 디스크 연결을 확인한 뒤 `always`에서 데이터 디스크, VM과 루트 디스크, 네트워크를 삭제합니다.

1. [변수 예제](examples/mold/lab-vars.yml.example)를 개인 작업 경로에 복사하고 모든 값을 수정합니다. 사용하지 않는 사설 /24 대역의 .1 게이트웨이와 VLAN을 자동 선택하는 활성 비 VPC 격리 오퍼링을 지정합니다.
2. 준비된 KVM 템플릿, 고정형 컴퓨트 오퍼링, 크기 지정이 가능한 공유 디스크 오퍼링과 사용 가능한 공유 풀을 이름이나 UUID로 지정합니다. 용량, 할당량과 권한을 먼저 확인합니다.
3. 네트워크 생성 예정을 확인합니다. 실제 네트워크 UUID가 필요한 후속 단계는 미리보기에서 건너뜁니다. 마지막 명령에서만 리소스를 생성합니다.

```bash
cp examples/mold/lab-vars.yml.example ~/mold-lab.yml
# 다음 명령을 실행하기 전에 ~/mold-lab.yml을 수정하세요.
ansible-playbook -i localhost, examples/mold/lab.yml -e "@$HOME/mold-lab.yml" --check
ansible-playbook -i localhost, examples/mold/lab.yml -e "@$HOME/mold-lab.yml" -e apply_lab=true
```

실행할 때마다 새 접두사를 생성합니다. 강제 종료되거나 작업 ID가 반환되기 전에 시간이 초과되면 출력된 접두사와 소유권을 Mold에서 확인한 뒤 정리하세요.
개발자용 [실환경 통합 검사](docs/mold-integration.md)는 이 실습과 별도로 실행합니다.

## ngine_io.cloudstack에서 전환

| 기존 사용 방식 | Mold 전환 후 |
|---|---|
| `ngine_io.cloudstack.instance` | `ablestack.mold.instance` |
| 인벤토리 `plugin: ngine_io.cloudstack.instance` | `plugin: ablestack.mold.instance` |
| `lookup('ngine_io.cloudstack.api', ...)` | `lookup('ablestack.mold.api', ...)` |
| module_defaults의 `group/ngine_io.cloudstack.cloudstack` | `group/ablestack.mold.mold` |
| `CLOUDSTACK_ENDPOINT`, `CLOUDSTACK_KEY`, `CLOUDSTACK_SECRET` | 접두사를 `MOLD_`로 바꾸고 기존 환경변수의 영향을 확인 |

Playbook의 collections 목록, 역할과 인벤토리 설정을 함께 수정하세요. 기존 `cloudstack-instances.yml` 접미사도 인식합니다.
Mold 4.23은 HMAC-SHA256을 사용합니다. 컬렉션 전용 클라이언트에서만 SDK의 서명 방식을 변경하며 SHA1으로 재시도하지 않습니다.
이전하기 전에 `CLOUDSTACK_DANGEROUS_NO_TLS_VERIFY`를 제거하세요. 명시적 검증 옵션 없이 해당 값이 true이면 인증서 검증이 꺼집니다.
Zone 조회부터 시작해 임시 VM 한 대로 `--check` 결과를 확인하세요. 실행 상태를 요청할 때는 `state: started`를 사용합니다.
응답의 `Running`은 전원 상태이며 게스트 서비스의 준비 완료를 보장하지 않습니다. 강제 설정 변경 시 VM이 재시작될 수 있습니다.

| 증상 | 확인할 항목 |
|---|---|
| 모듈 또는 플러그인을 찾지 못함 | `ansible --version`, `ansible-galaxy collection list`, 활성 가상환경 |
| HTTP 401 | 키 쌍, API 주소, 시간 동기화 및 Mold 서명 지원 |
| HTTP 432 | 해당 Zone에서 API 제공 여부와 계정 역할의 권한 |
| TLS 연결 실패 | 인증서 호스트 이름·체인, 실행 호스트에서 CA 파일을 읽을 수 있는지 확인 |
| 빈 인벤토리 | 조회 범위, 전원 상태, 기본 NIC의 IPv4 주소 |

## 개발 및 출처

[호환성 정책안](docs/compatibility.md) · [1.0.0 정식 릴리스 점검표](docs/release-readiness.md)

`ansible-test`를 실행하려면 실제 경로가 `ansible_collections/ablestack/mold`로 끝나는 체크아웃을 사용합니다.
[기여 가이드](CONTRIBUTING.md) · [마이그레이션과 백업 범위](docs/mold-extensions.md) · [네트워크 제한 사항](docs/network-validation.md)

[ngine_io.cloudstack](https://github.com/ngine-io/ansible-collection-cloudstack/tree/1c164d665b177fdc5e44cc80c5de113eb0d13fbc)에서 파생했습니다.
기존 변경 이력은 원본 프로젝트 기준입니다. 이 프로젝트는 컬렉션 이름, 모듈 연결, 인벤토리, 모듈, 예제와 빌드 설정을 변경했습니다.
[GPL-3.0-or-later](COPYING)를 적용하며 원저작자 및 BSD를 포함한 개별 파일의 라이선스 고지를 유지합니다.
