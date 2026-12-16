# Mold API 호환성 분석

## 결론

Mold 4.23.0.0 관리자 계정의 `listApis` 응답 1,096개에서 컬렉션이 호출하는 고정 명령 252개를 모두 찾았다. 이 중 185개는 POST로 표시되고 109개는 비동기다. 명령 이름만으로 실행 성공을 판단할 수 없다. 첫 배포는 Zone 조회, VM 조회·수명 주기, 동적 인벤토리로 제한하고 아래 공통 수정과 실제 계정별 테스트를 먼저 진행한다.

## 조사 범위와 재검증 방법

- 기준은 컬렉션 커밋 `1c164d665b177fdc5e44cc80c5de113eb0d13fbc`와 Mold 소스 `93c28c5ad0f4bdc6e347a3c81fe09c5995d5c3df`다. 설치 서버 버전은 listCapabilities로 확인했다. 소스와 설치 바이너리의 동일성은 가정하지 않는다.
- Python AST에서 plugins 아래 query_api 호출의 문자열 인수를 추출하고 lb_internal_member의 할당·해제 분기와 inventory의 add_filter 명령을 합쳤다. 호출자가 지정하는 api_request와 lookup 명령은 집계에서 제외했다. 액션 플러그인은 api_request로 위임한다.
- 관리자 세션에서 listApis의 name, params, response, isasync, httprequesttype을 확인하고 로그아웃했다. 아래 목록은 명령 단위 비교이며 모든 인자 조합과 중첩 응답을 검증한 결과는 아니다. 원본 응답이나 운영 자원 정보는 포함하지 않는다.
- Mold의 `engine/schema/src/main/resources/META-INF/db/create-default-role-api-mappings.sql`에서 role_id 4에 명시적으로 허용된 이름과 대조했다. 150개가 일치했다. 현장 사용자 권한과 업그레이드 후 정책은 달라질 수 있다. #12에서 제한 계정의 listApis와 실제 접근 결과를 비교한다.

## 우선 조치

| 범위 | 관찰 결과 | 다음 검증 |
|---|---|---|
| #7 인증 | module_utils/cloudstack.py의 get_api_config는 결과에 api_key를 복사하고 validate_certs에 반전된 값을 넣는다. cloudstack_api.py와 inventory에도 별도 연결 경로가 있다. | 키와 시크릿을 결과에서 제거하고 no_log, 사설 CA, 인증 실패 및 인증서 검증을 경로별로 확인한다. |
| #7 요청 | 모듈 기본값은 GET이다. Mold의 server/src/main/java/com/cloud/api/ApiServlet.java는 POST 강제 옵션이 켜지면 변경 요청의 메서드를 검사한다. | POST를 기본으로 시험하고 서명 만료, 시계 차이, GET 조회와 강제 설정을 검증한다. |
| #7 비동기 | poll_job은 2초 간격으로 무기한 대기한다. queryAsyncJobResult의 jobid, jobstatus, jobresult가 스키마에 있다. | 전체 시간 상한을 두고 진행, 성공, 실패, 결과 누락 및 재조회 경로를 구분한다. |
| #8 조회 | zone_info는 listZones의 zone 배열을 기대한다. page와 pagesize가 있지만 전체 순회 요청이 없다. | 빈 응답, 동명 Zone과 여러 페이지에서 누락을 확인한다. |
| #9 VM | listVirtualMachines에 account, domainid, hostid, keyword, projectid, zoneid와 응답 id, name, displayname, state, nic가 있다. listVolumes에도 virtualmachineid 및 size, type, cachemode가 있다. | 기본 User에는 listHosts가 없다. 호스트 필터 사용 여부를 나눠 시험하고 VM 이름 충돌과 볼륨별 추가 호출 비용을 확인한다. |
| #9 생성 | deployVirtualMachine에 deploy_instance가 구성하는 29개 키가 모두 있다. serviceofferingid와 zoneid는 필수이고 모듈은 templateid도 요구한다. | 템플릿과 ISO 경로를 분리해 임시 VM의 jobid → virtualmachine → 재조회 및 두 번째 실행의 changed=false를 확인한다. |
| #13 인벤토리 | cs 5.2.0에서 fetch_list=True는 page와 pagesize를 처리한다. add_filter의 listItems=True는 같은 기능이 아니며 현재 코드는 응답 사전에 의존한다. | 필터도 fetch_list와 배열 처리로 통일하고 빈 결과, 다중 페이지, 프로젝트 범위를 검증한다. |
| #14 확장 | listSharedFileSystems와 listGpuDevices는 관리자 스키마에 있으나 전용 모듈은 없다. | 전용 리소스의 식별자, 권한과 멱등성을 별도 검증한다. |

