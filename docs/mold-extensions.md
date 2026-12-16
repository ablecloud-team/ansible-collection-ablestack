# ABLESTACK Mold 1차 확장

Mold 4.23.0.0, KVM, Python 3.12, cs 5.2.0으로 실제 API 동작을 확인했다. 인증은 실행 환경의 MOLD_ENDPOINT, MOLD_KEY, MOLD_SECRET을 사용한다. 예제의 변수는 실행 계정에서 조회할 수 있는 리소스의 값으로 지정한다.

## 먼저 조회하기

저장소 루트에서 [조회용 Playbook](../examples/mold/inspect.yml)을 실행한다.

```bash
ansible-playbook -i localhost, examples/mold/inspect.yml -e 'mold_zone=example'
ansible-doc ablestack.mold.shared_fs
ansible-doc ablestack.mold.backup_restore
```

| 모듈 | 주요 입력 | 반환 값 |
|---|---|---|
| storage_pool_info | zone, 선택적 pool_type 및 name | pools |
| shared_fs_info | zone, 선택적 name 또는 id | filesystems |
| shared_fs | zone, name, state | shared_fs |
| instance_migration | vm_id, host_id | instance, target_host_id |
| backup_info | zone, 선택적 vm_id 또는 backup_id | offerings, backups |
| backup | vm_id, state 및 작업별 식별자 | backup, offering_id |
| backup_restore | zone, backup_id, name, network_ids, service_offering_id | instance |

모든 모듈은 check mode를 지원한다. 조회와 사전 검사는 실행하지만 실제 할당, 서비스 시작이나 공급자 내부 처리의 성공까지 예측하지 않는다. 각 비동기 작업과 이후 공급자 상태 확인에는 api_job_timeout과 api_poll_interval이 적용된다. 대기 시간이 지나더라도 서버 작업은 계속될 수 있다. 재시도 전 현재 상태를 확인한다.

## Glue 스토리지와 캐시

- storage_pool_info의 pool_type에 RBD 또는 SharedMountPoint를 지정한다. 후자는 공유 마운트 유형이므로 실제 Glue GFS 여부를 관리자가 등록한 풀과 경로로 확인한다. RBD의 연결 세부 정보와 인증정보는 출력하지 않는다.
- VM 생성 시 instance.root_storage_pool, 데이터 디스크 생성 시 volume.storage_pool, SharedFS 초기 할당 시 shared_fs.storage_pool에 풀 이름이나 UUID를 지정한다. 현재 Zone에서 Up 상태인 단일 풀을 선택한다. 관리자용 listStoragePools 권한이 필요하다. 기존 디스크를 이동하지 않는다.
- service_offering.cache_mode와 disk_offering.cache_mode는 none, writeback, writethrough를 받는다. 컴퓨트 오퍼링의 cache_mode와 shareable은 생성용이다. 기존 설정과 충돌하면 실패한다. NAS 백업에는 shareable=false인 오퍼링을 사용한다.
- 실제 GFS에서 ROOT와 1 GiB 데이터 디스크의 storageid 및 cachemode=writeback을 listVolumes로 확인했다. RBD는 해당 Zone에 풀이 없어 모의 응답으로 유형 필터링과 선택만 시험했다. 실제 RBD 배치와 호스트 캐시 XML 확인은 RBD 전용 환경의 후속 작업이다.

## SharedFS

```yaml
- name: Create SharedFS with a new data volume
  ablestack.mold.shared_fs:
    zone: "{{ mold_zone }}"
    name: team-files
    request_id: "{{ creation_request_uuid }}"
    network_id: "{{ network_uuid }}"
    service_offering_id: "{{ eligible_compute_uuid }}"
    disk_offering_id: "{{ custom_disk_uuid }}"
    storage_pool: "{{ pool_uuid }}"
    size: 4
    filesystem: XFS
  register: created
```

