#!/usr/bin/env bash
# Envia um aviso curto ao ntfy. Sem NTFY_TOPIC definido, não faz nada (e não falha).
# Uso: avisar_ntfy.sh "título" "mensagem" [prioridade: min|low|default|high|urgent] [url para abrir no toque]
# O tópico é secreto: nunca imprimir a URL completa nem o valor de NTFY_TOPIC.
set -uo pipefail

TITULO="${1:?uso: $0 titulo mensagem [prioridade] [url]}"
MSG="${2:-}"
PRIO="${3:-default}"
CLICK="${4:-}"

if [[ -z "${NTFY_TOPIC:-}" ]]; then
  echo "NTFY_TOPIC não configurado: aviso não enviado."
  exit 0
fi

args=(-fsS --max-time 20 -H "Title: $TITULO" -H "Priority: $PRIO" -H "Tags: calendar")
[[ -n "$CLICK" ]] && args+=(-H "Click: $CLICK")
if curl "${args[@]}" -d "$MSG" "https://ntfy.sh/${NTFY_TOPIC}" > /dev/null; then
  echo "Aviso enviado."
else
  echo "Aviso não enviado (ntfy indisponível)." >&2
fi
exit 0
