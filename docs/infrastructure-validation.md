# Mold 4.23 인프라 검증

2026-12-17에 KVM 테스트 환경의 실제 API를 대상으로 cs 5.2.0과 ansible-core 2.19.15에서 검증했다. 관리자 키는 실행 중에만 전달했다. 기본 cs 서명의 401 응답을 재현하고 Mold ApiServer와 같은 HMAC-SHA256 서명으로 전환한 뒤 검증했다.

| 대상 | 기존 대상 조회 | 격리된 관리 작업 |
|---|---|---|
| Zone | 1개, zone_info 및 zone | 비활성 Advanced Zone 생성 및 DNS 변경 |
| Pod | 1개, pod_info 및 pod | 임시 Zone 내 전용 Pod 생성 및 비활성화 |
| Cluster | 1개, cluster_info 및 cluster | 임시 Pod 내 호스트 없는 KVM Cluster 생성 및 비활성화 |
| Host | 5개, host | 실제 장비 등록, 유지보수, 제거 제외 |
| Storage Pool | 1개, storage_pool | 실스토리지 연결, 설정 변경, 삭제 제외 |

## 재현 및 판정

1. 관리자 API에서 listZones, listPods, listClusters, listHosts, listStoragePools를 pagesize=1로 조회해 고유 ID 수를 비교한다. 호스트 5개가 5페이지에서 각각 한 번씩 나타났다.
2. 정보 모듈에서 이름과 UUID가 같은 리소스를 가리키는지, 임의의 미등록 이름은 빈 목록인지 확인한다. 관리 모듈은 기존 자원에 대해 반드시 check mode로만 실행한다. state=absent에서 이름과 명시적 id로 선택한 기존 대상은 변경 예정이며, 없는 이름은 변경 없음이어야 한다. 호스트 검증에서는 Routing 유형을 선택했다.
3. 임의의 고유 이름으로 격리된 Zone → Pod → Cluster 순으로 check mode에서 생성 예정과 실제 미생성을 확인한다. 생성 후 UUID로 재조회하고 동일 선언을 다시 적용한다. 변경 후에도 재실행 시 changed=false임을 확인한다.
4. Cluster → Pod → Zone 순서로 임시 자원을 삭제하고 삭제 재실행과 빈 조회를 확인한다. 이 검증에서 임시 자원 3개가 모두 정리됐다.

실제 호스트와 스토리지의 변경은 별도의 전용 장비와 폐기 가능한 풀이 필요하다. 기존 장비에는 관리 명령을 보내지 않았다. 일반 사용자 권한은 #12의 임시 계정 검증과 함께 확인한다.