1. present는 새 데이터 디스크를 준비한다. 같은 요청에 동일한 request_id를 사용한다. listSharedFileSystemServiceOfferings의 eligibility가 selectable이고 추가 입력이 필요 없는 오퍼링만 지원한다. DHCP에는 UserData를 지원하는 네트워크가 필요하다. STATIC은 L2 전용이며 ip_cidr을 지정한다.
2. 기존 리소스의 설명은 description으로 변경한다. stopped와 started는 정지 및 시작을 의미한다. 생성이 중단되면 shared_fs_info의 creationstage 및 creationrequestid를 확인한다. 새 볼륨의 초기 준비에 한해 기존 id와 원래 request_id로 state=resume을 실행한다. 임의로 다른 생성 요청을 보내지 않는다.
3. 삭제 전 정지하고 shared_fs_info에 id와 deletion_impact=true를 전달한다. 검토한 deletion_plan.fingerprint를 plan_fingerprint에 지정한다. absent는 id, 정확한 confirm_name, 별도 삭제 request_id를 요구한다. **서비스와 ROOT를 즉시 영구 삭제**하고 기본적으로 DATA는 보존한다. 특정 DATA도 삭제하려면 검토한 삭제 가능 UUID만 delete_volume_ids에 나열하고 confirm_data_loss=true를 명시한다. 보호된 볼륨과 바뀐 계획은 거부한다.
4. 기존 볼륨 가져오기, 사용자 정의 컴퓨트 입력, NFS·SMB 공유 및 블록 서비스 구성, 삭제 복구 절차는 별도 준비·권한·영향 검토가 필요해 제외했다.

실제 격리 네트워크에서 최초 생성 중 UPGRADE_LOCKED가 발생했다. 원래 UUID로 재개해 READY를 확인했고 설명 변경과 정지·시작·정지, 각 단계 재실행 및 삭제 후 재실행을 검증했다. DATA는 테스트로 생성한 볼륨 한 개만 선택했다.

## 호스트 이동

```yaml
- name: Move a running VM to another eligible KVM host
  ablestack.mold.instance_migration:
    vm_id: "{{ vm_uuid }}"
    host_id: "{{ target_host_uuid }}"
```

findHostsForMigration에서 suitableformigration=true, requiresStorageMotion=false인 대상만 허용한다. 실행 후 Running 상태와 hostid를 대조한다. 이미 해당 호스트에 있으면 변경하지 않는다. 실제 임시 VM 이동 및 재실행을 확인했다. 스토리지 동시 이동과 GPU·FT 전용 경로는 각각 디스크 배치와 장치별 검증이 필요하다.

## NAS 백업과 복구

```yaml
- name: Assign a manual backup offering
  ablestack.mold.backup:
    vm_id: "{{ vm_uuid }}"
    state: assigned
    offering_id: "{{ backup_offering_uuid }}"

- name: Create a named recovery point
  ablestack.mold.backup:
    vm_id: "{{ vm_uuid }}"
    name: before-upgrade
  register: point

- name: Restore into a separate stopped VM
  ablestack.mold.backup_restore:
    zone: "{{ mold_zone }}"
    backup_id: "{{ point.backup.id }}"
    name: recovered-vm
    service_offering_id: "{{ compute_uuid }}"
    network_ids:
      - "{{ recovery_network_uuid }}"
```

- 수동 백업을 허용하는 ablestack-nas 공급자만 지원한다. 같은 VM에서 동일한 이름은 기존 복구 지점을 사용한다. 추가 백업에는 새 이름을 사용한다. 작업 접수 후 BackedUp까지 기다린다.
- 같은 Zone에 새 VM으로 복구한다. 원본 IP 보존과 자동 시작은 요청하지 않는다. 작업 결과의 새 VM ID로 Stopped 상태를 확인하고 mold_restore_source 태그를 기록한다. 동일 이름이 이미 있으면 원본 백업 태그가 일치해야 재사용한다. 타임아웃이나 태그 기록 실패 시 생성된 VM을 직접 확인한다. 기존 VM 덮어쓰기, 타 Zone, 예약 정책, 다른 공급자와 강제 체인 삭제는 별도 검증이 필요하다.
- backup의 absent는 vm_id, name 및 confirm_backup_id를 요구한다. getBackupDeletionPlan이 대상 하나만 포함하고 종속 백업이 없을 때만 승인된 계획으로 삭제한다. unassigned는 현재 offering_id가 일치하고 복구 지점 및 예약이 없어야 한다.
- 실제 NAS에서 백업 및 신규 VM 복구를 확인했다. 원본은 실행 중이었고 복구 VM의 별도 UUID와 10 GiB ROOT의 Ready 상태를 대조했다. 게스트 내부 파일 무결성과 애플리케이션 일관성은 검증하지 않았다. 복구 지점 삭제와 오퍼링 해제도 재실행해 확인했다.