## 인자 차이와 검증 순서

아래 차이는 원본 코드에서 보내는 키와 관리자 스키마를 비교한 결과다. 서버가 미등록 키를 무시할 수도 있으므로 변경 후 실제 상태를 다시 조회한다.

- #8 cluster의 addCluster는 vmspassword를 보내지만 스키마 이름은 vsmpassword다.
- #10 disk_offering은 createDiskOffering에 diskofferingdetails를 보낸다. 서버의 CreateDiskOfferingCmd는 details 맵을 받는다. cachemode도 별도 인자로 확인한다. deleteIso에는 projectid가 없으므로 조회 단계의 프로젝트 범위와 삭제 단계의 id, zoneid를 구분한다.
- #11 createNetworkOffering과 createVPCOffering의 생성 인자는 enable이다. 원본의 state 문자열을 생성용 불리언과 갱신용 상태로 구분한다.
- #11 createFirewallRule에는 destcidrlist가 없다. 송신 전용 옵션을 수신 규칙에 적용하지 않도록 한다. createPortForwardingRule에는 account, domainid가 없으며 createVpnGateway에는 account, domainid, projectid가 없다. 대상 ID의 소유 범위를 확인한 후 요청을 구성한다.
- 사용자 지정 API와 게스트 메타데이터는 초기 지원 대상에서 제외한다. #15에서 각 후보의 실제 생성·변경·삭제, 권한 거부, check mode, 재실행과 정리 결과를 남긴 뒤 지원 여부를 확정한다.

## 모듈별 판정과 목표 검증 버전

각 행은 파일 내부의 직접 호출이다. 공통 함수는 별도 행으로 분리했다. 일반 사용자 미등재 수는 해당 행의 직접 호출 중 기본 역할 SQL에 없는 수다. 선택 기능에 따라 호출 경로가 달라지므로 모듈 전체가 관리자 전용이라는 뜻은 아니다. 후보 버전은 검증 목표이며 지원 보장이 아니다.

