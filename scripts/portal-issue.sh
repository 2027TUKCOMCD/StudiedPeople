#!/bin/sh
# Portal 서명 링크(자격 증명) 발급. 배포한 서버의 프로젝트 폴더에서 실행한다.
#
#   scripts/portal-issue.sh <subject> [유효기간, 기본 720h]
#
# 결과(자격 증명과 링크)는 화면에 찍지 않고 secrets/portal-link-<subject>.txt(권한 600)에 저장한다.
# subject는 compose.portal.yaml의 --auth-allow 목록에 있어야 들어올 수 있다.
# 링크의 호스트는 실행 중인 portal 로그의 짧은 주소에서 읽는다. 직접 정하려면 PORTAL_HOST=<호스트>.
set -eu

subject=${1:?사용법: scripts/portal-issue.sh <subject> [유효기간]}
expires=${2:-720h}
cd "$(dirname "$0")/.."
# 서버의 Docker 엔진은 kiri다(기본 docker context는 다른 프로젝트가 쓰는 colima). 따로 정하지 않았으면 kiri 소켓을 쓴다.
if [ -z "${DOCKER_HOST:-}" ] && [ -S "$HOME/.kiri/run/docker.sock" ]; then
  export DOCKER_HOST="unix://$HOME/.kiri/run/docker.sock" DOCKER_CONFIG="$HOME/.kiri/docker-cli"
fi
compose="docker compose -f compose.yaml -f compose.portal.yaml"

# 로그는 콘솔 형식(alias_url=https://…, 색 코드 포함)이거나 JSON("alias_url":"https://…")이다.
pick() {
  $compose logs --no-log-prefix portal 2>/dev/null | sed "s/$(printf '\033')\[[0-9;]*m//g" \
    | grep -oE "\"?$1\"?[=:]\"?https://[^\" ]+" | tail -n 1 | sed 's/.*https:\/\///; s/\/.*//; s/:443$//'
}
host=${PORTAL_HOST:-$(pick alias_url)}
[ -n "$host" ] || host=$(pick public_url)
[ -n "$host" ] || { echo "portal 로그에서 주소를 찾지 못했습니다. portal이 떠 있는지 보거나 PORTAL_HOST를 지정하세요." >&2; exit 1; }

if ! grep -A1 -e '- --auth-allow' compose.portal.yaml | grep -qx "      - $subject"; then
  echo "주의: '$subject'가 compose.portal.yaml의 --auth-allow에 없습니다. 추가하고 portal을 다시 띄워야 들어올 수 있습니다." >&2
fi

umask 077
mkdir -p secrets
out="secrets/portal-link-$subject.txt"
$compose run --rm --no-deps -T portal auth issue "$host" --subject "$subject" --expires "$expires" > "$out"
echo "발급: $host · subject=$subject · 유효 $expires → $out (권한 600)"
