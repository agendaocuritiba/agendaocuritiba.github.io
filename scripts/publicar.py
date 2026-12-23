#!/usr/bin/env python3
"""Publica o site a partir do branch coleta-bruta, usando só o que está no repositório.

Uso: python3 scripts/publicar.py            (na raiz do clone, com origin/coleta-bruta já buscado)

Cache da coleta anterior: state/events_full.json. Se faltar, estiver ilegível ou for de outra
publicação, é reconstruído a partir de docs/data/events.json (o próprio site no ar).
Não faz commit: quem chama decide. Saída: 0 publicou, 3 nada novo, 1 bloqueado ou erro.
"""
import json, os, subprocess, sys
from datetime import date

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import dedupe

FIRST_RUN = "2026-10-17"
CACHE = "state/events_full.json"
RAW = ("raw_eventoon", "raw_turismo", "raw_extras", "coleta_log")


def ler(p, padrao=None):
    try:
        with open(p, encoding="utf-8") as f:
            return json.load(f)
    except (OSError, ValueError):
        return padrao


def gravar(p, dados):
    with open(p, "w", encoding="utf-8") as f:
        json.dump(dados, f, ensure_ascii=False, indent=1)


def git_show(ref):
    return subprocess.run(["git", "show", ref], check=True, capture_output=True).stdout


def reconstruir(site, frescos):
    """Coleta anterior a partir dos dados publicados. O oid vem do registro novo com o mesmo link."""
    oid_por_url = {o["url"]: o["oid"] for o in frescos}
    prev = []
    for d in site["events"]:
        originais = []
        for fonte, url in d["L"]:
            o = {"oid": oid_por_url.get(url, "site:" + url), "source": fonte, "url": url, "title": d["t"],
                 "start": d["s"], "end": d["e"], "time": d.get("h", ""), "venue": d.get("v", ""),
                 "address": d.get("a", ""), "image": "", "category": d.get("c", ""), "price": d.get("p", ""),
                 "firstSeen": d.get("f", "")}
            if d.get("x"):
                o["tbd"] = d["x"]
            originais.append(o)
        prev.append({"id": d["id"], "title": d["t"], "firstSeen": d.get("f", ""), "start": d["s"], "end": d["e"],
                     "sources": sorted({f for f, _ in d["L"]}), "originals": originais})
    return prev


def main():
    meta = json.loads(git_show("origin/coleta-bruta:meta.json"))
    bruta, run = meta["at"], meta["data"]
    if os.path.exists("state/bruta.txt") and open("state/bruta.txt").read().strip() == bruta:
        print("nada novo")
        return 3
    os.makedirs("work/raw", exist_ok=True)
    os.makedirs("work/out", exist_ok=True)
    for n in RAW:
        with open(f"work/raw/{n}.json", "wb") as f:
            f.write(git_show(f"origin/coleta-bruta:{n}.json"))

    site = ler("docs/data/events.json")
    prev = ler(CACHE)
    ids_site = {d["id"] for d in site["events"]} if site else set()
    if not prev or (ids_site and len(ids_site & {e["id"] for e in prev}) < 0.9 * len(ids_site)):
        if not site:
            print("BLOQUEADO: sem cache e sem site publicado para reconstruir")
            return 1
        frescos = dedupe.load_originals(ler("work/raw/raw_eventoon.json", []), ler("work/raw/raw_turismo.json", []),
                                        ler("work/raw/raw_extras.json", {}), date.fromisoformat(run),
                                        date.fromisoformat(site["meta"]["horizon"]))
        prev = reconstruir(site, frescos)
        print(f"cache reconstruído a partir do site: {len(prev)} eventos")
    gravar("work/raw/prev.json", prev)

    py = sys.executable
    subprocess.run([py, "scripts/dedupe.py", "work/raw/raw_eventoon.json", "work/raw/raw_turismo.json",
                    "work/raw/raw_extras.json", "work/raw/prev.json", run, "work/out"], check=True)
    if subprocess.run([py, "scripts/guard.py", "work/out", "work/raw/prev.json", run]).returncode:
        return 1
    eventos = ler("work/out/events.json")
    if len(eventos) < 100:
        print(f"BLOQUEADO: só {len(eventos)} eventos")
        return 1
    subprocess.run([py, "scripts/build_site.py", "work/out", run, "docs", FIRST_RUN], check=True)
    gravar(CACHE, eventos)
    with open("state/bruta.txt", "w") as f:
        f.write(bruta)
    novos = sum(1 for e in eventos if e["firstSeen"] == run)
    d = date.fromisoformat(run)
    resumo = f"Coleta de {d:%d/%m/%Y}: {len(eventos)} eventos, {novos} novos"
    with open("work/resumo.txt", "w", encoding="utf-8") as f:
        f.write(resumo)
    print(resumo)
    return 0


if __name__ == "__main__":
    sys.exit(main())
