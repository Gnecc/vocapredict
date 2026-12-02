#!/bin/sh
set -eu
umask 077

cd "$(dirname "$0")/.."
interface=""
if [ "${1:-}" = --portal ]; then
    interface="${2:-}"
    if [ "$(uname -s)" != Darwin ] || [ "$#" -ne 2 ] ||
        ! printf '%s\n' "$interface" | grep -Eq '^bridge[0-9]+$'; then
        echo 'Uso en macOS: sh scripts/piloto-local.sh --portal bridge100' >&2
        exit 1
    fi
    host="$(ipconfig getifaddr "$interface" 2>/dev/null || true)"
    if [ -z "$host" ]; then
        host="$(ifconfig "$interface" 2>/dev/null | awk '$1 == "inet" {print $2; exit}')"
    fi
    if [ -z "$host" ]; then
        echo "Activa Compartir Internet por Wi-Fi y verifica el puente del punto de acceso." >&2
        exit 1
    fi
    if ! command -v dnsmasq >/dev/null 2>&1; then
        echo 'Instala dnsmasq antes de desconectar la Mac de internet (brew install dnsmasq).' >&2
        exit 1
    fi
else
    host="${1:-127.0.0.1}"
fi
port="${PORT:-8080}"
dns_port=5354
python=backend/.venv/bin/python
export VOCAPREDICT_PILOT_DIR="${VOCAPREDICT_PILOT_DIR:-$PWD/backend/artifacts/piloto}"
export VOCAPREDICT_PILOT_VERSION="${VOCAPREDICT_PILOT_VERSION:-$(git rev-parse --short HEAD)}"
if ! git diff --quiet HEAD; then
    VOCAPREDICT_PILOT_VERSION="$VOCAPREDICT_PILOT_VERSION-local"
fi

"$python" - "$host" "$port" <<'PY'
import ipaddress
import sys
address = ipaddress.IPv4Address(sys.argv[1])
if address.is_unspecified or address.is_multicast or not (address.is_private or address.is_loopback):
    raise SystemExit("Indica la dirección IPv4 local de la computadora.")
if not 1024 <= int(sys.argv[2]) <= 65535:
    raise SystemExit("Indica un puerto entre 1024 y 65535.")
PY

(
    cd frontend
    BUILD_PATH=build-pilot REACT_APP_PILOT=1 npm run build
)

url="http://$host:$port"
echo "Cuestionario: $url"
if [ -z "$interface" ]; then
    exec "$python" -m uvicorn backend.pilot:app --host "$host" --port "$port"
fi

# Redirect only DNS and HTTP addressed to the gateway of this Wi-Fi network.
# Internet Sharing supplies DHCP. Its gateway is the DNS address given to clients.
anchor=com.apple/vocapredict-pilot
dns_pid=""
rules_loaded=""
cleanup() {
    if [ -n "$rules_loaded" ]; then
        sudo /sbin/pfctl -a "$anchor" -f /dev/null
    fi
    if [ -n "$dns_pid" ]; then
        kill "$dns_pid" 2>/dev/null || true
        wait "$dns_pid" 2>/dev/null || true
    fi
}
trap cleanup EXIT

if ! sudo /sbin/pfctl -si | grep -Eq '^Status: Enabled'; then
    echo 'Activa Compartir Internet por Wi-Fi antes de iniciar el portal.' >&2
    exit 1
fi
if ! sudo /sbin/pfctl -sn | grep -Fq 'rdr-anchor "com.apple/*"'; then
    echo 'El cortafuegos activo no tiene el punto de anclaje requerido para el portal.' >&2
    exit 1
fi

rdr_rules="$(cat <<EOF
rdr on $interface inet proto { udp tcp } from $interface:network to $host port 53 -> $host port $dns_port
rdr on $interface inet proto tcp from $interface:network to $host port 80 -> $host port $port
EOF
)"

# Provide local answers for connectivity probes from iOS, Android and Windows.
# An empty server configuration prevents DNS forwarding outside the pilot network.
dnsmasq --conf-file=/dev/null --keep-in-foreground --pid-file= --no-resolv --no-hosts \
    --bind-interfaces --listen-address="$host" --port="$dns_port" \
    --address="/captive.apple.com/www.apple.com/connectivitycheck.gstatic.com/connectivitycheck.android.com/clients3.google.com/www.google.com/play.googleapis.com/www.msftconnecttest.com/www.msftncsi.com/$host" &
dns_pid=$!
printf '%s\n' "$rdr_rules" | sudo /sbin/pfctl -n -a "$anchor" -f -
if ! /usr/bin/dig @"$host" -p "$dns_port" captive.apple.com A +time=1 +tries=3 +short |
    grep -Fxq "$host" || ! kill -0 "$dns_pid"; then
    echo 'El DNS local del portal no respondió en la dirección del punto de acceso.' >&2
    exit 1
fi
printf '%s\n' "$rdr_rules" | sudo /sbin/pfctl -a "$anchor" -f -
rules_loaded=1

export VOCAPREDICT_PILOT_PORTAL_URL="$url/"
"$python" -m uvicorn backend.pilot:app --host "$host" --port "$port"
