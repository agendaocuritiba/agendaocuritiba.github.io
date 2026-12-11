"""Segunda tentativa (5h30): decide se a coleta já publicada hoje está completa.

Uso: python scripts/coleta/verificar_anterior.py BRANCH_DESTINO
Lê meta.json e coleta_log.json do branch pela API do GitHub (sem cache) e escreve em $GITHUB_OUTPUT:
  pular=true            a coleta de hoje já está completa (nenhum site ruim): não precisa repetir
  pular=false           não há coleta de hoje, ou ela teve sites ruins: repetir (outro IP do GitHub pode funcionar)
  total_anterior=N      itens da coleta de hoje já publicada (vazio se não houver)
Variáveis: GITHUB_REPOSITORY, GITHUB_TOKEN.
"""
import base64, json, os, sys, urllib.error, urllib.request
from datetime import datetime
from zoneinfo import ZoneInfo

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from avaliar_coleta import ruins_de, total_de, saida, resumo


def buscar(repo, ref, caminho, token):
    url = "https://api.github.com/repos/%s/contents/%s?ref=%s" % (repo, caminho, ref)
    req = urllib.request.Request(url, headers={"Authorization": "Bearer " + token,
                                               "Accept": "application/vnd.github+json",
                                               "User-Agent": "coleta-agendao"})
    try:
        with urllib.request.urlopen(req, timeout=30) as r:
            return json.loads(base64.b64decode(json.load(r)["content"]).decode("utf-8-sig"))
    except urllib.error.HTTPError as e:
        if e.code == 404:
            return None
        raise


def decidir(meta, log, hoje):
    """Devolve (pular, total_anterior). Função pura, para teste."""
    if not meta or not log or meta.get("data") != hoje:
        return False, ""
    total = total_de(log)
    return (not ruins_de(log)), total


def main():
    dest = sys.argv[1]
    repo, token = os.environ["GITHUB_REPOSITORY"], os.environ["GITHUB_TOKEN"]
    hoje = datetime.now(ZoneInfo("America/Sao_Paulo")).strftime("%Y-%m-%d")
    meta = buscar(repo, dest, "meta.json", token)
    log = buscar(repo, dest, "coleta_log.json", token)
    pular, total = decidir(meta, log, hoje)
    saida("pular", "true" if pular else "false")
    saida("total_anterior", total)
    if pular:
        resumo("A coleta de hoje (%s) já está completa em %s: nada a repetir." % (hoje, dest))
    elif total == "":
        resumo("Não há coleta de hoje (%s) em %s: coletando." % (hoje, dest))
    else:
        resumo("A coleta de hoje em %s tem sites ruins (%s itens): tentando de novo." % (dest, total))
    return 0


if __name__ == "__main__":
    sys.exit(main())
