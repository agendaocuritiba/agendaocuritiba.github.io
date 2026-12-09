#!/usr/bin/env python3
"""Gera os dados e as páginas do site público a partir de out/events.json.
Uso: python3 build_site.py OUT_DIR RUN_DATE SITE_DIR [FIRST_RUN]

Grava em SITE_DIR: data/events.json, e/<id>.html (uma página por evento, com
tags de prévia para WhatsApp e redes) e sitemap.xml.
"""
import json, sys, os, re, shutil, html
from datetime import date, datetime, timedelta, timezone
from urllib.parse import quote, urlencode

SITE_URL = "https://agendaocuritiba.github.io/"
ISSUES_URL = "https://github.com/agendaocuritiba/agendaocuritiba.github.io/issues"
PUBLISHERS = {"Prefeitura de Curitiba", "Evento ON", "Teatro Guaíra"}


SMALL = {"a","o","as","os","e","de","da","do","das","dos","em","no","na","com","para","por","ao","um","uma"}


ACRONYMS = {"MPB","DJ","DJS","UK","EUA","USA","TV","CWB","PR","SP","RJ","FAP","MON","UFPR","PUC","PUCPR","FIEP","SESI","SESC","EDM","XV","XVI","IX","II","III","IV","VI","VII","VIII","X","K-POP"}

DOW = ["seg", "ter", "qua", "qui", "sex", "sáb", "dom"]
MON = ["jan", "fev", "mar", "abr", "mai", "jun", "jul", "ago", "set", "out", "nov", "dez"]


def fix_caps(t):
    letters = [c for c in t if c.isalpha()]
    if not letters or sum(c.isupper() for c in letters) / len(letters) < 0.7:
        return t
    out = []
    for i, w in enumerate(t.split(" ")):
        lw = w.lower()
        if i and lw in SMALL:
            out.append(lw)
        elif w.strip("()[]:,.!?\"'").upper() in ACRONYMS:
            out.append(w)  # siglas curtas (MPB, DJ, UK)
        else:
            out.append(lw[:1].upper() + lw[1:])
    return " ".join(out)


FREE = re.compile(r"gratuit|entrada (franca|livre)|gr[aá]tis", re.I)
# "gratuito para crianças até 5 anos", "meia-entrada": gratuidade parcial não faz o evento gratuito
PARTIAL = re.compile(r"(gratuit[oa]s?|gr[aá]tis)\s+(para|p/|at[eé])\b|crian[cç]as?\b.{0,40}(gratuit|gr[aá]tis)|(gratuit|gr[aá]tis).{0,40}crian[cç]a|\bat[eé] \d+ anos", re.I)
PAID = re.compile(r"R\$\s*0*[1-9]|a partir de|\bmeia\b|\blotes?\b|\bpago\b|\bvalor(es)?\b", re.I)
# Sites que só vendem ingresso: anúncio ali é pago, salvo se o próprio título disser que é gratuito
SELLERS = {"Disk Ingressos", "Blueticket", "Bilheteria Digital", "Ticketmaster", "Ingresse", "Fever", "Ingresso.com", "Shotgun"}
SELLER_SITES = re.compile(r"ticketmaster|eventim|diskingressos|blueticket|bilheteriadigital|ingresse|feverup|ingresso\.com|shotgun|uhuu|ingressorapido|tickets?\b|bilheteria", re.I)


def load_paid():
    """state/pagos.json: {id: motivo} de eventos que as fontes marcam como gratuitos por engano."""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "state", "pagos.json")
    return json.load(open(p)) if os.path.exists(p) else {}


PAID_IDS = load_paid()


def load_tbd():
    """state/sem_data.json: {id: motivo} de eventos cuja fonte dá um dia que não é o real (só o mês é conhecido)."""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "state", "sem_data.json")
    return json.load(open(p)) if os.path.exists(p) else {}


TBD_IDS = load_tbd()