| 파일 | 검증 목표 | 판정 | 일반 사용자 미등재 | 직접 호출 |
|---|---|---|---:|---|
| `inventory/instance` | 0.1 | #13 필터 수정 | 1 | listDomains, listProjects, listVPCs, listVirtualMachines, listZones |
| `lookup/api` | 제외 | 사용자 지정 명령 | — | — |
| `module_utils/cloudstack` | 공통 | #7 수정 | 4 | createTags, deleteTags, getUser, listAccounts, listCapabilities, listDiskOfferings, listDomains, listHypervisors, listNetworkACLLists, listNetworks, listNics, listOsTypes, listPhysicalNetworks, listPods, listProjects, listPublicIpAddresses, listTags, listVPCs, listVirtualMachines, listZones, queryAsyncJobResult |
| `module_utils/cloudstack_api` | 공통 | #7 수정 | — | — |
| `modules/account` | 0.9 | 후보 | 7 | createAccount, deleteAccount, disableAccount, enableAccount, ldapCreateAccount, linkAccountToLdap, listAccounts, listRoles |
| `modules/affinity_group` | 0.9 | 후보 | 0 | createAffinityGroup, deleteAffinityGroup, listAffinityGroupTypes, listAffinityGroups |
| `modules/api_request` | 제외 | 사용자 지정 명령 | — | — |
| `modules/cluster` | 0.4 | 수정 검토 · vsmpassword 철자 | 4 | addCluster, deleteCluster, listClusters, updateCluster |
| `modules/cluster_info` | 0.4 | 후보 | 1 | listClusters |
| `modules/configuration` | 0.9 | 후보 | 4 | listClusters, listConfigurations, listStoragePools, updateConfiguration |
| `modules/configuration_info` | 0.9 | 후보 | 1 | listConfigurations |
| `modules/disk_offering` | 0.2 | 수정 검토 · details 매핑 | 3 | createDiskOffering, deleteDiskOffering, listDiskOfferings, updateDiskOffering |
| `modules/domain` | 0.9 | 후보 | 4 | createDomain, deleteDomain, listDomains, updateDomain |
| `modules/firewall` | 0.3 | 수정 검토 · 수신 destcidrlist | 0 | createEgressFirewallRule, createFirewallRule, deleteEgressFirewallRule, deleteFirewallRule, listEgressFirewallRules, listFirewallRules |
| `modules/host` | 0.4 | 후보 | 7 | addHost, cancelHostMaintenance, deleteHost, listClusters, listHosts, prepareHostForMaintenance, updateHost |
| `modules/image_store` | 0.4 | 후보 | 4 | addImageStore, deleteImageStore, listImageStores, listStorageProviders |
| `modules/instance` | 0.1 | 후보 | 5 | changeServiceForVirtualMachine, deployVirtualMachine, destroyVirtualMachine, getVirtualMachineUserData, listClusters, listHosts, listIsos, listNetworks, listPods, listSSHKeyPairs, listServiceOfferings, listTemplates, listUserData, listVirtualMachines, listVolumes, migrateVirtualMachine, rebootVirtualMachine, recoverVirtualMachine, resetSSHKeyForVirtualMachine, resizeVolume, restoreVirtualMachine, startVirtualMachine, stopVirtualMachine, updateVirtualMachine |
| `modules/instance_group` | 0.9 | 후보 | 0 | createInstanceGroup, deleteInstanceGroup, listInstanceGroups |
| `modules/instance_info` | 0.1 | 후보 | 1 | listHosts, listVirtualMachines, listVolumes |
| `modules/instance_nic` | 0.9 | 후보 | 0 | addNicToVirtualMachine, listNics, removeNicFromVirtualMachine, updateVmNicIp |
| `modules/instance_nic_secondaryip` | 0.9 | 후보 | 0 | addIpToNic, listNics, removeIpFromNic |
| `modules/instance_password_reset` | 0.9 | 후보 | 0 | resetPasswordForVirtualMachine |
| `modules/instance_snapshot` | 0.2 | 후보 | 0 | createVMSnapshot, deleteVMSnapshot, listVMSnapshot, revertToVMSnapshot |
| `modules/internal_lb_vm` | 0.9 | 후보 | 3 | listInternalLoadBalancerVMs, startInternalLoadBalancerVM, stopInternalLoadBalancerVM |
| `modules/ip_address` | 0.3 | 후보 | 0 | associateIpAddress, disassociateIpAddress, listPublicIpAddresses |
| `modules/iso` | 0.2 | 수정 검토 · projectid | 0 | attachIso, deleteIso, detachIso, listIsos, registerIso, updateIso |
| `modules/lb_internal` | 0.3 | 후보 | 0 | createLoadBalancer, deleteLoadBalancer, listLoadBalancers, listNetworks, updateLoadBalancer |
| `modules/lb_internal_member` | 0.3 | 후보 | 0 | assignToLoadBalancerRule, listLoadBalancers, listVirtualMachines, removeFromLoadBalancerRule |
| `modules/lb_rule` | 0.3 | 후보 | 0 | createLoadBalancerRule, deleteLoadBalancerRule, listLoadBalancerRules, updateLoadBalancerRule |
| `modules/lb_rule_member` | 0.3 | 후보 | 0 | listLoadBalancerRuleInstances, listLoadBalancerRules, listVirtualMachines |
| `modules/metadata_facts` | 제외 | 게스트 메타데이터 | — | — |
| `modules/network` | 0.3 | 후보 | 0 | createNetwork, deleteNetwork, listNetworkACLLists, listNetworkOfferings, listNetworks, listPublicIpAddresses, replaceNetworkACLList, restartNetwork, updateNetwork |
| `modules/network_acl` | 0.3 | 후보 | 0 | createNetworkACLList, deleteNetworkACLList, listNetworkACLLists |
| `modules/network_acl_rule` | 0.3 | 후보 | 0 | createNetworkACL, deleteNetworkACL, listNetworkACLs, updateNetworkACLItem |
| `modules/network_offering` | 0.3 | 수정 검토 · state와 enable | 3 | createNetworkOffering, deleteNetworkOffering, listNetworkOfferings, listServiceOfferings, updateNetworkOffering |
| `modules/physical_network` | 0.4 | 후보 | 10 | configureInternalLoadBalancerElement, configureVirtualRouterElement, createPhysicalNetwork, deletePhysicalNetwork, listInternalLoadBalancerElements, listNetworkServiceProviders, listPhysicalNetworks, listVirtualRouterElements, updateNetworkServiceProvider, updatePhysicalNetwork |
| `modules/pod` | 0.4 | 후보 | 4 | createPod, deletePod, listPods, updatePod |
| `modules/pod_info` | 0.4 | 후보 | 1 | listPods |
| `modules/portforward` | 0.3 | 수정 검토 · 범위 인자 | 0 | createPortForwardingRule, deletePortForwardingRule, listPortForwardingRules |
| `modules/project` | 0.9 | 후보 | 0 | activateProject, createProject, deleteProject, listProjects, suspendProject, updateProject |
| `modules/region` | 0.9 | 후보 | 3 | addRegion, listRegions, removeRegion, updateRegion |
| `modules/resource_limit` | 0.9 | 후보 | 1 | listResourceLimits, updateResourceLimit |
| `modules/role` | 0.9 | 후보 | 4 | createRole, deleteRole, listRoles, updateRole |
| `modules/role_permission` | 0.9 | 후보 | 5 | createRolePermission, deleteRolePermission, listRolePermissions, listRoles, updateRolePermission |
| `modules/router` | 0.4 | 후보 | 6 | changeServiceForRouter, destroyRouter, listRouters, listServiceOfferings, rebootRouter, startRouter, stopRouter |
| `modules/security_group` | 0.3 | 후보 | 0 | createSecurityGroup, deleteSecurityGroup, listSecurityGroups |
| `modules/security_group_rule` | 0.3 | 후보 | 0 | authorizeSecurityGroupEgress, authorizeSecurityGroupIngress, listSecurityGroups, revokeSecurityGroupEgress, revokeSecurityGroupIngress |
| `modules/service_offering` | 0.2 | 후보 | 3 | createServiceOffering, deleteServiceOffering, listServiceOfferings, updateServiceOffering |
| `modules/ssh_key` | 0.9 | 후보 | 0 | createSSHKeyPair, deleteSSHKeyPair, listSSHKeyPairs, registerSSHKeyPair |
| `modules/ssl_cert` | 0.9 | 후보 | 0 | deleteSslCert, listSslCerts, uploadSslCert |
| `modules/static_nat` | 0.3 | 후보 | 0 | disableStaticNat, enableStaticNat |
| `modules/storage_pool` | 0.4 | 후보 | 8 | cancelStorageMaintenance, createStoragePool, deleteStoragePool, enableStorageMaintenance, listClusters, listStoragePools, listStorageProviders, updateStoragePool |
| `modules/template` | 0.2 | 후보 | 0 | createTemplate, deleteTemplate, extractTemplate, listSnapshots, listTemplates, listVolumes, registerTemplate, updateTemplate, updateTemplatePermissions |
| `modules/traffic_type` | 0.4 | 후보 | 4 | addTrafficType, deleteTrafficType, listTrafficTypes, updateTrafficType |
| `modules/user` | 0.9 | 후보 | 6 | createUser, deleteUser, disableUser, enableUser, getUserKeys, listUsers, lockUser, registerUserKeys, updateUser |
| `modules/user_data` | 0.9 | 후보 | 3 | deleteUserData, listUserData, registerUserData |
| `modules/vlan_ip_range` | 0.4 | 후보 | 3 | createVlanIpRange, deleteVlanIpRange, listVlanIpRanges |
| `modules/volume` | 0.2 | 후보 | 0 | attachVolume, createVolume, deleteVolume, detachVolume, extractVolume, listSnapshots, listVolumes, resizeVolume, uploadVolume |
| `modules/volume_snapshot_policy` | 0.2 | 후보 | 0 | createSnapshotPolicy, deleteSnapshotPolicies, listSnapshotPolicies, listVolumes |
| `modules/vpc` | 0.3 | 후보 | 0 | createVPC, deleteVPC, listVPCOfferings, listVPCs, restartVPC, updateVPC |
| `modules/vpc_offering` | 0.3 | 수정 검토 · state와 enable | 3 | createVPCOffering, deleteVPCOffering, listServiceOfferings, listVPCOfferings, updateVPCOffering |
| `modules/vpc_private_gateway` | 0.3 | 후보 | 2 | createPrivateGateway, deletePrivateGateway, listNetworkOfferings, listPrivateGateways |
| `modules/vpn_connection` | 0.3 | 수정 검토 · 범위 인자 | 0 | createVpnConnection, createVpnGateway, deleteVpnConnection, listVpnConnections, listVpnCustomerGateways, listVpnGateways |
| `modules/vpn_customer_gateway` | 0.3 | 후보 | 0 | createVpnCustomerGateway, deleteVpnCustomerGateway, listVpnCustomerGateways, updateVpnCustomerGateway |
| `modules/vpn_gateway` | 0.3 | 수정 검토 · 범위 인자 | 0 | createVpnGateway, deleteVpnGateway, listVpnGateways |
| `modules/vpn_user` | 0.3 | 후보 | 0 | addVpnUser, listVpnUsers, removeVpnUser |
| `modules/zone` | 0.4 | 후보 | 3 | createZone, deleteZone, listZones, updateZone |
| `modules/zone_info` | 0.1 | 후보 | 0 | listZones |

