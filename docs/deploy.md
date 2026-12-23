# 배포

SpoofGuard Sim을 자기 서버의 Docker에 띄우고, 원하면 gosuda/portal-tunnel로 인터넷에 공개하는 방법이다.
로컬에서만 쓸 때는 README의 "Docker" 절로 충분하다.

## 구조

```
브라우저 ─TLS─▶ Portal 릴레이(SNI만 보고 넘김) ─▶ portal ─▶ frontend:80 (nginx)
                                                       ├ 정적 파일(index.html, src/, data/)
                                                       ├ /api/… ─▶ api:8000 (FastAPI) ─▶ db:5432 (PostgreSQL 16)
                                                       └ /ws, /ws/jobs/<id> ─▶ api:8000      ▲
                                                                          worker ×2 ─┘ (작업 대기열)
```

- 어느 컨테이너도 호스트에 포트를 열지 않는다. portal은 릴레이로 나가는 연결만 맺는다.
  api, worker, db는 바깥으로 나가는 길도 없는 내부 네트워크(`backend-net`)에만 붙는다.
- TLS는 portal 컨테이너가 끝낸다. 릴레이는 호스트 이름(SNI)만 보고 암호화된 채로 넘긴다.
- 브라우저는 계산하지 않는다. 가상 시나리오는 api가 바로 계산하고, 실험, 탐지기 비교, 공격 평가, ML 학습, 보정은 worker가 대기열에서 꺼내 돌린다.
- 모든 컨테이너는 읽기 전용 루트 파일 시스템, 모든 capability 제거, `no-new-privileges`로 돈다.

| 볼륨 | 내용 | 지우면 |
|---|---|---|
| `portal-identity` | Portal 서명 키와 이름 | 주소가 바뀌고 발급한 링크가 모두 무효가 된다 |
| `pg` | DB(작업, 실험, 실행 결과, 통계, 모델과 매개변수 버전) | 결과가 사라진다 |
| `store` | 실험 보고서 파일, 곡선 캐시, 실행 로그, 학습 데이터셋 | 캐시는 다시 계산된다. 보고서 파일은 사라진다 |

## 처음 한 번

비밀 세 개를 서버에만 만든다. git과 이미지에 넣지 않고 화면에 찍지 않는다.

```bash
umask 077 && mkdir -p secrets
openssl rand -hex 24 | tr -d '\n' > secrets/db-password.txt                      # PostgreSQL 비밀번호
P=$(openssl rand -hex 32)
printf '%s' "$P" > secrets/portal-identity-proof.txt                              # api가 받는 identity proof
printf 'AUTH_IDENTITY_PROOF=%s\n' "$P" > secrets/portal-identity.env; unset P     # portal이 받는 같은 값
```

DB 비밀번호는 db 볼륨을 처음 만들 때 한 번 쓰인다. 나중에 파일만 바꾸면 api가 DB에 붙지 못하므로, 바꾸려면 DB 안에서도 `ALTER USER`를 실행한다.

## 공개 배포

릴레이 주소는 정해 두지 않았다. `PORTAL_RELAY`에 쓸 릴레이를, `PORTAL_NAME`에 주소 앞부분을 정한다.

```bash
export PORTAL_RELAY=https://<릴레이 도메인> PORTAL_NAME=spoofguard
docker compose -f compose.yaml -f compose.portal.yaml up -d --build --wait
```

주소는 `https://<PORTAL_NAME>.<릴레이 도메인>/`이다. 이 저장소의 `compose.portal.yaml`은 공개 모드다.
로그인 없이 주소를 아는 사람은 누구나 들어오고, api는 모든 방문자를 `guest` 하나로 받는다.
그래서 계산과 작업 한도를 방문자 전체가 함께 쓰고, 탐지기 매개변수와 ML 모델 활성화는 막힌다.

코드를 고친 뒤에는 서버로 작업 트리를 옮기고 같은 명령을 다시 실행한다. 옮길 때 `secrets/`, `.env`, `store/`는 덮어쓰거나 지우지 않는다.

## 서명 링크 모드

공개 모드 대신 링크를 받은 사람만 들어오게 하려면, portal에 `--auth credential`과 `--auth-allow <subject>`를 주고
api의 `SPOOFGUARD_IDENTITY_PROOF_FILE`에 proof 파일을 준다. 그러면 portal이 `X-Portal-User`(링크의 subject)와
`X-Portal-Proof`(서버에만 있는 비밀)를 붙이고, api는 proof가 맞는 요청만 받는다.

링크는 `scripts/portal-issue.sh <subject> [유효기간]`으로 발급한다. 결과는 화면에 찍지 않고 `secrets/portal-link-<subject>.txt`에 저장한다.

### 다른 사람에게 주기

사람마다 subject를 따로 두고 `--auth-allow`에 더한 뒤, 그 subject로 링크를 발급해 전한다. 링크는 소지자 토큰이라 받은 사람이 넘기면 그 사람도 들어온다. 유효기간을 짧게 잡는다.

## 확인

```bash
curl -s -o /dev/null -w '%{http_code}\n' https://<PORTAL_NAME>.<릴레이 도메인>/          # 200
dc ps                                                       # 모두 running, api, db, frontend, worker는 healthy
for c in $(dc ps -q); do docker port $c; done               # 빈 출력(열린 포트 없음)
```

`dc`는 `docker compose -f compose.yaml -f compose.portal.yaml`의 줄임이다.

## 운영

- 상태: 화면의 "서버 작업" 영역, 또는 `GET /api/health`(DB, 대기열, 저장 공간).
- 로그: `dc logs -f api worker`. 한 줄에 JSON 하나다(`job_submitted`, `job_done`, `job_failed` 등).
- worker 수: `SPOOFGUARD_WORKERS=3 dc up -d worker`. 작업 하나가 CPU 하나를 쓴다.
- 한도(환경 변수): 작업 하나의 실행 수 `SPOOFGUARD_MAX_RUNS`(200000), subject당 대기와 실행 작업 `SPOOFGUARD_MAX_ACTIVE_JOBS`(2),
  대기열 `SPOOFGUARD_MAX_QUEUE`(20), subject당 초당 계산 `SPOOFGUARD_SIMULATE_PER_S`(2), 작업 시간 `SPOOFGUARD_JOB_TIMEOUT_S`(3600).
- 관리자: 탐지기 매개변수와 ML 모델의 활성 버전은 `SPOOFGUARD_ADMINS`에 있는 subject만 바꾼다(서명 링크 모드).
- 백업: `dc exec -T db pg_dump -U spoofguard -Fc spoofguard > backup.dump`. store 볼륨은 따로 복사한다.

## 한계

- 공개 모드는 숨김이지 잠금이 아니다. 주소를 알거나 짐작한 사람은 누구나 계산과 작업을 걸 수 있다. 한도가 서버 부담을 묶는다.
- 서명 링크는 소지자 토큰이다.
- 관문은 누가 볼 수 있는지만 막는다. 로그인한 사람은 화면 JS를 볼 수 있다. 시뮬레이터 Python 원본과 AIS 샘플은 브라우저로 나가지 않는다.
- Three.js와 웹 글꼴은 사용자의 브라우저가 jsDelivr와 Google Fonts에서 직접 받는다.
- 릴레이가 내려가면 사이트도 내려간다. 릴레이를 하나만 쓰기 때문이다(`--discovery=false`).