def load_titles():
    """state/titulos.json: {id: nome real} de eventos cujo título na fonte é só o dia/horário da sessão."""
    p = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "state", "titulos.json")
    return json.load(open(p)) if os.path.exists(p) else {}


TITLE_IDS = load_titles()
MONTHS = ["janeiro", "fevereiro", "março", "abril", "maio", "junho", "julho", "agosto", "setembro", "outubro", "novembro", "dezembro"]


def month_name(ym):
    y, m = ym.split("-")[:2]
    return f"{MONTHS[int(m) - 1]} de {y}"


def is_free(e, pt):
    """Gratuito só com afirmação explícita e nenhum sinal de cobrança.

    O preço lido na página do evento (state/prices.json) manda; sem ele, valem o campo
    "Ingresso" do guia da Prefeitura e o título, mas um vendedor de ingressos entre as fontes,
    ou um link de compra no guia, desmente o "Gratuito"."""
    if e["id"] in PAID_IDS:
        return False
    ok = lambda t: bool(FREE.search(t)) and not PARTIAL.search(t) and not PAID.search(t)
    if pt:
        return ok(pt)
    prices = [e.get("price", "")] + [o.get("price", "") for o in e["originals"]]
    if any(PAID.search(t) for t in prices):
        return False
    if ok(e["title"]):
        return True
    if {o["source"] for o in e["originals"]} & SELLERS:
        return False
    if any(SELLER_SITES.search(o.get("site", "")) for o in e["originals"]):
        return False
    return any(ok(t) for t in prices)


def slim(e):
    links, seen = [], set()
    for o in sorted(e["originals"], key=lambda o: o["start"]):
        if o["source"] in seen or not o.get("url"):
            continue
        seen.add(o["source"]); links.append([o["source"], o["url"]])
    d = {"id": e["id"], "t": TITLE_IDS.get(e["id"]) or fix_caps(e["title"]), "c": e["category"], "s": e["start"], "e": e["end"],
         "h": e.get("time", ""), "v": (e.get("venue") or "").strip().rstrip("."), "f": e.get("firstSeen", ""), "L": links}
    tbd = e.get("tbd") or (e["start"][:7] if e["id"] in TBD_IDS else "")
    if tbd:
        # Data a definir: um card só, no primeiro dia (o dia 1 do mês, ou hoje se o mês já começou)
        d["e"] = d["s"]; d["x"] = tbd
    elif e.get("dates") and len(e["dates"]) > 1:
        d["d"] = e["dates"]
    if e.get("address"):
        d["a"] = e["address"]
    pt = (e.get("price_text") or "").strip()
    if pt and not re.fullmatch(r"(?i)pago|consulte|-", pt):
        d["p"] = pt
    if e.get("free") or is_free(e, pt):
        d["g"] = 1
    if e.get("summary"):
        d["r"] = e["summary"]
    return d


# --- Páginas por evento -----------------------------------------------------

def short(iso):
    d = date.fromisoformat(iso)
    return f"{d.day} {MON[d.month - 1]}"


def when_day(iso):
    return f"{DOW[date.fromisoformat(iso).weekday()]}, {short(iso)}"


def when_text(d, run):
    """Texto de data para a prévia: 'sáb, 25 out', '25 out a 2 nov', 'até 2 nov', 'data a definir (maio de 2027)'."""
    if d.get("x"):
        return f"data a definir ({month_name(d['x'])})"
    if d.get("d"):
        nxt = [x for x in d["d"] if x >= run]
        if len(nxt) > 1:
            return f"{len(nxt)} datas, de {short(nxt[0])} a {short(nxt[-1])}"
    if d["s"] != d["e"]:
        return f"até {short(d['e'])}" if d["s"] <= run else f"{short(d['s'])} a {short(d['e'])}"
    day = date.fromisoformat(d["s"])
    return f"{DOW[day.weekday()]}, {short(d['s'])}"


def clip(s, n):
    s = re.sub(r"\s+", " ", s).strip()
    return s if len(s) <= n else s[: n - 1].rsplit(" ", 1)[0].rstrip(",;:.") + "…"


