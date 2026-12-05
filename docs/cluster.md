# 클러스터 제약

리전은 `ap-chuncheon-1`이다. 워커는 ARM A1 두 대(각 2 OCPU, 12GB)이고 증설 여유가 없다. CNI는 Flannel이라 NetworkPolicy가 적용되지 않는다. Flannel을 바꾸거나 노드 풀을 fault domain으로 나누는 작업은 노드를 다시 만든다. 이 문서의 유지보수 범위가 아니다.

Kubernetes API 6443은 IP 제한을 두지 않는다. 로그인이 게이트다.

## NLB는 하나

공개 오리진은 Traefik Service `edge/infra-traefik`의 OCI NLB 하나다. 예약 주소는 `134.185.104.125`다. Gateway `public`도 이 주소를 쓴다. 두 번째 로드밸런서를 만들지 않는다.

이 Service를 다른 네임스페이스로 옮기면 이전 Service가 예약 IP를 계속 잡는다. 새 Service는 `<pending>`이 되고 Cloudflare는 522를 반환한다. 이전 Service를 지운 뒤에 새 Service에 같은 주소가 붙는지 확인한다.

보안 목록은 80/443과 워커 NodePort `30000–32767`을 Cloudflare IPv4만 허용한다. NLB 헬스체크는 VCN `10.0.0.0/16`이다. 작업 머신에서 그 IP의 443으로 직접 붙으면 응답이 없다. 오리진 확인은 클러스터 안 Service로 한다.

## 네임스페이스는 역할 이름

제품 이름으로 네임스페이스를 만들지 않는다. 프록시를 바꿀 때마다 네임스페이스를 옮기면 NLB IP와 Sealed Secret이 같이 움직인다.

| 네임스페이스 | 역할 |
| --- | --- |
| `edge` | 공개 Gateway와 Traefik |
| `serverless` | Nuclio 대시보드와 함수 |
| `argocd` | Argo CD |
| `crowdsec` | CrowdSec과 공유 디스크 |

`nuclio`, `ingress-nginx`, `traefik` 네임스페이스는 쓰지 않는다.

## 디스크

`crowdsec/core-pvc`는 OCI 블록 볼륨 50Gi, `ReadWriteOnce`다. 클레임은 네임스페이스 밖 파드가 마운트할 수 없고, 한 노드에만 붙는다. CrowdSec LAPI와 LiveSync CouchDB는 같은 노드에 둔다. `crowdsec`은 역할 이름이 아니다. 디스크가 그 네임스페이스에 있어서 소비자도 거기 있다.

subPath를 쓰는 CrowdSec 값은 `cleanup-subpath-dirs` init container와 같이 둔다. `scripts/lint_crowdsec_convention.py`가 검사한다. 그 정리는 `config/`와 `crowdsec/`만 지운다. LiveSync `livesync/`는 지우지 않는다. Nuclio 함수 레지스트리(`registry`)와 `registry-gc`는 `core-pvc`를 쓰지 않고 OCI Object Storage `nuclio-registry` 버킷(S3 호환 API)을 백엔드로 써서 stateless로 돈다. 백업 CronJob(`livesync-backup`)은 HTTP로 CouchDB를 덤프해 `emptyDir`에 쓴 뒤 OCI Object Storage `livesync-backup` 버킷에 올린다.

## 노드를 바꿀 때

이 클러스터는 `BASIC_CLUSTER`다. 노드 순환(`node_pool_cycling_details`, `INSTANCE_REPLACE`, `BOOT_VOLUME_REPLACE`)과 노드 풀 축출 설정은 Enhanced 전용이다. Basic 에서 넣으면 `UpdateNodePool`이 400으로 거절된다. Enhanced 로 바꾸면 클러스터 관리 비용이 생긴다.

Terraform 은 노드 풀의 쿠버네티스 버전과 이미지만 제자리에서 갱신한다. 그 변경은 이미 떠 있는 노드를 갈아끼우지 않는다. Apply 다음 `scripts/replace_basic_oke_nodes.sh`가 오래된 노드를 한 대씩 지운다. `isDecrementSize`는 false라 풀 크기는 2로 남고, OKE가 그 노드를 종료한 뒤 같은 풀에 새 노드를 만든다. 세 번째 인스턴스를 만들지 않는다. A1 Always Free 할당량은 노드 두 대가 다 쓴다. 노드 풀 조회에는 종료된 노드가 `DELETED`로 한동안 남는다. 대수는 `ACTIVE`만 센다.

삭제는 유예 `PT20M` 뒤에 파드가 남아 있어도 그 인스턴스를 강제 종료한다. 종료 전에 그 인스턴스의 부트 볼륨 OCID를 기록하고, 종료 뒤에도 `AVAILABLE`이면 그 볼륨만 지운다. 붙어 있지 않은 볼륨을 훑어 지우지 않는다. `core-pvc`는 블록 볼륨이라 노드를 지울 때 분리만 되고 클레임은 남는다.

클러스터, 노드 풀, VCN, NAT, 인터넷 게이트웨이, 서비스 게이트웨이, 서브넷, `livesync-backup`/`nuclio-registry` 버킷은 `prevent_destroy`다. plan/apply가 이것을 교체하거나 지우면 적용 전에 실패한다. 클러스터를 다시 만들면 Terraform 밖에 있는 NLB와 블록 볼륨이 남는다.