## 명령별 관리자 스키마와 기본 일반 사용자 정책

필수 인자는 listApis의 required 표시만 옮겼다. 조건부 필수 항목은 서버 구현을 별도로 확인해야 한다.

| 명령 | HTTP | 비동기 | 기본 User ALLOW | 필수 인자 |
|---|---|---|---|---|
| `activateProject` | POST | 예 | 예 | id |
| `addCluster` | POST | 아니요 | 미등재 | clustername, clustertype, hypervisor, podid, zoneid |
| `addHost` | POST | 아니요 | 미등재 | hypervisor, podid, url, zoneid |
| `addImageStore` | POST | 아니요 | 미등재 | provider |
| `addIpToNic` | POST | 예 | 예 | nicid |
| `addNicToVirtualMachine` | POST | 예 | 예 | networkid, virtualmachineid |
| `addRegion` | POST | 아니요 | 미등재 | endpoint, id, name |
| `addTrafficType` | POST | 예 | 미등재 | physicalnetworkid, traffictype |
| `addVpnUser` | POST | 예 | 예 | password, username |
| `assignToLoadBalancerRule` | POST | 예 | 예 | id |
| `associateIpAddress` | POST | 예 | 예 | — |
| `attachIso` | POST | 예 | 예 | id, virtualmachineid |
| `attachVolume` | POST | 예 | 예 | id, virtualmachineid |
| `authorizeSecurityGroupEgress` | POST | 예 | 예 | — |
| `authorizeSecurityGroupIngress` | POST | 예 | 예 | — |
| `cancelHostMaintenance` | POST | 예 | 미등재 | id |
| `cancelStorageMaintenance` | POST | 예 | 미등재 | id |
| `changeServiceForRouter` | POST | 아니요 | 미등재 | id, serviceofferingid |
| `changeServiceForVirtualMachine` | POST | 아니요 | 예 | id, serviceofferingid |
| `configureInternalLoadBalancerElement` | POST | 예 | 미등재 | enabled, id |
| `configureVirtualRouterElement` | POST | 예 | 미등재 | enabled, id |
| `createAccount` | POST | 아니요 | 미등재 | email, firstname, lastname, password, username |
| `createAffinityGroup` | POST | 예 | 예 | name, type |
| `createDiskOffering` | POST | 아니요 | 미등재 | name |
| `createDomain` | POST | 아니요 | 미등재 | name |
| `createEgressFirewallRule` | POST | 예 | 예 | networkid, protocol |
| `createFirewallRule` | POST | 예 | 예 | ipaddressid, protocol |
| `createInstanceGroup` | POST | 아니요 | 예 | name |
| `createLoadBalancer` | POST | 예 | 예 | algorithm, instanceport, name, networkid, scheme, sourceipaddressnetworkid, sourceport |
| `createLoadBalancerRule` | POST | 예 | 예 | algorithm, name, privateport, publicport |
| `createNetwork` | POST | 아니요 | 예 | name, networkofferingid, zoneid |
| `createNetworkACL` | POST | 예 | 예 | protocol |
| `createNetworkACLList` | POST | 예 | 예 | name |
| `createNetworkOffering` | POST | 아니요 | 미등재 | guestiptype, name, traffictype |
| `createPhysicalNetwork` | POST | 예 | 미등재 | name, zoneid |
| `createPod` | POST | 아니요 | 미등재 | name, zoneid |
| `createPortForwardingRule` | POST | 예 | 예 | ipaddressid, privateport, protocol, publicport, virtualmachineid |
| `createPrivateGateway` | POST | 예 | 미등재 | gateway, ipaddress, netmask, vpcid |
| `createProject` | POST | 예 | 예 | name |
| `createRole` | POST | 아니요 | 미등재 | name |
| `createRolePermission` | POST | 아니요 | 미등재 | permission, roleid, rule |
| `createSSHKeyPair` | POST | 아니요 | 예 | name |
| `createSecurityGroup` | POST | 아니요 | 예 | name |
| `createServiceOffering` | POST | 아니요 | 미등재 | name |
| `createSnapshotPolicy` | POST | 아니요 | 예 | intervaltype, maxsnaps, schedule, timezone, volumeid |
| `createStoragePool` | POST | 아니요 | 미등재 | name, url, zoneid |
| `createTags` | POST | 예 | 예 | resourceids, resourcetype, tags |
| `createTemplate` | POST | 예 | 예 | name, ostypeid |
| `createUser` | POST | 아니요 | 미등재 | account, email, firstname, lastname, password, username |
| `createVMSnapshot` | POST | 예 | 예 | virtualmachineid |
| `createVPC` | POST | 예 | 예 | name, vpcofferingid, zoneid |
| `createVPCOffering` | POST | 예 | 미등재 | name |
| `createVlanIpRange` | POST | 아니요 | 미등재 | — |
| `createVolume` | POST | 예 | 예 | — |
| `createVpnConnection` | POST | 예 | 예 | s2scustomergatewayid, s2svpngatewayid |
| `createVpnCustomerGateway` | POST | 예 | 예 | cidrlist, esppolicy, gateway, ikepolicy, ipsecpsk |
| `createVpnGateway` | POST | 예 | 예 | vpcid |
| `createZone` | POST | 아니요 | 미등재 | dns1, internaldns1, name, networktype |
| `deleteAccount` | POST | 예 | 미등재 | id |
| `deleteAffinityGroup` | POST | 예 | 예 | — |
| `deleteCluster` | POST | 아니요 | 미등재 | id |
| `deleteDiskOffering` | POST | 아니요 | 미등재 | id |
| `deleteDomain` | POST | 예 | 미등재 | id |
| `deleteEgressFirewallRule` | POST | 예 | 예 | id |
| `deleteFirewallRule` | POST | 예 | 예 | id |
| `deleteHost` | POST | 아니요 | 미등재 | id |
| `deleteImageStore` | POST | 아니요 | 미등재 | id |
| `deleteInstanceGroup` | POST | 아니요 | 예 | id |
| `deleteIso` | POST | 예 | 예 | id |
| `deleteLoadBalancer` | POST | 예 | 예 | id |
| `deleteLoadBalancerRule` | POST | 예 | 예 | id |
| `deleteNetwork` | POST | 예 | 예 | id |
| `deleteNetworkACL` | POST | 예 | 예 | id |
| `deleteNetworkACLList` | POST | 예 | 예 | id |
| `deleteNetworkOffering` | POST | 아니요 | 미등재 | id |
| `deletePhysicalNetwork` | POST | 예 | 미등재 | id |
| `deletePod` | POST | 아니요 | 미등재 | id |
| `deletePortForwardingRule` | POST | 예 | 예 | id |
| `deletePrivateGateway` | POST | 예 | 미등재 | id |
| `deleteProject` | POST | 예 | 예 | id |
| `deleteRole` | POST | 아니요 | 미등재 | id |
| `deleteRolePermission` | POST | 아니요 | 미등재 | id |
| `deleteSSHKeyPair` | POST | 아니요 | 예 | name |
| `deleteSecurityGroup` | POST | 아니요 | 예 | — |
| `deleteServiceOffering` | POST | 아니요 | 미등재 | id |
| `deleteSnapshotPolicies` | POST | 아니요 | 예 | — |
| `deleteSslCert` | POST | 아니요 | 예 | id |
| `deleteStoragePool` | POST | 아니요 | 미등재 | id |
| `deleteTags` | POST | 예 | 예 | resourceids, resourcetype |
| `deleteTemplate` | POST | 예 | 예 | id |
| `deleteTrafficType` | POST | 예 | 미등재 | id |
| `deleteUser` | POST | 아니요 | 미등재 | id |
| `deleteUserData` | POST | 아니요 | 미등재 | id |
| `deleteVMSnapshot` | POST | 예 | 예 | vmsnapshotid |
| `deleteVPC` | POST | 예 | 예 | id |
| `deleteVPCOffering` | POST | 예 | 미등재 | id |
| `deleteVlanIpRange` | POST | 아니요 | 미등재 | id |
| `deleteVolume` | POST | 아니요 | 예 | id |
| `deleteVpnConnection` | POST | 예 | 예 | id |
| `deleteVpnCustomerGateway` | POST | 예 | 예 | id |
| `deleteVpnGateway` | POST | 예 | 예 | id |
| `deleteZone` | POST | 아니요 | 미등재 | id |
| `deployVirtualMachine` | POST | 예 | 예 | serviceofferingid, zoneid |
| `destroyRouter` | POST | 예 | 미등재 | id |
| `destroyVirtualMachine` | POST | 예 | 예 | id |
| `detachIso` | POST | 예 | 예 | virtualmachineid |
| `detachVolume` | POST | 예 | 예 | — |
| `disableAccount` | POST | 예 | 미등재 | lock |
| `disableStaticNat` | POST | 예 | 예 | ipaddressid |
| `disableUser` | POST | 예 | 미등재 | id |
| `disassociateIpAddress` | POST | 예 | 예 | — |
| `enableAccount` | POST | 아니요 | 미등재 | — |
| `enableStaticNat` | POST | 아니요 | 예 | ipaddressid, virtualmachineid |
| `enableStorageMaintenance` | POST | 예 | 미등재 | id |
| `enableUser` | POST | 아니요 | 미등재 | id |
| `extractTemplate` | POST | 예 | 예 | id, mode |
| `extractVolume` | POST | 예 | 예 | id, mode, zoneid |
| `getUser` | GET | 아니요 | 미등재 | userapikey |
| `getUserKeys` | GET | 아니요 | 미등재 | id |
| `getVirtualMachineUserData` | GET | 아니요 | 예 | virtualmachineid |
| `ldapCreateAccount` | POST | 아니요 | 미등재 | username |
| `linkAccountToLdap` | POST | 아니요 | 미등재 | account, domainid, ldapdomain |
| `listAccounts` | GET | 아니요 | 예 | — |
| `listAffinityGroupTypes` | GET | 아니요 | 예 | — |
| `listAffinityGroups` | GET | 아니요 | 예 | — |
| `listCapabilities` | GET | 아니요 | 예 | — |
| `listClusters` | GET | 아니요 | 미등재 | — |
| `listConfigurations` | GET | 아니요 | 미등재 | — |
| `listDiskOfferings` | GET | 아니요 | 예 | — |
| `listDomains` | GET | 아니요 | 미등재 | — |
| `listEgressFirewallRules` | GET | 아니요 | 예 | — |
| `listFirewallRules` | GET | 아니요 | 예 | — |
| `listHosts` | GET | 아니요 | 미등재 | — |
| `listHypervisors` | GET | 아니요 | 예 | — |
| `listImageStores` | GET | 아니요 | 미등재 | — |
| `listInstanceGroups` | GET | 아니요 | 예 | — |
| `listInternalLoadBalancerElements` | GET | 아니요 | 미등재 | — |
| `listInternalLoadBalancerVMs` | GET | 아니요 | 미등재 | — |
| `listIsos` | GET | 아니요 | 예 | — |
| `listLoadBalancerRuleInstances` | GET | 아니요 | 예 | id |
| `listLoadBalancerRules` | GET | 아니요 | 예 | — |
| `listLoadBalancers` | GET | 아니요 | 예 | — |
| `listNetworkACLLists` | GET | 아니요 | 예 | — |
| `listNetworkACLs` | GET | 아니요 | 예 | — |
| `listNetworkOfferings` | GET | 아니요 | 예 | — |
| `listNetworkServiceProviders` | GET | 아니요 | 미등재 | — |
| `listNetworks` | GET | 아니요 | 예 | — |
| `listNics` | GET | 아니요 | 예 | virtualmachineid |
| `listOsTypes` | GET | 아니요 | 예 | — |
| `listPhysicalNetworks` | GET | 아니요 | 미등재 | — |
| `listPods` | GET | 아니요 | 미등재 | — |
| `listPortForwardingRules` | GET | 아니요 | 예 | — |
| `listPrivateGateways` | GET | 아니요 | 예 | — |
| `listProjects` | GET | 아니요 | 예 | — |
| `listPublicIpAddresses` | GET | 아니요 | 예 | — |
| `listRegions` | GET | 아니요 | 예 | — |
| `listResourceLimits` | GET | 아니요 | 예 | — |
| `listRolePermissions` | GET | 아니요 | 미등재 | — |
| `listRoles` | GET | 아니요 | 미등재 | — |
| `listRouters` | GET | 아니요 | 미등재 | — |
| `listSSHKeyPairs` | GET | 아니요 | 예 | — |
| `listSecurityGroups` | GET | 아니요 | 예 | — |
| `listServiceOfferings` | GET | 아니요 | 예 | — |
| `listSnapshotPolicies` | GET | 아니요 | 예 | — |
| `listSnapshots` | GET | 아니요 | 예 | — |
| `listSslCerts` | GET | 아니요 | 예 | — |
| `listStoragePools` | GET | 아니요 | 미등재 | — |
| `listStorageProviders` | GET | 아니요 | 미등재 | type |
| `listTags` | GET | 아니요 | 예 | — |
| `listTemplates` | GET | 아니요 | 예 | templatefilter |
| `listTrafficTypes` | GET | 아니요 | 미등재 | physicalnetworkid |
| `listUserData` | GET | 아니요 | 미등재 | — |
| `listUsers` | GET | 아니요 | 예 | — |
| `listVMSnapshot` | GET | 아니요 | 예 | — |
| `listVPCOfferings` | GET | 아니요 | 예 | — |
| `listVPCs` | GET | 아니요 | 예 | — |
| `listVirtualMachines` | GET | 아니요 | 예 | — |
| `listVirtualRouterElements` | GET | 아니요 | 미등재 | — |
| `listVlanIpRanges` | GET | 아니요 | 미등재 | — |
| `listVolumes` | GET | 아니요 | 예 | — |
| `listVpnConnections` | GET | 아니요 | 예 | — |
| `listVpnCustomerGateways` | GET | 아니요 | 예 | — |
| `listVpnGateways` | GET | 아니요 | 예 | — |
| `listVpnUsers` | GET | 아니요 | 예 | — |
| `listZones` | GET | 아니요 | 예 | — |
| `lockUser` | POST | 아니요 | 미등재 | id |
| `migrateVirtualMachine` | POST | 예 | 미등재 | virtualmachineid |
| `prepareHostForMaintenance` | POST | 예 | 미등재 | id |
| `queryAsyncJobResult` | GET | 아니요 | 예 | — |
| `rebootRouter` | POST | 예 | 미등재 | id |
| `rebootVirtualMachine` | POST | 예 | 예 | id |
| `recoverVirtualMachine` | POST | 아니요 | 예 | id |
| `registerIso` | POST | 아니요 | 예 | name, url, zoneid |
| `registerSSHKeyPair` | POST | 아니요 | 예 | name, publickey |
| `registerTemplate` | POST | 아니요 | 예 | format, hypervisor, name, url |
| `registerUserData` | POST | 아니요 | 미등재 | name, userdata |
| `registerUserKeys` | POST | 아니요 | 예 | id |
| `removeFromLoadBalancerRule` | POST | 예 | 예 | id |
| `removeIpFromNic` | POST | 예 | 예 | id |
| `removeNicFromVirtualMachine` | POST | 예 | 예 | nicid, virtualmachineid |
| `removeRegion` | POST | 아니요 | 미등재 | id |
| `removeVpnUser` | POST | 예 | 예 | username |
| `replaceNetworkACLList` | POST | 예 | 예 | aclid |
| `resetPasswordForVirtualMachine` | POST | 예 | 예 | id |
| `resetSSHKeyForVirtualMachine` | POST | 예 | 예 | id |
| `resizeVolume` | POST | 예 | 예 | id |
| `restartNetwork` | POST | 예 | 예 | id |
| `restartVPC` | POST | 예 | 예 | id |
| `restoreVirtualMachine` | POST | 예 | 예 | virtualmachineid |
| `revertToVMSnapshot` | POST | 예 | 예 | vmsnapshotid |
| `revokeSecurityGroupEgress` | POST | 예 | 예 | id |
| `revokeSecurityGroupIngress` | POST | 예 | 예 | id |
| `startInternalLoadBalancerVM` | POST | 예 | 미등재 | id |
| `startRouter` | POST | 예 | 미등재 | id |
| `startVirtualMachine` | POST | 예 | 예 | id |
| `stopInternalLoadBalancerVM` | POST | 예 | 미등재 | id |
| `stopRouter` | POST | 예 | 미등재 | id |
| `stopVirtualMachine` | POST | 예 | 예 | id |
| `suspendProject` | POST | 예 | 예 | id |
| `updateCluster` | POST | 아니요 | 미등재 | id |
| `updateConfiguration` | POST | 아니요 | 미등재 | name |
| `updateDiskOffering` | POST | 아니요 | 미등재 | id |
| `updateDomain` | POST | 아니요 | 미등재 | id |
| `updateHost` | POST | 아니요 | 미등재 | id |
| `updateIso` | POST | 아니요 | 예 | id |
| `updateLoadBalancer` | POST | 예 | 예 | id |
| `updateLoadBalancerRule` | POST | 예 | 예 | id |
| `updateNetwork` | POST | 예 | 예 | id |
| `updateNetworkACLItem` | POST | 예 | 예 | id |
| `updateNetworkOffering` | POST | 아니요 | 미등재 | — |
| `updateNetworkServiceProvider` | POST | 예 | 미등재 | id |
| `updatePhysicalNetwork` | POST | 예 | 미등재 | id |
| `updatePod` | POST | 아니요 | 미등재 | id |
| `updateProject` | POST | 예 | 예 | id |
| `updateRegion` | POST | 아니요 | 미등재 | id |
| `updateResourceLimit` | POST | 아니요 | 미등재 | resourcetype |
| `updateRole` | POST | 아니요 | 미등재 | id |
| `updateRolePermission` | POST | 아니요 | 미등재 | roleid |
| `updateServiceOffering` | POST | 아니요 | 미등재 | id |
| `updateStoragePool` | POST | 아니요 | 미등재 | id |
| `updateTemplate` | POST | 아니요 | 예 | id |
| `updateTemplatePermissions` | POST | 아니요 | 예 | id |
| `updateTrafficType` | POST | 예 | 미등재 | id |
| `updateUser` | POST | 아니요 | 예 | id |
| `updateVPC` | POST | 예 | 예 | id |
| `updateVPCOffering` | POST | 예 | 미등재 | id |
| `updateVirtualMachine` | POST | 아니요 | 예 | id |
| `updateVmNicIp` | POST | 예 | 예 | nicid |
| `updateVpnCustomerGateway` | POST | 예 | 예 | cidrlist, esppolicy, gateway, id, ikepolicy, ipsecpsk |
| `updateZone` | POST | 아니요 | 미등재 | id |
| `uploadSslCert` | POST | 아니요 | 예 | certificate, name, privatekey |
| `uploadVolume` | POST | 예 | 예 | format, name, url, zoneid |