def next_date(d, run):
    nxt = [x for x in d.get("d") or [] if x >= run]
    return nxt[0] if nxt else max(d["s"], run)


def cal_times(d, run, day=None):
    """Início e fim (2h) no horário de Curitiba, ou None quando não há horário. Sem `day`, a próxima data."""
    day = day or next_date(d, run)
    m = re.match(r"(\d{1,2})h(\d{2})?", d.get("h") or "")
    if not m or int(m.group(1)) > 23:
        return day, None, None
    st = datetime.fromisoformat(day) + timedelta(hours=int(m.group(1)), minutes=int(m.group(2) or 0))
    return day, st, st + timedelta(hours=2)


def future_dates(d, run):
    """Datas futuras de um evento com lista de dias (vazio para os demais)."""
    return [x for x in d.get("d") or [] if x >= run]


BYDAY = ["MO", "TU", "WE", "TH", "FR", "SA", "SU"]


def rrule(ds):
    """RRULE exata para a lista de datas, quando ela é diária ou semanal sem falhas; senão None."""
    dd = [date.fromisoformat(x) for x in ds]
    if all((b - a).days == 1 for a, b in zip(dd, dd[1:])):
        return f"FREQ=DAILY;COUNT={len(dd)}"
    wd = sorted({x.weekday() for x in dd})
    full = [dd[0] + timedelta(days=i) for i in range((dd[-1] - dd[0]).days + 1)]
    if [x for x in full if x.weekday() in wd] == dd:
        return f"FREQ=WEEKLY;BYDAY={','.join(BYDAY[i] for i in wd)};COUNT={len(dd)}"
    return None


def ics(d, run, day=None, series=False):
    """Arquivo .ics: a próxima data (padrão), uma data específica (`day`) ou todas as datas futuras (`series`).
    Na série, uma regra de repetição quando as datas seguem um padrão; senão, um evento por data."""
    esc = lambda s: re.sub(r"([\\,;])", r"\\\1", str(s or "")).replace("\n", "\\n")
    url = f"{SITE_URL}e/{d['id']}.html"
    # Data fixa (a primeira vez que o evento apareceu) nos arquivos de data e da série, para não mudarem todo dia
    stamp = (d.get("f") or run).replace("-", "") if (day or series) else run.replace("-", "")
    ds = future_dates(d, run) if series else [day or next_date(d, run)]
    rule = rrule(ds) if series else None
    if rule:
        ds = ds[:1]
    lines = ["BEGIN:VCALENDAR", "VERSION:2.0", "PRODID:-//Agendao Curitiba//PT", "CALSCALE:GREGORIAN", "METHOD:PUBLISH"]
    for x in ds:
        _, st, en = cal_times(d, run, x)
        uid = d["id"] + ("-todas" if rule else f"-{x}" if (day or series) else "")
        lines += ["BEGIN:VEVENT", f"UID:{uid}@agendao-curitiba", f"DTSTAMP:{stamp}T090000Z"]
        if st:
            lines += [f"DTSTART;TZID=America/Sao_Paulo:{st:%Y%m%dT%H%M%S}", f"DTEND;TZID=America/Sao_Paulo:{en:%Y%m%dT%H%M%S}"]
        else:
            nd = date.fromisoformat(x) + timedelta(days=1)
            lines += [f"DTSTART;VALUE=DATE:{x.replace('-', '')}", f"DTEND;VALUE=DATE:{nd:%Y%m%d}"]
        if rule:
            lines.append("RRULE:" + rule)
        lines += ["SUMMARY:" + esc(d["t"]), "LOCATION:" + esc(", ".join(x for x in [d["v"], d.get("a"), "Curitiba - PR"] if x)),
                  "DESCRIPTION:" + esc(((d.get("r") or "") + "\n\n" + url).strip()), "URL:" + url, "END:VEVENT"]
    lines.append("END:VCALENDAR")
    return "\r\n".join(lines) + "\r\n"


