## ABLESTACK Mold 0.1.0

Initial release for Mold 4.23 on KVM. This release includes three modules and one dynamic inventory plugin.

| Component | Purpose |
|---|---|
| `ablestack.mold.zone_info` | Discover visible zones |
| `ablestack.mold.instance_info` | Inspect VM state, service offering and volumes |
| `ablestack.mold.instance` | Manage VM creation, power state, offering changes and removal |
| Inventory plugin `ablestack.mold.instance` | Select guests by scope, state and NIC address |

Install on a controller with Python 3.12–3.14 and a compatible ansible-core 2.19–2.21 environment.

```bash
python -m pip install 'cs>=5.2.0,<6'
ansible-galaxy collection install ablestack.mold:0.1.0
ansible-doc ablestack.mold.instance
```

For an offline installation, download the archive and SHA256SUMS from this release, then run `sha256sum --check SHA256SUMS` before installing the archive. Provide MOLD_ENDPOINT, MOLD_KEY and MOLD_SECRET through the execution environment. Mold requires HMAC-SHA256.

## 한국어 안내

Zone·VM 조회, VM 수명 주기 관리, 동적 인벤토리를 제공합니다. 개발 저장소의 나머지 모듈은 0.1.0에 포함되지 않습니다. 설치된 컬렉션의 README.ko.md에서 인증, 사설 CA 및 조회 예제를 확인하세요.
