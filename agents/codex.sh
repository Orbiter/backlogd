#!/usr/bin/env bash
set -u
set -o pipefail

host="localhost"
port="11434"
model="gpt-5.4"
reasoning_effort="medium"

usage() {
  cat <<USAGE
Usage: codex.sh [options] <prompt>
Options:
  -m <model>      model name passed to codex (default: $model)
  -h <host>       backend host for OPENAI_BASE_URL (default: $host)
  -p <port>       backend port for OPENAI_BASE_URL (default: $port)
  --help          show help and exit
USAGE
}

if ! command -v codex >/dev/null 2>&1; then
  echo "codex is required" >&2
  exit 1
fi

if [ $# -eq 0 ]; then
  usage >&2
  exit 1
fi

while [ $# -gt 0 ]; do
  case "$1" in
    --help)
      usage
      exit 0
      ;;
    -m)
      shift
      [ $# -gt 0 ] || { usage >&2; exit 1; }
      model="$1"
      shift
      ;;
    -h)
      shift
      [ $# -gt 0 ] || { usage >&2; exit 1; }
      host="$1"
      shift
      ;;
    -p)
      shift
      [ $# -gt 0 ] || { usage >&2; exit 1; }
      port="$1"
      shift
      ;;
    --)
      shift
      break
      ;;
    -*)
      usage >&2
      exit 1
      ;;
    *)
      break
      ;;
  esac
done

if [ $# -eq 0 ]; then
  usage >&2
  exit 1
fi

prompt="$*"
base_url="$host"
case "$base_url" in
  http://*|https://*)
    if [ "$port" != "" ] && ! printf '%s' "$base_url" | grep -Eq ':[0-9]+(/|$)'; then
      base_url="${base_url%/}:$port/v1"
    fi
    ;;
  *)
    base_url="http://$host:$port/v1"
    ;;
esac

OPENAI_BASE_URL="$base_url" codex exec --model "$model" --reasoning-effort "$reasoning_effort" "$prompt"