def ics_name(d, day=None, series=False):
    return f"{d['id']}-todas.ics" if series else f"{d['id']}-{day.replace('-', '')}.ics" if day else f"{d['id']}.ics"


def cal_links(d, run, series=False):
    """Links da próxima data ou, com `series`, de todas as datas futuras (Google com regra de repetição quando
    as datas seguem um padrão; Apple e Outlook pelo .ics da série, porque o Outlook na web não repete)."""
    day, st, en = cal_times(d, run)
    loc = ", ".join(x for x in [d["v"], d.get("a"), "Curitiba - PR"] if x)
    details = ((d.get("r") or "") + "\n\n" + f"{SITE_URL}e/{d['id']}.html").strip()
    if st:
        gd, os_, oe, allday = f"{st:%Y%m%dT%H%M%S}/{en:%Y%m%dT%H%M%S}", f"{st:%Y-%m-%dT%H:%M:%S}", f"{en:%Y-%m-%dT%H:%M:%S}", "false"
    else:
        nd = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
        gd, os_, oe, allday = day.replace("-", "") + "/" + nd.replace("-", ""), day, nd, "true"
    gq = {"action": "TEMPLATE", "text": d["t"], "details": details, "location": loc, "ctz": "America/Sao_Paulo", "dates": gd}
    if series:
        rule = rrule(future_dates(d, run))
        out = [("Google Agenda", "https://calendar.google.com/calendar/render?" + urlencode({**gq, "recur": "RRULE:" + rule}))] if rule else []
        return out + [("Apple / iPhone", ics_name(d, series=True)), ("Outlook (arquivo .ics)", ics_name(d, series=True))]
    o = urlencode({"path": "/calendar/action/compose", "rru": "addevent", "subject": d["t"], "body": details, "location": loc,
                   "startdt": os_, "enddt": oe, "allday": allday})
    return [("Google Agenda", "https://calendar.google.com/calendar/render?" + urlencode(gq)), ("Apple / iPhone", ics_name(d)),
            ("Outlook", "https://outlook.live.com/calendar/0/deeplink/compose?" + o)]


