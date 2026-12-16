# Mold 동적 인벤토리

컨트롤러에서 컬렉션과 requirements.txt의 cs를 설치하고 MOLD_ENDPOINT, MOLD_KEY, MOLD_SECRET을 런타임에 제공한다. 기존 CLOUDSTACK 환경변수도 사용할 수 있다. 인증정보는 인벤토리 파일에 작성하지 않는다.

```bash
ansible-inventory -i examples/inventory/mold-instances.yml --list
ansible-inventory -i examples/inventory/mold-instances.yml --graph
```

예제는 Running 상태이며 기본 NIC에 IPv4 주소가 있는 VM만 포함한다. 필터를 생략하면 호출자에게 보이는 기본 범위를 사용한다. 관리자로 로그인해도 모든 계정의 VM을 자동으로 요청하지 않는다. 목록 출력에는 내부 주소와 태그가 포함될 수 있다.

- filter_by_zone, filter_by_domain, filter_by_account, filter_by_project, filter_by_vpc에 이름이나 UUID를 사용한다. 도메인은 ROOT부터 시작하는 경로도 허용한다. 중복 이름은 UUID나 더 좁은 범위로 지정한다. 모든 접근 가능한 프로젝트를 조회할 때는 filter_by_project에 문자열 '-1'을 사용한다.
- filter_by_state에 Running 또는 Stopped 등을 지정한다. filter_by_tags는 key, value 쌍의 목록이다. 권한이 없거나 식별자가 모호하면 필터를 무시하지 않고 오류를 반환한다.
- 기존 cloudstack 그룹을 유지한다. 같은 이름의 VM은 각각 이름 뒤에 밑줄 두 개와 전체 UUID를 붙인다. 이름 기반 연결에서 동명이면 중단한다. 고유한 VM 식별자는 mold_id다.
- hostname은 v4_default_ip, v4_public_ip, hostname 중 선택한다. hostname 모드는 하이퍼바이저가 아닌 VM 이름을 사용한다. 기본 NIC에 주소가 없으면 다른 NIC의 IP를 임의로 사용하지 않는다. skip_missing_address가 false이면 ansible_host를 설정하지 않으며 Ansible이 인벤토리 이름으로 접속을 시도할 수 있다.
- 파일 이름은 mold-instances.yml 또는 mold-instances.yaml로 끝나야 한다. 기존 cloudstack-instances.yml 및 .yaml 접미사도 지원한다.
