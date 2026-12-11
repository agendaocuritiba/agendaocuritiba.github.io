"""Avalia o coleta_log.json de uma coleta e decide se ela pode ser publicada.

Uso: python scripts/coleta/avaliar_coleta.py DIR_RAW

Regras (as mesmas do aviso do coleta_local.ps1, mais uma trava de publicação):
- "sites ruins" = sites com erro ou vazios, exceto o ic (Ingresso.com costuma vir vazio) e o tm
  (Ticketmaster bloqueia o IP do GitHub).
- Não publica (sai com código 1) se o log não existe, se o Evento ON e o guia da Prefeitura vieram
  os dois vazios, ou se mais de MAX_RUINS sites ficaram ruins. Assim uma coleta bloqueada não
  sobrescreve o coleta-bruta bom da noite anterior.
Saídas: lista de sites ruins em $GITHUB_OUTPUT (ruins=...) e uma tabela em $GITHUB_STEP_SUMMARY.
"""
import json, os, sys

MAX_RUINS = 4
# ic: Ingresso.com costuma vir vazio. tm: Ticketmaster bloqueia o IP do GitHub (403); decisão de 11/12/2026:
# aceitar a perda na nuvem (cerca de 7 eventos, 2,5%). Se um dia voltar a funcionar, tirar daqui.
IGNORADOS = {"ic", "tm"}
ESSENCIAIS = ("eventoon", "guia")


def saida(chave, valor):
    arq = os.environ.get("GITHUB_OUTPUT")
    if arq:
        with open(arq, "a", encoding="utf-8") as f:
            f.write("%s=%s\n" % (chave, valor))


def resumo(texto):
    arq = os.environ.get("GITHUB_STEP_SUMMARY")
    if arq:
        with open(arq, "a", encoding="utf-8") as f:
            f.write(texto + "\n")
    print(texto)


def main():
    raw = sys.argv[1]
    caminho = os.path.join(raw, "coleta_log.json")
    if not os.path.exists(caminho):
        resumo("**Coleta sem coleta_log.json: nada a publicar.**")
        saida("ruins", "coleta_log.json ausente")
        return 1
    log = json.load(open(caminho, encoding="utf-8"))
    sites = log.get("sites", {})
    linhas = ["| Site | Itens | Tempo (s) | Erro |", "|---|---|---|---|"]
    ruins = []
    for chave, v in sites.items():
        linhas.append("| %s | %s | %s | %s |" % (chave, v.get("n"), v.get("secs"), v.get("error") or ""))
        if chave not in IGNORADOS and (v.get("error") or not v.get("n")):
            ruins.append(chave)
    resumo("\n".join(linhas))
    saida("ruins", ", ".join(ruins))
    essenciais_vazios = all(not sites.get(k, {}).get("n") for k in ESSENCIAIS)
    if essenciais_vazios:
        resumo("\n**Evento ON e guia da Prefeitura vieram vazios: coleta não será publicada.**")
        return 1
    if len(ruins) > MAX_RUINS:
        resumo("\n**%d sites ruins (limite %d): coleta não será publicada.**" % (len(ruins), MAX_RUINS))
        return 1
    if ruins:
        resumo("\nSites com falha ou vazios: %s. Os dados serão enviados mesmo assim." % ", ".join(ruins))
    return 0


if __name__ == "__main__":
    sys.exit(main())