def event_page(d, img, run):
    esc = lambda s: html.escape(str(s or ""), quote=True)
    url = f"{SITE_URL}e/{d['id']}.html"
    when = when_text(d, run)
    hour = d["h"] if re.search(r"\d", d.get("h") or "") else ""
    line = " · ".join(x for x in [when, hour, d["v"]] if x)
    desc = clip(f"{line}. {d['r']}" if d.get("r") else f"{line}. {d['c']} em Curitiba.", 200)
    image = img if img and img.startswith("https://") else SITE_URL + "og.png"
    # Sites que vendem o ingresso têm prioridade; sem eles, os divulgadores.
    pubs = [l for l in d["L"] if l[0] not in PUBLISHERS] or d["L"]
    links = "\n".join(f'      <a class="go" href="{esc(u)}" target="_blank" rel="noopener">{esc(s)}</a>' for s, u in pubs)
    maps = ""
    if d["v"] and not re.match(r"(?i)^local a definir$", d["v"]):
        q = ", ".join(x for x in [d["v"], d.get("a"), "Curitiba PR"] if x)
        maps = f' · <a href="https://www.google.com/maps/search/?api=1&amp;query={esc(quote(q))}" target="_blank" rel="noopener">ver no mapa</a>'
    calrow = lambda ls: "\n".join(f'      <a class="ca" href="{esc(u)}"' + ('' if u.endswith('.ics') else ' target="_blank" rel="noopener"') + f'>{esc(n)}</a>' for n, u in ls)
    cal = '    <div class="acts">\n' + calrow(cal_links(d, run)) + "\n    </div>"
    # Eventos com várias datas: a próxima data ou a série inteira
    fut = future_dates(d, run)
    if len(fut) > 1:
        cal = (f'    <p class="sub">Só a próxima data ({esc(when_day(fut[0]))})</p>\n' + cal + f'\n    <p class="sub">Todas as {len(fut)} datas</p>\n'
               '    <div class="acts">\n' + calrow(cal_links(d, run, series=True)) + "\n    </div>")
    dates = ""
    if d.get("d"):
        nxt = [x for x in d["d"] if x >= run]
        if len(nxt) > 1:
            dates = '<p class="dates">Datas: ' + esc(", ".join(short(x) for x in nxt)) + "</p>"
    ld = {"@context": "https://schema.org", "@type": "Event", "name": d["t"], "startDate": d["s"], "endDate": d["e"],
          "url": url, "eventAttendanceMode": "https://schema.org/OfflineEventAttendanceMode",
          "location": {"@type": "Place", "name": d["v"] or "Curitiba",
                       "address": {"@type": "PostalAddress", "streetAddress": d.get("a", ""), "addressLocality": "Curitiba",
                                   "addressRegion": "PR", "addressCountry": "BR"}}}
    if d.get("r"):
        ld["description"] = d["r"]
    if img and img.startswith("https://"):
        ld["image"] = [img]
    if d.get("g"):
        ld["isAccessibleForFree"] = True
    ld_json = json.dumps(ld, ensure_ascii=False).replace("</", "<\\/")
    title = esc(d["t"])
    return f"""<!doctype html>
<html lang="pt-BR">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{title} · Agendão Curitiba</title>
<meta name="description" content="{esc(desc)}">
<link rel="canonical" href="{url}">
<meta property="og:type" content="website">
<meta property="og:locale" content="pt_BR">
<meta property="og:site_name" content="Agendão Curitiba">
<meta property="og:title" content="{title}">
<meta property="og:description" content="{esc(desc)}">
<meta property="og:url" content="{url}">
<meta property="og:image" content="{esc(image)}">
<meta name="twitter:card" content="summary_large_image">
<meta name="theme-color" content="#5b3fb5">
<link rel="icon" href="../favicon-32.png?v=2" type="image/png" sizes="32x32">
<link rel="icon" href="../icon-192.png?v=2" type="image/png" sizes="192x192">
<link rel="apple-touch-icon" href="../apple-touch-icon.png?v=2">
<link rel="stylesheet" href="../evento.css">
<script type="application/ld+json">{ld_json}</script>
</head>
<body>
<main class="wrap">
  <p class="home"><a href="../"><span class="logo" aria-hidden="true"></span><span>Agendão <span>Curitiba</span></span></a></p>
  <article class="ev">
    <p class="cat">{esc(d['c'])}{' · <b>Gratuito</b>' if d.get('g') else ''}{' · <b class="tbd">Data a definir</b>' if d.get('x') else ''}</p>
    <h1>{title}</h1>
    <p class="meta"><b>{esc(when[:1].upper() + when[1:])}</b>{' · ' + esc(hour) if hour else ''}</p>
    <p class="meta">{esc(d['v'] or 'Local a definir')}{(' · ' + esc(d['a'])) if d.get('a') else ''}{maps}</p>
    {'<p class="meta">Ingresso: ' + esc(d['p']) + '</p>' if d.get('p') else ''}
    {dates}
    {'<p class="desc">' + esc(d['r']) + '</p>' if d.get('r') else ''}
    <p class="lbl">Mais informações e ingressos</p>
    <div class="acts">
{links}
    </div>
    <p class="lbl">Adicionar à agenda</p>
{cal}
    <p class="back"><a href="../#{esc(d['id'])}">Ver na agenda completa</a></p>
  </article>
  <footer>
    <p>Datas, horários e preços podem mudar: confira sempre a página oficial antes de sair de casa. O Agendão Curitiba é um agregador independente, sem ligação com os sites citados. Encontrou um erro? Abra um aviso na <a href="{ISSUES_URL}" rel="noopener">página de issues do projeto</a>.</p>
  </footer>
</main>
</body>
</html>
"""


