"""Diagnóstico temporário do Ticketmaster: mostra o que a página devolve em cada variante.

Uso: python scripts/diagnostico/diag_tm.py
Só lê a página inicial; não grava nada. Remover antes de integrar ao main.
"""
import json, re, sys, time
from playwright.sync_api import sync_playwright

URL = "https://www.ticketmaster.com.br/"
UA_WIN = ("Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
          "(KHTML, like Gecko) Chrome/141.0.0.0 Safari/537.36")
MARCAS = ["access denied", "reference #", "captcha", "unusual", "robot", "blocked", "forbidden",
          "pardon", "verify you are", "akamai", "cloudflare", "just a moment", "403", "bloque"]

VARIANTES = [
    ("A: igual a coleta (UA Windows, janela)", dict(headless=False), dict(user_agent=UA_WIN), 20000),
    ("B: espera maior (45 s de rede ociosa)", dict(headless=False), dict(user_agent=UA_WIN), 45000),
    ("C: sem UA forçado (UA real do Chromium)", dict(headless=False), dict(), 20000),
    ("D: modo sem janela", dict(headless=True), dict(user_agent=UA_WIN), 20000),
]


def rodar(rotulo, launch, ctx_extra, espera):
    print("\n=== %s" % rotulo, flush=True)
    t0 = time.time()
    with sync_playwright() as p:
        br = p.chromium.launch(args=["--disable-blink-features=AutomationControlled"], **launch)
        ctx = br.new_context(locale="pt-BR", timezone_id="America/Sao_Paulo",
                             viewport={"width": 1366, "height": 900}, **ctx_extra)
        page = ctx.new_page()
        respostas = []
        page.on("response", lambda r: respostas.append((r.status, r.url)) if r.url.startswith(URL) else None)
        try:
            resp = page.goto(URL, wait_until="domcontentloaded", timeout=90000)
            print("status:", resp.status if resp else None, "| url final:", page.url)
            if resp:
                h = {k.lower(): v for k, v in resp.headers.items()}
                print("cabecalhos:", {k: h[k][:80] for k in ("server", "x-cache", "x-akamai-transformed", "cf-ray", "via", "content-type") if k in h})
                print("cookies (nomes):", sorted({c["name"] for c in ctx.cookies()})[:12])
            try:
                page.wait_for_load_state("networkidle", timeout=espera)
            except Exception:
                print("(rede nunca ficou ociosa no tempo)")
            titulo = page.title()
            corpo = re.sub(r"\s+", " ", page.evaluate("document.body ? document.body.innerText : ''"))[:260]
            n_event = page.evaluate("document.querySelectorAll('a[href*=\"/event/\"]').length")
            n_page = page.evaluate("document.querySelectorAll('a[href*=\"/page/\"]').length")
            n_a = page.evaluate("document.querySelectorAll('a').length")
            html = page.content()
            print("titulo:", titulo)
            print("links: /event/=%s /page/=%s total=%s | html=%d B" % (n_event, n_page, n_a, len(html)))
            print("texto:", corpo)
            achadas = [m for m in MARCAS if m in (titulo + " " + corpo + " " + html[:4000]).lower()]
            print("marcas de bloqueio:", achadas or "nenhuma")
        except Exception as e:
            print("ERRO:", type(e).__name__, str(e)[:300])
        finally:
            br.close()
    print("tempo: %.0fs" % (time.time() - t0), flush=True)


if __name__ == "__main__":
    for v in VARIANTES:
        rodar(*v)
