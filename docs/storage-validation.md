# Mold 4.23 스토리지 검증

KVM과 SharedMountPoint 환경에서 임시 VM과 1 GiB 데이터 디스크를 사용했다. 기존 VM, 이미지와 스토리지 구성은 변경하지 않았다.

| 대상 | 확인한 작업 | 범위 |
|---|---|---|
| disk_offering | 생성, 이름 및 UUID 참조, cache_mode 변경, 재실행, 삭제 | none에서 writeback으로 변경하고 listDiskOfferings로 확인. writethrough는 인자만 지원 |
| volume | 생성, 정지된 VM에 연결, 분리, 삭제, 재실행 | listVolumes에서 Ready, VM ID, writeback 확인. 연결 상태의 일반 삭제 거부. force 삭제 및 기존 데이터 축소 제외 |
| volume_snapshot_policy | 이름만 지정한 일일 정책의 생성, 재실행, 조회 및 삭제 | 정책 예약 실행을 기다리지 않고 수동 스냅샷을 별도 검증 |
| 볼륨 스냅샷 | API로 생성 및 삭제, volume 모듈로 복구 | BackedUp 확인 후 snapshot 인자로 1 GiB 별도 볼륨을 생성해 Ready 상태와 새 ID, 크기를 대조. 게스트 파일 내용 미검증 |
| template, iso | Zone 범위 및 이름 선택, 삭제 check mode 후 원본 ID 재조회 | 기존 이미지의 등록·삭제는 제외 |
| instance_snapshot | VM 전체 스냅샷은 볼륨 스냅샷과 별도 기능 | 이 검증은 데이터 디스크 대상이며 메모리 캡처와 VM 롤백을 수행하지 않음 |

생성·변경·연결·분리·삭제 전에 check mode 결과를 실제 API 상태와 비교했다. 새 리소스에 고유 이름을 부여하고 종료 시 스냅샷, 복구 볼륨, 원본 데이터 볼륨, VM과 오퍼링이 남지 않았는지 확인했다. 캐시 모드는 Mold API 기준이며 호스트 XML은 확인하지 않았다.
