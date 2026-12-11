#!/usr/bin/env bash
# Publica os brutos da coleta como um commit órfão (um só, refeito a cada rodada) em um branch de destino.
# Equivalente ao final do coleta_local.ps1.
# Uso: publicar_bruta.sh DIR_RAW BRANCH_DESTINO
# Variáveis: GITHUB_REPOSITORY e GITHUB_TOKEN (no Actions) ou PUBLISH_URL (teste local, sem autenticação).
set -euo pipefail

RAW="${1:?uso: $0 DIR_RAW BRANCH_DESTINO}"
DEST="${2:?uso: $0 DIR_RAW BRANCH_DESTINO}"

# Nunca publicar em branch de código; só nomes simples.
if [[ ! "$DEST" =~ ^[A-Za-z0-9._/-]+$ ]] || [[ "$DEST" == *..* ]] || [[ "$DEST" == "main" || "$DEST" == "master" ]]; then
  echo "branch de destino inválido: $DEST" >&2
  exit 2
fi

HOJE="$(TZ=America/Sao_Paulo date +%F)"
AT="$(date -u +%Y-%m-%dT%H:%M:%S.%6NZ)"
COMMIT_MAIN="$(git rev-parse HEAD 2>/dev/null || echo desconhecido)"

TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
cp "$RAW"/*.json "$TMP"/
printf '{\n    "data":  "%s",\n    "commitMain":  "%s",\n    "at":  "%s"\n}\n' "$HOJE" "$COMMIT_MAIN" "$AT" > "$TMP/meta.json"

GIT_AUTH=()
if [[ -n "${PUBLISH_URL:-}" ]]; then
  URL="$PUBLISH_URL"
else
  : "${GITHUB_REPOSITORY:?GITHUB_REPOSITORY ausente}" "${GITHUB_TOKEN:?GITHUB_TOKEN ausente}"
  URL="https://github.com/${GITHUB_REPOSITORY}.git"
  BASIC="$(printf 'x-access-token:%s' "$GITHUB_TOKEN" | base64 -w0)"
  echo "::add-mask::$BASIC"
  GIT_AUTH=(-c "http.extraHeader=AUTHORIZATION: basic $BASIC")
fi

cd "$TMP"
git init -q -b "$DEST"
git add -A
git -c user.name='Coleta (GitHub Actions)' -c user.email='noreply@github.com' commit -q -m "Coleta bruta de $HOJE"

ok=0
for espera in 0 2 4 8 16; do
  sleep "$espera"
  if git "${GIT_AUTH[@]}" push -q --force "$URL" "$DEST:$DEST"; then
    ok=1
    break
  fi
  echo "push falhou; nova tentativa" >&2
done
if [[ "$ok" -ne 1 ]]; then
  echo "push para $DEST falhou" >&2
  exit 1
fi
echo "Coleta bruta de $HOJE enviada para $DEST (at=$AT)."
