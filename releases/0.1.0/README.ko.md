# ABLESTACK Mold 0.1.0

[English](README.md) · [소스와 이슈](https://github.com/ablecloud-team/ansible-collection-ablestack)

Zone 조회, VM 관리 및 동적 인벤토리를 제공하는 초기 버전입니다. 개발 저장소에 있는 다른 모듈은 아래 공개 범위와 구분합니다.

## 설치

컨트롤러에 가상환경을 만들고 모듈을 실행할 호스트와 인벤토리를 읽을 컨트롤러에 cs를 설치합니다.

```bash
python3.12 -m venv .venv
source .venv/bin/activate
python -m pip install ansible-core==2.19.15 cs==5.2.0
export ANSIBLE_COLLECTIONS_PATH="$VIRTUAL_ENV/collections"
sha256sum --check SHA256SUMS
ansible-galaxy collection install ./ablestack-mold-0.1.0.tar.gz --offline -p "$ANSIBLE_COLLECTIONS_PATH"
ansible-doc ablestack.mold.instance
```

Galaxy 공개 후에는 `ansible-galaxy collection install ablestack.mold:0.1.0`으로 설치할 수 있습니다.
Mold 4.23.0.0 KVM과 Python 3.12 / ansible-core 2.19, 3.13 / 2.20, 3.14 / 2.21 조합을 기준으로 합니다.

## 연결과 조회

MOLD_ENDPOINT에 /client/api로 끝나는 HTTPS 주소를 설정하고 MOLD_KEY, MOLD_SECRET은 실행 시점에만 전달합니다. 사설 CA는 MOLD_VERIFY로 지정합니다. 기본 요청은 POST이며 HMAC-SHA256으로 서명합니다. 시간이 초과되면 서버의 작업 상태를 먼저 확인하세요.

```bash
cd "$ANSIBLE_COLLECTIONS_PATH/ansible_collections/ablestack/mold"
ansible-playbook -i localhost, examples/mold/zones.yml
ansible-playbook -i localhost, examples/compute/show.yml -e mold_zone=ZONE_UUID -e vm_name=VM_NAME
ansible-inventory -i examples/inventory/mold-instances.yml --graph
ansible-inventory -i examples/inventory/mold-instances.yml --list
```

ZONE_UUID와 VM_NAME을 실제 계정에서 보이는 값으로 바꾸세요. 인벤토리 예제는 기본 IPv4가 있는 실행 중인 VM을 cloudstack 그룹에 넣습니다. 게스트 접속은 필요하지 않습니다.

## 공개 범위

- `ablestack.mold.zone_info`는 접근 가능한 Zone을 조회합니다.
- `ablestack.mold.instance_info`는 VM 상태, 오퍼링 및 볼륨을 조회합니다.
- `ablestack.mold.instance`는 생성, 시작, 정지, 재시작, 정지 VM 오퍼링 변경과 삭제를 지원합니다. 적용 전 check mode로 확인하세요. 영구 삭제 시 루트 볼륨도 삭제됩니다.
- 동적 인벤토리 플러그인은 `ablestack.mold.instance`이며 파일 이름은 mold-instances.yml 또는 mold-instances.yaml로 끝나야 합니다.

Running은 게스트 서비스 가용성을 의미하지 않습니다. 변경 전 권한, 스토리지 용량과 네트워크를 확인하세요.
원본은 ngine_io.cloudstack입니다. GPL 라이선스는 COPYING, 파일별 고지는 각 소스에 있습니다.
