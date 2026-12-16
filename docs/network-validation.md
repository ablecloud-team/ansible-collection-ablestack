# Mold 4.23 네트워크 및 보안 검증

2026-12-17에 KVM 테스트 환경의 전용 임시 자원으로 검증했다. 구성과 상태는 Mold API로 확인했다. 실제 패킷 전달, 게스트 OS의 NIC 상태 또는 외부 접속 가능성은 검증 범위에 포함하지 않았다.

| 모듈 | 확인한 범위 |
|---|---|
| network | Source NAT를 지원하는 격리 네트워크 두 개 생성, 표시명 변경, 재실행, 삭제 |
| instance_nic | 정지된 VM에 두 번째 NIC 연결, enabled=false 및 true 전환, 재실행과 분리. listNics에서 대상 네트워크와 링크 상태 대조 |
| firewall | 문서용 목적지 CIDR을 지정한 송신 규칙 생성·중복 방지·삭제. 수신 규칙에 dest_cidrs 사용 시 요청 전 거부 |
| vpc, network_acl, network_acl_rule | start=false로 VPC 생성. 별도 ACL의 TCP 차단 규칙을 생성하고 포트 변경, 재실행, 삭제. 실제 VPC 라우터 기동 및 트래픽 시험 제외 |
| ip_address | 임시 격리 네트워크에서 공인 IP 할당과 조회·반납. 최초 주소가 Source NAT에 예약된 경우 별도 IP를 사용 |
| portforward | open_firewall=false로 규칙 생성, 내부 포트 변경, 중복 방지, 삭제. 변경은 삭제 후 재생성이므로 일시 중단될 수 있음 |
| static_nat | 정지된 VM과 임시 IP로 활성화·재실행·해제 후 isstaticnat 재조회 |
| security_group, security_group_rule | 미연결 그룹에 문서용 CIDR의 수신 규칙 생성·재실행·삭제. 해당 Zone은 securitygroupsenabled=false이므로 VM 적용은 미검증 |

## 격리 네트워크 IP 변경 제한

정지된 VM의 두 번째 NIC에서 updateVmNicIp 작업이 성공으로 종료됐지만 응답과 listNics에는 이전 IP가 유지됐다. 재조회에서도 재현됐다. 확인한 Mold 소스의 UserVmManagerImpl.updateNicIpForVirtualMachine은 격리 네트워크 분기에서 새 IP를 할당하지만 NIC에 IPv4 값을 설정하는 코드는 공유 네트워크 분기에 있다.

기본 poll_async=true에서 instance_nic는 작업 후 listNics로 검증하고 불일치하면 실패한다. 서버 측 수정 전까지 해당 환경에서 기존 NIC의 IP 변경은 미지원으로 취급한다. NIC를 임의로 삭제하거나 재생성하지 않는다. poll_async=false에서는 완료 확인이 불가능하며 enabled 설정은 허용하지 않는다.

## 정리

이름에 고유 접두사를 사용하고 실패 시에도 전용 리소스만 역순으로 제거했다. VM, NIC, 격리 네트워크, VPC, ACL, 공인 IP와 보안 그룹의 제거를 확인했다. 실서비스 네트워크, 기존 VM 및 서버 구성은 변경하지 않았다.