def sitemap(run, ids):
    rows = [f"  <url><loc>{SITE_URL}</loc><lastmod>{run}</lastmod><changefreq>daily</changefreq></url>"]
    rows += [f"  <url><loc>{SITE_URL}e/{i}.html</loc><lastmod>{run}</lastmod></url>" for i in ids]
    return '<?xml version="1.0" encoding="UTF-8"?>\n<urlset xmlns="http://www.sitemaps.org/schemas/sitemap/0.9">\n' + "\n".join(rows) + "\n</urlset>\n"


def main():
    out, run, site = sys.argv[1:4]
    first_run = sys.argv[4] if len(sys.argv) > 4 else ""
    events = [e for e in json.load(open(f"{out}/events.json")) if e["end"] >= run]
    # Resumos e preços guardados por id de evento em state/ (escritos pela coleta diária só para eventos novos)
    state = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "state")
    for name, field in (("summaries", "summary"), ("prices", "price_text")):
        for sp in (f"{out}/{name}.json", f"{state}/{name}.json"):
            if os.path.exists(sp):
                sm = json.load(open(sp))
                for e in events:
                    if not e.get(field) and sm.get(e["id"]):
                        e[field] = sm[e["id"]]
    if os.path.exists(f"{out}/stats.json"):
        horizon = json.load(open(f"{out}/stats.json"))["horizon"]
    else:  # sem stats.json (publicação a partir do dashboard): hoje + 6 meses, como no dedupe.py
        t = date.fromisoformat(run)
        y, m = t.year + (t.month + 5) // 12, (t.month + 5) % 12 + 1
        horizon = date(y, m, min(t.day, 28 if m == 2 else 30 if m in (4, 6, 9, 11) else 31)).isoformat()
    os.makedirs(f"{site}/data", exist_ok=True)
    slims = [slim(e) for e in events]
    built = datetime.now(timezone.utc).isoformat(timespec="seconds")  # momento exato da geração (tooltip secreto)
    # "published": quando o site passou a mostrar esta coleta (é a "Última atualização" exibida).
    # Gerar o site de novo com a mesma coleta (ajuste de código) não muda a data; se a coleta falhar,
    # a rotina não publica nada e o valor anterior continua no ar.
    published = built
    try:
        prev = json.load(open(f"{site}/data/events.json")).get("meta", {})
        if prev.get("updated") == run:
            published = prev.get("published") or prev.get("built") or built
    except (OSError, ValueError):
        pass
    data = {"meta": {"updated": run, "built": built, "published": published, "horizon": horizon,
                     "firstRun": first_run, "siteUrl": SITE_URL},
            "events": slims}
    json.dump(data, open(f"{site}/data/events.json", "w"), ensure_ascii=False, separators=(",", ":"))
    # Páginas de evento: recria a pasta para apagar as de eventos que já passaram
    shutil.rmtree(f"{site}/e", ignore_errors=True)
    os.makedirs(f"{site}/e")
    for e, d in zip(events, slims):
        with open(f"{site}/e/{d['id']}.html", "w") as f:
            f.write(event_page(d, e.get("image"), run))
        with open(f"{site}/e/{d['id']}.ics", "w", newline="") as f:
            f.write(ics(d, run))
        # Várias datas: um .ics por data (o card de cada dia oferece só aquela data) e um da série inteira
        fut = future_dates(d, run)
        if len(fut) > 1:
            for x in fut:
                with open(f"{site}/e/{ics_name(d, x)}", "w", newline="") as f:
                    f.write(ics(d, run, day=x))
            with open(f"{site}/e/{ics_name(d, series=True)}", "w", newline="") as f:
                f.write(ics(d, run, series=True))
    with open(f"{site}/sitemap.xml", "w") as f:
        f.write(sitemap(run, [d["id"] for d in slims]))
    print(len(events), "eventos;", os.path.getsize(f"{site}/data/events.json"), "bytes;", len(slims), "páginas")


if __name__ == "__main__":
    main()
