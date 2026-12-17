ABLESTACK Mold 사용 가이드
===========================

Mold API에 접근할 수 있는 Linux 또는 WSL 컨트롤러에서 실행합니다.
`한글 사용 가이드 <https://github.com/ablecloud-team/ansible-collection-ablestack/blob/main/README.ko.md>`_ 에
설치부터 실습, 기존 Playbook 전환과 문제 해결까지 정리했습니다.

소스에서 설치
-------------

Python 3.12 가상환경을 활성화한 뒤 저장소 최상위 경로에서 실행하세요.

.. code-block:: bash

    python -m pip install 'ansible-core==2.19.15' -r requirements.txt
    export ANSIBLE_COLLECTIONS_PATH="$VIRTUAL_ENV/collections"
    ansible-galaxy collection build --force
    ansible-galaxy collection install ./ablestack-mold-0.1.0.tar.gz --offline --force -p "$ANSIBLE_COLLECTIONS_PATH"
    ansible-doc ablestack.mold.zone_info

모듈 실행 호스트에 ``cs>=5.2.0,<6`` 을 설치합니다. 인벤토리와 조회 플러그인은
컨트롤러에 같은 라이브러리가 필요합니다. cs 5.2.0에서 Python 3.12와 ansible-core 2.19,
3.13과 2.20, 3.14와 2.21 조합을 검증했습니다.

연결 및 인증
------------

``MOLD_ENDPOINT`` 에 ``https://mold.example.org/client/api`` 형태의 API 주소를 설정합니다.
``MOLD_KEY`` 와 ``MOLD_SECRET`` 은 실행 환경으로 전달하세요. 사설 인증서를 사용하면
``MOLD_VERIFY`` 에 신뢰할 CA 번들의 경로를 지정하고 ``MOLD_VALIDATE_CERTS=true`` 를 유지합니다.

모듈과 플러그인에 명시한 옵션, ``MOLD_*``, ``CLOUDSTACK_*`` 순으로 적용합니다.
기존 ``CLOUDSTACK_DANGEROUS_NO_TLS_VERIFY`` 설정을 제거하세요.
기본 요청 방식은 POST이며 인증 서명은 HMAC-SHA256입니다. HTTP 요청 제한시간은
10초, 비동기 작업 대기는 600초, 재조회 간격은 2초입니다. 시간이 초과되면 재시도 전에
Mold에서 작업 상태를 확인합니다.

조회 예제
---------

.. code-block:: bash

    ansible-playbook -i localhost, examples/mold/zones.yml
    ZONE='replace-with-zone-uuid'
    ansible-playbook -i localhost, examples/compute/show.yml -e "mold_zone=$ZONE" -e vm_name=web-01
    ansible-playbook -i localhost, examples/network/list.yml -e "mold_zone=$ZONE"
    ansible-playbook -i localhost, examples/storage/pools.yml -e "mold_zone=$ZONE"
    ansible-inventory -i examples/inventory/mold-instances.yml --graph
    ansible-playbook -i examples/inventory/mold-instances.yml examples/inventory/report.yml

기본 인벤토리 예제에는 실행 중이며 기본 IPv4 주소가 있는 VM이 표시됩니다.
보고서 실행에는 게스트 SSH 접속이 필요 없습니다. 원본 Playbook의 모듈과 플러그인
접두사를 ``ngine_io.cloudstack`` 에서 ``ablestack.mold`` 로 바꾸세요.
VM 시작 요청은 ``state: started``, API 전원 상태는 ``Running`` 입니다.

실습과 정리
-----------

`실습 예제 <https://github.com/ablecloud-team/ansible-collection-ablestack/blob/main/examples/mold/lab.yml>`_ 는
격리 네트워크와 정지 VM, 데이터 볼륨을 만들고 종료 시 삭제합니다. 실습 변수와
실행 동의 방법은 한글 사용 가이드를 참고하세요. 미리보기에서는 네트워크만 검사합니다.
실행이 중단되면 출력된 접두사와 소유권을 확인한 뒤 정리합니다.
