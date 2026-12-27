#!/usr/bin/env python3
"""Aggiorna i dati dell'Atlante dei Governi Europei.

Uso:  python3 aggiorna.py CARTELLA               scarica, aggiorna dati/*.json, scrive rapporto.md
      python3 aggiorna.py CARTELLA --verifica    controlla la coerenza dei file; avvisa di frasi oltre 30 parole e di frasi sui sondaggi non più vere (gli avvisi non sono errori)
      python3 aggiorna.py CARTELLA --conferma IT,BE   registra come gestite le segnalazioni politiche dei paesi
      python3 aggiorna.py CARTELLA --conferma-fonti   registra come gestite le tabelle annuali cambiate
      python3 aggiorna.py CARTELLA --solo storico     ripete uno o più passi (storico, congiuntura, wikipedia, fonti...), utile se una fonte non rispondeva
      --accetta IT.t.tot,FR.s.bal   applica anche salti oltre soglia, dopo un controllo a mano
CARTELLA contiene dati/ e aggiorna/. Solo libreria standard e curl.
dati/vita.json (tenore di vita, prezzi, carrello) è scritto da passo_vita: indice e testi della sezione Confronto li calcola la pagina.
dati/serie.json (dal 2015) e dati/regioni.json (NUTS 2) sono scritti da passo_serie e passo_regioni per la vista Analisi; dati/mappa_regioni.json contiene solo i confini.
dati/congiuntura.json (inflazione, PIL trimestrale, rendimenti a 10 anni) è scritto da passo_congiuntura; dati/storico.json (medie mensili dei sondaggi dall'ultimo voto) da passo_storico, che calcola anche i valori attuali delle schede (s e pollNote).
dati/casa.json (vista Casa e giovani): affitti nelle capitali, prezzi e canoni reali, età di uscita da casa, lavoro e alloggio dei giovani, da passo_casa. La quota dell'affitto usa gli stipendi di vita.json.
dati/consiglio.json (vista Consiglio UE): pesi di voto da passo_consiglio; scenari, gruppi di paesi e voti reali sono scritti a mano.
stato.json -> paesi.K.wiki: pagina di Wikipedia, sezione e colonne da cui passo_storico legge i sondaggi; dopo un'elezione vanno aggiornati ultimo_voto e la pagina.
stato.json -> paesi.K.sondaggi_extra: sondaggi verificati che Wikipedia non riporta (Islanda, Malta); paesi.BE.regioni: tabelle regionali del Belgio.
stato.json -> prove: ogni frase sui sondaggi ha una prova (chi è primo, tra quali valori sta un partito); se smette di essere vera, rapporto e --verifica lo dicono.
Regola: i numeri si aggiornano da soli; nomi, governi, elezioni e testi vengono solo segnalati.
"""
import sys, os, re, json, csv, io, html, time, datetime, subprocess, hashlib, urllib.parse
from concurrent.futures import ThreadPoolExecutor

UA = "Mozilla/5.0 (compatible; research)"
MESI = "gen feb mar apr mag giu lug ago set ott nov dic".split()
MESI_L = "gennaio febbraio marzo aprile maggio giugno luglio agosto settembre ottobre novembre dicembre".split()
EN = "January February March April May June July August September October November December".split()
GEO = {"UE": "EU27_2020", "GR": "EL"}
EN_NOME = dict(IT="Italy", DE="Germany", FR="France", ES="Spain", PT="Portugal", UK="United Kingdom", IE="Ireland", BE="Belgium", NL="Netherlands", LU="Luxembourg", AT="Austria", CH="Switzerland", NO="Norway", IS="Iceland", SE="Sweden", DK="Denmark", FI="Finland", EE="Estonia", LV="Latvia", LT="Lithuania", PL="Poland", CZ="Czech Republic", SK="Slovakia", HU="Hungary", SI="Slovenia", HR="Croatia", GR="Greece", CY="Cyprus", MT="Malta", RO="Romania", BG="Bulgaria")
PAESI = list(EN_NOME)
EXTRA = {"UK", "CH", "NO", "IS"}
SOGLIA = {"tot": 3, "ind": 2, "dir": 2.5, "ssc": 2, "wedge": 4, "sp": 2.5, "pen": 1.5, "hea": 1.5, "edu": 1, "eco": 3, "int": 1, "bal": 4, "debt": 9, "debtQ": 9, "t24": 4, "emp": 2.5, "fem": 3, "une": 1.5, "yth": 5, "s": 5}
FONTI = {"tf_redditi": "https://taxfoundation.org/data/all/eu/top-personal-income-tax-rates-europe/",
         "tf_societa": "https://taxfoundation.org/data/all/eu/corporate-income-tax-rates-europe/",
         "tf_iva": "https://taxfoundation.org/data/all/eu/value-added-tax-vat-rates-europe/",
         "etk_pensioni": "https://www.etk.fi/en/work-and-pensions-abroad/international-comparisons/retirement-ages/"}

def scarica(url, t=45, prove=3):
    err = ""
    for i in range(prove):
        r = subprocess.run(["curl", "-sSL", "--compressed", "-m", str(t), "-A", UA, "-w", "\n%{http_code}", url], capture_output=True)
        corpo, _, cod = r.stdout.rpartition(b"\n")
        if cod == b"200": return corpo.decode("utf-8", "replace")
        err = (cod or b"?").decode() + " " + r.stderr.decode("utf-8", "replace").strip()[:120]
        time.sleep(8 if cod == b"429" else 2)
    raise RuntimeError(f"{url[:110]}: {err}")

def n1(x, d=1):
    x = round(x + 0.0, d); return int(x) if x == int(x) else x
def it(x, d=1): return f"{x:.{d}f}".replace(".", ",")
def testo(h):
    h = re.sub(r"(?s)<(script|style).*?</\1>", "", h)
    return re.sub(r"(\s*\|\s*)+", "|", html.unescape(re.sub(r"<[^>]+>", "|", h)))

class Agg:
    def __init__(s, base, accetta=()):
        s.base = base; s.acc = set(accetta); s.camb = []; s.segn = []; s.err = []; s.testi = []; s.fatti = {}
        L = lambda f: json.load(open(os.path.join(base, f), encoding="utf-8"))
        s.P = L("dati/paesi.json"); s.E = L("dati/economia.json"); s.M = L("dati/meta.json"); s.S = L("aggiorna/stato.json"); s.V = L("dati/vita.json"); s.T = L("dati/serie.json"); s.R = L("dati/regioni.json"); s.C = L("dati/congiuntura.json"); s.K = L("dati/consiglio.json"); s.Z = L("dati/casa.json"); s.z = {r["id"]: r for r in s.Z["v"]}; s.H = L("dati/storico.json")
        s.p = {r["id"]: r for r in s.P}; s.e = {r["id"]: r for r in s.E}; s.v = {r["id"]: r for r in s.V}; s.camb_v = {}; s.camb_r = {}; s.per = s.M["periodi"]; s.oggi = datetime.date.today()
    # scrive un valore se il salto è plausibile
    def metti(s, k, g, f, v, dove=None, soglia=None, nome=None):
        d = dove if dove is not None else s.e[k][g]; old = d.get(f); nome = nome or f"{k}.{g}.{f}"
        if v is None or v == old: return
        lim = soglia if soglia is not None else SOGLIA.get(f, 3)
        if old is not None and abs(v - old) > lim and nome not in s.acc:
            s.segn.append(f"SALTO {nome}: {old} -> {v} (soglia {lim}). Non applicato: controlla la fonte, poi eventualmente --accetta {nome}"); return
        d[f] = v; s.camb.append((k, nome, old, v))
        if old is not None and k in s.p: s.cerca(k, old, nome, v)
    def cerca(s, k, old, nome, v):
        for form in {it(old), it(abs(old))}:
            if form in ("0,0",): continue
            campi = [("govNote", s.p[k]["govNote"])] + [(f"desc[{i}]", t) for i, t in enumerate(s.p[k]["desc"])] + ([(g + ".note", s.e[k][g]["note"]) for g in "tsl"] if k in s.e else [])
            for c, t in campi:
                m = re.search(r"(?<![\d,])" + re.escape(form) + r"(?!\d)", t)
                if m: s.testi.append(f"{k} {c}: cita {form} ({nome} ora {v}): «…{t[max(0, m.start()-60):m.end()+30]}…»")
    def salva(s):
        def righe(a): return "[\n" + ",\n".join(json.dumps(x, ensure_ascii=False, separators=(",", ":")) for x in a) + "\n]\n"
        W = lambda f, t: open(os.path.join(s.base, f), "w", encoding="utf-8").write(t)
        W("dati/paesi.json", righe(s.P)); W("dati/economia.json", righe(s.E)); W("dati/vita.json", righe(s.V)); W("dati/regioni.json", righe(s.R));
        W("dati/serie.json", "{\n" + ",\n".join(json.dumps(k) + ":" + json.dumps(v, ensure_ascii=False, separators=(",", ":")) for k, v in s.T.items()) + "\n}\n"); W("dati/congiuntura.json", "{\n" + ",\n".join(json.dumps(f) + ':{"t":' + json.dumps(x["t"], separators=(",", ":")) + ',"v":{\n' + ",\n".join(json.dumps(k) + ":" + json.dumps(v, separators=(",", ":")) for k, v in x["v"].items()) + "}}" for f, x in s.C.items()) + "\n}\n")
        W("dati/casa.json", '{"t":' + json.dumps(s.Z["t"], separators=(",", ":")) + ',"v":' + righe(s.Z["v"]).strip() + "}\n")
        W("dati/consiglio.json", "{\n" + ",\n".join(json.dumps(k) + ":" + righe(v).strip() for k, v in s.K.items()) + "\n}\n")
        W("dati/storico.json", righe(s.H)); W("dati/meta.json", json.dumps(s.M, ensure_ascii=False, indent=1) + "\n")
        W("aggiorna/stato.json", json.dumps(s.S, ensure_ascii=False, indent=1) + "\n")

# ---------------- Eurostat
def eurostat(ds, periodo, uk=False, **filtri):
    geo = "".join(f"&geo={GEO.get(k, k)}" for k in list(PAESI) + ["UE"] if uk or k != "UK")
    q = "".join(f"&{a}={x}" for a, v in filtri.items() for x in (v if isinstance(v, list) else [v]))
    d = json.loads(scarica(f"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{ds}?format=JSON&lang=en{q}{geo}&sinceTimePeriod={periodo}"))
    ids, sz = d["id"], d["size"]; cat = []
    for i in ids:
        ix = d["dimension"][i]["category"]["index"]; cat.append(sorted(ix, key=ix.get))
    inv = {v: k for k, v in GEO.items()}; out = {}
    for pos, v in d["value"].items():
        pos = int(pos); r = {}
        for c, i, n in zip(reversed(cat), reversed(ids), reversed(sz)): r[i] = c[pos % n]; pos //= n
        voce = next((r[x] for x in ("na_item", "cofog99", "sex", "age", "ppp_cat18", "coicop18") if x in r and isinstance(filtri.get(x), list)), "")
        out.setdefault(inv.get(r["geo"], r["geo"]), {}).setdefault(voce, {})[r["time"]] = v
    return out

def annuale(A, gruppo, dati, voci, calcola, minimo=25):
    """Passa all'anno nuovo solo quando c'è la media UE e almeno 25 Stati membri su 27."""
    anno = A.per[gruppo]; tempi = sorted({t for v in dati.get("UE", {}).values() for t in v})
    ha = lambda k, y: all(y in dati.get(k, {}).get(x, {}) for x in voci)
    for y in tempi:
        if y > anno and ha("UE", y) and sum(ha(k, y) for k in PAESI if k not in EXTRA) >= minimo: anno = y
    if anno != A.per[gruppo]: A.fatti[gruppo] = anno
    vecchio, A.per[gruppo] = A.per[gruppo], anno
    for k in dati:
        if k not in A.e: continue
        anni = A.e[k].setdefault("anni", {})
        y = anno if ha(k, anno) else max((t for t in {t for v in dati[k].values() for t in v} if ha(k, t)), default=None)
        if y is None:
            if anno != vecchio: anni.setdefault(gruppo, vecchio)
            continue
        if y == anno: anni.pop(gruppo, None)
        else: anni[gruppo] = y
        calcola(k, lambda x, y=y: dati[k].get(x, {}).get(y))
    for k in A.e:
        if k not in dati and k != "UK" and anno != vecchio: A.e[k].setdefault("anni", {}).setdefault(gruppo, vecchio)
        if k == "UK" and anno != vecchio: A.e[k].setdefault("anni", {}).setdefault(gruppo, vecchio)
        if not A.e[k].get("anni"): A.e[k].pop("anni", None)

def passo_eurostat(A):
    a = str(A.oggi.year - 3); m = (A.oggi - datetime.timedelta(days=200)).strftime("%Y-%m")
    J = {"tax": ("gov_10a_taxag", a, dict(unit="PC_GDP", sector="S13_S212", na_item=["D2_D5_D91_D61_M_D995", "D2", "D5", "D91", "D61"])),
         "exp": ("gov_10a_exp", a, dict(unit="PC_GDP", sector="S13", na_item="TE", cofog99=["TOTAL", "GF10", "GF1002", "GF1003", "GF07", "GF09", "GF04"])),
         "main": ("gov_10a_main", a, dict(unit="PC_GDP", sector="S13", na_item=["TE", "D41PAY", "B9"])),
         "edp": ("gov_10dd_edpt1", a, dict(unit="PC_GDP", sector="S13", na_item=["B9", "GD"])),
         "debq": ("gov_10q_ggdebt", f"{A.oggi.year-1}-Q1", dict(unit="PC_GDP", sector="S13", na_item="GD")),
         "emp": ("lfsi_emp_a", a, dict(indic_em="EMP_LFS", age="Y20-64", unit="PC_POP", sex=["T", "F"])),
         "une": ("une_rt_m", m, dict(s_adj="SA", unit="PC_ACT", sex="T", age=["TOTAL", "Y_LT25"])),
         "mw": ("earn_mw_cur", f"{A.oggi.year-1}-S1", dict(currency="EUR")),
         "cuneo": ("earn_nt_taxwedge", a, {}), "pop": ("tps00001", a, dict(indic_de="JAN"))}
    D = {}
    def uno(n):
        try: D[n] = eurostat(J[n][0], J[n][1], **J[n][2])
        except Exception as x: A.err.append(f"Eurostat {J[n][0]}: {x}")
    with ThreadPoolExecutor(5) as ex: list(ex.map(uno, J))
    M = A.metti
    if "tax" in D:
        def f(k, v):
            M(k, "t", "tot", n1(v("D2_D5_D91_D61_M_D995"))); M(k, "t", "ind", n1(v("D2"))); M(k, "t", "dir", n1(v("D5") + (v("D91") or 0))); M(k, "t", "ssc", n1(v("D61")))
        annuale(A, "fisco", D["tax"], ["D2_D5_D91_D61_M_D995", "D2", "D5", "D61"], f)
    if "cuneo" in D: annuale(A, "cuneo", D["cuneo"], [""], lambda k, v: M(k, "t", "wedge", n1(v(""))))
    if "main" in D and "edp" in D:
        x = {k: {**D["main"].get(k, {}), **{"EDP" + a: b for a, b in D["edp"].get(k, {}).items()}} for k in D["main"]}
        def f(k, v):
            M(k, "s", "tot", n1(v("TE"))); M(k, "s", "int", n1(v("D41PAY")))
            b = v("EDPB9") if v("EDPB9") is not None else v("B9")
            if b is not None: M(k, "s", "bal", n1(b))
            if v("EDPGD") is not None: M(k, "s", "debt", n1(v("EDPGD")))
        annuale(A, "spesa", x, ["TE", "D41PAY"], f)
    if "exp" in D:
        def f(k, v):
            for a, c in (("t24", "TOTAL"), ("sp", "GF10"), ("hea", "GF07"), ("edu", "GF09"), ("eco", "GF04")): M(k, "s", a, n1(v(c)))
            M(k, "s", "pen", n1(v("GF1002") + (v("GF1003") or 0)))
        annuale(A, "cofog", D["exp"], ["TOTAL", "GF10", "GF1002", "GF07", "GF09", "GF04"], f)
    if "emp" in D: annuale(A, "occupazione", D["emp"], ["T", "F"], lambda k, v: (M(k, "l", "emp", n1(v("T"))), M(k, "l", "fem", n1(v("F")))))
    if "debq" in D and D["debq"].get("UE"):
        t = max(D["debq"]["UE"][""]); lab = MESI_L[int(t[-1]) * 3 - 1] + " " + t[:4]
        if lab != A.per["debitoTrim"] and sum(t in v[""] for v in D["debq"].values()) >= 26: A.per["debitoTrim"] = lab; A.fatti["debito trimestrale"] = lab
        for k, v in D["debq"].items():
            if k not in A.e or k in ("CH", "IS"): continue
            u = max(v[""]); l = MESI_L[int(u[-1]) * 3 - 1] + " " + u[:4]
            if k == "NO": M(k, "s", "debt", n1(v[""][u])); A.e[k]["s"]["debtNote"] = l; continue
            M(k, "s", "debtQ", n1(v[""][u]))
            if l != A.per["debitoTrim"]: A.e[k]["s"]["debtQT"] = l
            else: A.e[k]["s"].pop("debtQT", None)
    if "une" in D and D["une"].get("UE"):
        t = max(D["une"]["UE"]["TOTAL"]); lab = f"{MESI_L[int(t[5:])-1]} {t[:4]}"
        if lab != A.per["disoccupazione"]: A.per["disoccupazione"] = lab; A.fatti["disoccupazione"] = lab
        for k, v in D["une"].items():
            for voce, f in (("TOTAL", "une"), ("Y_LT25", "yth")):
                if k in A.e and v.get(voce):
                    u = max(v[voce]); M(k, "l", f, n1(v[voce][u]))
                    if k != "UE": A.e[k]["l"][f + "T"] = f"{MESI[int(u[5:])-1]} {u[:4]}"
    if "mw" in D:
        tt = sorted({t for v in D["mw"].values() for t in v[""]}); att = [k for k in A.e if A.e[k].get("l", {}).get("mw") is not None]
        for t in reversed(tt):
            if sum(t in D["mw"].get(k, {}).get("", {}) for k in att) >= len(att) - 2:
                lab = f"{t[-1]}° sem. {t[:4]}"
                if lab != A.per["salarioMinimo"]: A.fatti["salari minimi"] = lab
                A.per["salarioMinimo"] = lab
                for k in att:
                    v = D["mw"].get(k, {}).get("", {}).get(t)
                    if v: M(k, "l", "mw", int(round(v)), soglia=A.e[k]["l"]["mw"] * .2)
                break
        nuovi = [k for k in D["mw"] if k in A.e and k != "UE" and A.e[k]["l"].get("mw") is None]
        if nuovi: A.segn.append(f"SALARIO MINIMO: Eurostat ora lo indica anche per {nuovi}")
    if "pop" in D:
        y = max(D["pop"].get("UE", {}).get("", {"0": 0}))
        if y > "2000" and sum(y in v[""] for k, v in D["pop"].items() if k not in EXTRA) >= 26:
            lab = f"1° gennaio {y}"
            if lab != A.per["popolazione"]: A.fatti["popolazione"] = lab
            A.per["popolazione"] = lab
            for k, v in D["pop"].items():
                if k in A.p and y in v[""]:
                    x = v[""][y] / 1e6; M(k, "p", "pop", n1(x, 2 if x >= 1 else 3), dove=A.p[k], soglia=A.p[k]["pop"] * .03)

# ---------------- Regno Unito, Svizzera, Islanda
def ocse(flusso, chiave, anno): return list(csv.DictReader(io.StringIO(scarica(f"https://sdmx.oecd.org/public/rest/data/{flusso},/{chiave}?startPeriod={anno}&format=csvfile", 55))))
def passo_extra(A):
    y0 = A.oggi.year - 2; M = A.metti; uk = A.e["UK"]
    def prova(n, f):
        try: f()
        except Exception as x: A.err.append(f"{n}: {x}")
    R = {}
    def leggi(n, f): prova(n, lambda: R.__setitem__(n, f()))
    J = {"OCSE entrate": lambda: ocse("OECD.CTP.TPS,DSD_REV_OECD@DF_REVGBR", "all", y0), "OCSE conti": lambda: ocse("OECD.GOV.GIP,DSD_GOV@DF_GOV_PF_YU", "all", y0),
         "OCSE COFOG": lambda: ocse("OECD.GOV.GIP,DSD_GOV_COFOG@DF_GOV_COFOG_YU", "all", y0), "OCSE lavoro": lambda: ocse("OECD.ELS.SAE,DSD_LFS@DF_LFS", "GBR..............", y0),
         "OCSE interessi": lambda: ocse("OECD.SDD.NAD,DSD_NASEC10@DF_TABLE12_EXP", "A.GBR............", y0),
         "ONS totale": lambda: json.loads(scarica("https://www.ons.gov.uk/employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgsx/lms/data")),
         "ONS giovani": lambda: json.loads(scarica("https://www.ons.gov.uk/employmentandlabourmarket/peoplenotinwork/unemployment/timeseries/mgwy/lms/data"))}
    with ThreadPoolExecutor(4) as ex: list(ex.map(lambda n: leggi(n, J[n]), J))
    def anno(g, y):
        if y == A.per[g]: uk.get("anni", {}).pop(g, None)
        else: uk.setdefault("anni", {})[g] = y
        if not uk.get("anni"): uk.pop("anni", None)
    def ons():
        for n, f in (("ONS totale", "une"), ("ONS giovani", "yth")):
            u = R[n]["months"][-1]; a, tri = u["label"].split(" ", 1); i, j = [MESI[[m[:3].upper() for m in EN].index(q)] for q in tri.split("-")]
            M("UK", "l", f, n1(float(u["value"]))); uk["l"][f + "T"] = f"{i}–{j} {a}"
    if "ONS totale" in R and "ONS giovani" in R: prova("ONS", ons)
    c = {(r["REF_AREA"], r["MEASURE"], r["TIME_PERIOD"]): float(r["OBS_VALUE"]) for r in R.get("OCSE conti", []) if r["UNIT_MEASURE"] == "PT_B1GQ" and r["OBS_VALUE"]}
    def conti():
        y = max(t for (a, m, t) in c if a == "GBR" and m == "GE"); M("UK", "s", "tot", n1(c["GBR", "GE", y])); M("UK", "s", "bal", n1(c["GBR", "GNLB", y])); M("UK", "s", "debt", n1(c["GBR", "GGDM", y])); anno("spesa", y)
        uk["s"]["debtNote"] = f"{y}, criterio di Maastricht"
        for k, a in (("CH", "CHE"), ("IS", "ISL")):
            z = max(t for (b, m, t) in c if b == a and m == "GGD"); M(k, "s", "debt", n1(c[a, "GGD", z])); A.e[k]["s"]["debtNote"] = f"{z}, OCSE"
    if c: prova("OCSE conti", conti)
    def entrate():
        q = {}
        for r in R["OCSE entrate"]:
            if r["SECTOR"] == "S13" and r["CTRY_SPECIFIC_REVENUE"] == "_T": q.setdefault(r["TIME_PERIOD"], {})[r["STANDARD_REVENUE"]] = float(r["OBS_VALUE"] or 0)
        y = max(q); v = q[y]; ote = {r["TIME_PERIOD"]: float(r["OBS_VALUE"]) for r in R["OCSE interessi"] if r["SECTOR"] == "S13" and r["TRANSACTION"] == "OTE" and r["OBS_VALUE"]}
        D41 = {r["TIME_PERIOD"]: float(r["OBS_VALUE"]) for r in R["OCSE interessi"] if r["SECTOR"] == "S13" and r["TRANSACTION"] == "D41" and r["OBS_VALUE"]}
        pil = ote[y] / c["GBR", "GE", y] * 100; tot = n1(v["_T"] / pil * 100)
        # criteri SEC: indirette = beni e servizi + immobili delle imprese + transazioni + payroll − bollo auto delle famiglie
        ind = n1((v["T_5000"] + v["T_4120"] + v["T_4400"] + v["T_3000"] - v["T_5211"]) / pil * 100); ssc = n1(v["T_2000"] / pil * 100)
        M("UK", "t", "tot", tot); M("UK", "t", "ind", ind); M("UK", "t", "ssc", ssc); M("UK", "t", "dir", n1(tot - ind - ssc)); anno("fisco", y); M("UK", "s", "int", n1(D41[y] / pil * 100))
    if "OCSE entrate" in R and "OCSE interessi" in R and c: prova("OCSE entrate", entrate)
    def cofog():
        q = {}
        for r in R["OCSE COFOG"]:
            if r["REF_AREA"] == "GBR" and r["UNIT_MEASURE"] == "PT_B1GQ" and r["OBS_VALUE"]: q.setdefault(r["TIME_PERIOD"], {})[r["EXPENDITURE"]] = float(r["OBS_VALUE"])
        y = max(q); v = q[y]
        for a, b in (("sp", "GF10"), ("hea", "GF07"), ("edu", "GF09"), ("eco", "GF04")): M("UK", "s", a, n1(v[b]))
        M("UK", "s", "pen", n1(v["GF1002"] + v["GF1003"])); M("UK", "s", "t24", n1(c["GBR", "GE", y])); anno("cofog", y)
    if "OCSE COFOG" in R and c: prova("OCSE COFOG", cofog)
    def lavoro():
        q = {(r["SEX"], r["LABOUR_FORCE_STATUS"], r["TIME_PERIOD"]): float(r["OBS_VALUE"]) for r in R["OCSE lavoro"] if r["AGE"] == "Y20T64" and r["OBS_VALUE"]}
        y = max(t for _, _, t in q); M("UK", "l", "emp", n1(q["_T", "EMP", y] / q["_T", "POP", y] * 100)); M("UK", "l", "fem", n1(q["F", "EMP", y] / q["F", "POP", y] * 100)); anno("occupazione", y)
    if "OCSE lavoro" in R: prova("OCSE lavoro", lavoro)

# ---------------- tenore di vita (dati/vita.json): prezzi, importi a parità di potere d'acquisto (PPA), carrello, società
# Regola unica per gli importi in PPA: euro / livello dei prezzi al consumo (E011) dello stesso anno, UE = 100. Le serie in PPS già
# pubblicate usano parità di date diverse (Norvegia) o errate (Bulgaria, stipendi divisi per la parità in lev): non usarle.
CIBO = dict(cer="A01010101", car="A01010102", pes="A01010103", lat="A01010104", oli="A01010105", fru="A01010106", ver="A01010107", dol="A01010108", alt="A01010109", bev="A010102")
ALTRI = dict(rist="A0111", casa="A0104", ene="A010405", abb="A0103", carb="A010702", auto="A010701", tras="A010703", com="A0108", ric="A0109", alc="A010201", tab="A010203")
_silc = dict(hhcomp="TOTAL", rskpovth="TOTAL", unit="PC")
SOC = {"hous": ("ilc_lvho07a", dict(age="TOTAL", sex="T", rskpovth="TOTAL", unit="PC")), "arope": ("ilc_peps01n", dict(unit="PC", age="TOTAL", sex="T")), "unexp": ("ilc_mdes04", _silc), "meal": ("ilc_mdes03", _silc),
       "gini": ("ilc_di12", dict(age="TOTAL")), "sat": ("ilc_pw01", dict(sex="T", isced11="TOTAL", age="Y_GE16")), "lex": ("demo_mlexpec", dict(age="Y_LT1", sex="T")), "cp01": ("nama_10_cp18", dict(unit="PC_TOT", coicop18="CP01"))}
SALTI_V = dict(aic=10, gdp=20, pli=12, food=12, cartw=5, cartn=5, cp01=3, hous=6, arope=5, unexp=8, meal=6, gini=4, lex=1.5, sat=.6, ele=15)   # gli importi: 25%
INDICE = ("aic", "med", "cartw", "hous", "arope", "lex", "sat")     # voci dell'indice composito calcolato dalla pagina
LIM_V = dict(aic=(50, 180), gdp=(40, 320), pli=(40, 220), food=(50, 200), cart=(120, 600), cartw=(3, 50), cartn=(3, 40), cp01=(5, 35), net=(500, 8000), netE=(500, 12000), med=(400, 6000), medE=(300, 9000),
             mwp=(300, 4000), ele=(5, 80), hous=(1, 45), arope=(5, 50), unexp=(5, 75), meal=(0, 45), gini=(18, 48), lex=(70, 90), sat=(4, 9))
def vita(s, k, f, v, anno=None, per=None, src=None, casa=False):
    r = (s.z if casa else s.v)[k]; old = r.get(f); nome = f"{k}.{'casa' if casa else 'v'}.{f}"
    if v is None:
        if old is not None: del r[f]; s.segn.append(f"{'CASA' if casa else 'VITA'} {nome}: dato non più disponibile, tolto (era {old})")
        anno = src = None
    else:
        lim = (SALTI_Z if casa else SALTI_V).get(f, abs(old or 0) * .25)
        if old is not None and abs(v - old) > lim and nome not in s.acc:
            s.segn.append(f"SALTO {nome}: {old} -> {v} (soglia {lim:g}). Non applicato: controlla la fonte, poi eventualmente --accetta {nome}"); return
        if v != old: r[f] = v; c, n = (s.camb_r, "casa, " + f) if casa else (s.camb_v, f); c[n] = c.get(n, 0) + 1
    for g, x in (("anni", anno if anno != per else None), ("src", src)):
        if x: r.setdefault(g, {})[f] = x
        elif g in r:
            r[g].pop(f, None)
            if not r[g]: del r[g]
Agg.vita = vita
def anno_v(A, f, serie, voci=("",), dove="vita"):
    """Ultimo anno con la media UE e almeno 25 Stati membri; non torna mai indietro."""
    P = A.per.setdefault(dove, {}); ha = lambda k, y: all(y in serie.get(k, {}).get(x, {}) for x in voci)
    buoni = [y for y in {t for v in serie.get("UE", {}).values() for t in v} if ha("UE", y) and sum(ha(k, y) for k in PAESI if k not in EXTRA) >= 25]
    y = max(buoni, default=None)
    if y is None or y < P.get(f, ""): raise RuntimeError(f"{f}: nessun anno completo ({y}, pubblicato {P.get(f)})")
    if y != P.get(f): A.fatti[f"{dove}.{f}"] = y
    P[f] = y; return y
def ultimo(serie, k, y, indietro=3, voce=""):
    t = max((t for t in serie.get(k, {}).get(voce, {}) if t <= y and int(t[:4]) >= int(y[:4]) - indietro), default=None)
    return (serie[k][voce][t], t) if t else (None, None)
def passo_vita(A):
    a = str(A.oggi.year - 4); sem = f"{A.oggi.year-2}-S1"; D = {}; ppp = lambda ind, cat: eurostat("prc_ppp_ind_1", a, uk=True, indic_ppp=ind, ppp_cat18=cat)
    J = {"pli": lambda: ppp("PLI_EU27_2020", ["E011", "A0101", *CIBO.values(), *ALTRI.values()]), "vol": lambda: ppp("VI_PPS_EU27_2020_HAB", ["A01", "GDP"]),
         "spesa": lambda: ppp("EXP_EUR_HAB", list(CIBO.values())), "ppp": lambda: ppp("PPP_EU27_2020", "E011"),
         "med": lambda: eurostat("ilc_di03", a, unit="EUR", statinfo="MED_EI", sex="T", age="TOTAL"), "net": lambda: eurostat("earn_nt_net", a, currency="EUR", estruct="NET", ecase="P1_NCH_AW100"),
         "mwp": lambda: eurostat("earn_mw_cur", sem, currency="PPS"), "ele": lambda: eurostat("nrg_pc_204", sem, nrg_cons="KWH2500-4999", tax="I_TAX", currency="PPS"),
         "o_net": lambda: ocse("OECD.CTP.TPS,DSD_TAX_WAGES_COU@DF_TW_COU", "GBR+NOR+CHE+ISL.THP.XDC.S_C0.AW100._Z.A", a), "o_lex": lambda: ocse("OECD.ELS.HD,DSD_HEALTH_STAT@DF_LE", "GBR.A.LFEXP.Y.Y0._T.......", a),
         "o_gini": lambda: ocse("OECD.WISE.INE,DSD_WISE_IDD@DF_IDD", "GBR.A.INC_DISP_GINI..._T....", a), "o_cp01": lambda: ocse("OECD.SDD.NAD,DSD_NAMAIN10@DF_TABLE5_T501", "A.GBR+ISL.S14.S1.P31DC._Z._Z.CP01+_T.XDC.V.N.", a)}
    J.update({f: (lambda f=f: eurostat(SOC[f][0], a, **SOC[f][1])) for f in SOC})
    def uno(n):
        try: D[n] = J[n]()
        except Exception as x: A.err.append(f"vita {n}: {x}")
    with ThreadPoolExecutor(5) as ex: list(ex.map(uno, J))
    def prova(n, f, *serve):
        if all(x in D for x in serve):
            try: f()
            except Exception as x: A.err.append(f"vita {n}: {type(x).__name__} {x}")
    P = lambda k, c, y: D["pli"][k][c][y]
    costo = lambda k, y: sum(D["spesa"]["UE"][c][y] * P(k, c, y) / 1200 for c in CIBO.values())      # stesso paniere medio UE ai prezzi locali, euro al mese a persona
    o = {"GBR": "UK", "NOR": "NO", "CHE": "CH", "ISL": "IS"}
    def prezzi():
        y = min(anno_v(A, "ppa", D["pli"], ["E011", "A0101", *CIBO.values(), *ALTRI.values()]), anno_v(A, "ppa", D["vol"], ["A01", "GDP"]), max(D["spesa"]["UE"]["A010102"])); A.per["vita"]["ppa"] = y
        A.v["UE"]["b"] = {c: round(D["spesa"]["UE"][x][y] / 12, 2) for c, x in CIBO.items()}
        for k in A.v:
            A.vita(k, "aic", n1(D["vol"][k]["A01"][y], 0)); A.vita(k, "gdp", n1(D["vol"][k]["GDP"][y], 0)); A.vita(k, "pli", n1(P(k, "E011", y))); A.vita(k, "food", n1(P(k, "A0101", y))); A.vita(k, "cart", n1(costo(k, y)))
            nuovi = {c: n1(P(k, x, y)) for c, x in {**CIBO, **ALTRI}.items()}; old = A.v[k].get("p", {})
            for c, v in nuovi.items():
                if c in old and abs(v - old[c]) > max(25, old[c] * .25) and f"{k}.v.p.{c}" not in A.acc: A.segn.append(f"SALTO {k}.v.p.{c}: {old[c]} -> {v}. Non applicato: controlla la fonte, poi eventualmente --accetta {k}.v.p.{c}"); nuovi[c] = old[c]
            if nuovi != old: A.v[k]["p"] = nuovi; A.camb_v["p"] = A.camb_v.get("p", 0) + 1
    prova("prezzi", prezzi, "pli", "vol", "spesa")
    def redditi():
        y = anno_v(A, "med", D["med"])
        for k in A.v:
            e, t = ultimo(D["med"], k, y)
            if e is None:
                for f in ("med", "medE", "cartw"): A.vita(k, f, None)
                continue
            r = str(int(t) - 1)      # l'indagine dell'anno t rileva i redditi dell'anno prima: si usano i prezzi di quell'anno
            A.vita(k, "medE", int(round(e / 12)), t, y); A.vita(k, "med", int(round(e / 12 / P(k, "E011", r) * 100)), t, y); A.vita(k, "cartw", n1(costo(k, r) / (e / 12) * 100), t, y)
    prova("redditi", redditi, "med", "pli", "spesa")
    def stipendi():
        y = anno_v(A, "net", D["net"]); q = {(o[r["REF_AREA"]], r["TIME_PERIOD"]): float(r["OBS_VALUE"]) for r in D["o_net"] if r["OBS_VALUE"]}
        for k in A.v:
            if k in o.values():      # Eurostat si ferma al 2023: OCSE Taxing Wages, valuta nazionale / PPP
                t = max((t for (z, t) in q if z == k and t <= y), default=None); src = "OCSE"; e = q[k, t] / D["ppp"][k][""][t] * P(k, "E011", t) / 100 if t else None
            else: (e, t), src = ultimo(D["net"], k, y), None
            if e is None: A.err.append(f"vita net: manca {k}"); continue
            A.vita(k, "netE", int(round(e / 12)), t, y, src); A.vita(k, "net", int(round(e / 12 / P(k, "E011", t) * 100)), t, y, src); A.vita(k, "cartn", n1(costo(k, t) / (e / 12) * 100), t, y, src)
    prova("stipendi", stipendi, "net", "o_net", "ppp", "pli", "spesa")
    def minimi():
        n, _, y = A.per["salarioMinimo"].partition("° sem. "); t = f"{y}-S{n}"
        for k in PAESI: A.vita(k, "mwp", int(round(D["mwp"][k][""][t])) if A.e[k]["l"].get("mw") is not None and t in D["mwp"].get(k, {}).get("", {}) else None)
    prova("salari minimi", minimi, "mwp")
    def luce():
        S = {k: {"": {t.replace("-S", "."): v for t, v in x[""].items()}} for k, x in D["ele"].items()}; t = lambda z: f"{z[-1]}° sem. {z[:4]}"
        prima = A.per.setdefault("vita", {}).pop("ele", None); y = anno_v(A, "ele", S); A.per["vita"]["ele"] = t(y)
        if t(y) == prima: A.fatti.pop("vita.ele", None)
        else: A.fatti["vita.ele"] = t(y)
        for k in A.v: v, z = ultimo(S, k, y, 1); A.vita(k, "ele", n1(v * 100) if v is not None else None, z and t(z), t(y))
    prova("elettricità", luce, "ele")
    def ocse_ultimo(righe, area, y, cifra=lambda v: v):
        q = {r["TIME_PERIOD"]: cifra(float(r["OBS_VALUE"])) for r in righe if r["REF_AREA"] == area and r["OBS_VALUE"]}; t = max((t for t in q if t <= y), default=None); return (q[t], t) if t else (None, None)
    def sociale(f):
        y = anno_v(A, f, D[f])
        for k in A.v:
            v, t = ultimo(D[f], k, y); src = None
            if v is None and k == "UK" and "o_" + f in D and f in ("lex", "gini"): (v, t), src = ocse_ultimo(D["o_" + f], "GBR", y, (lambda x: x * 100) if f == "gini" else (lambda x: x)), "OCSE"
            if v is None and f == "cp01" and k in ("UK", "IS") and "o_cp01" in D:
                z = {"UK": "GBR", "IS": "ISL"}[k]; q = {(r["EXPENDITURE"], r["TIME_PERIOD"]): float(r["OBS_VALUE"]) for r in D["o_cp01"] if r["REF_AREA"] == z and r["OBS_VALUE"]}
                t = max((t for (c, t) in q if t <= y and ("CP01", t) in q and ("_T", t) in q), default=None); v, src = (q["CP01", t] / q["_T", t] * 100, "OCSE") if t else (None, None)
            if v is None and k in ("UK", "IS") and "o_" + f in J and "o_" + f not in D: continue      # OCSE non ha risposto: resta il valore pubblicato
            A.vita(k, f, None if v is None else n1(v), t, y, src)
    for f in SOC: prova(f, lambda f=f: sociale(f), f)
def verifica_vita(A):
    E = []; P = A.per.get("vita", {}); chi = set(PAESI) | {"UE"}
    if set(A.v) != chi: return ["vita.json: mancano paesi"]
    for f in ("ppa", "med", "net", "ele", *SOC):
        if not P.get(f): E.append(f"meta.json: manca periodi.vita.{f}")
    for k, r in A.v.items():
        for f in ("aic", "gdp", "pli", "food", "cart", "net", "netE", "cartn", "lex", "cp01", "p"):
            if r.get(f) is None: E.append(f"{k}.v.{f} manca")
        for f, (a, b) in LIM_V.items():
            if f in r and not (isinstance(r[f], (int, float)) and a <= r[f] <= b): E.append(f"{k}.v.{f} = {r[f]} fuori intervallo")
        if set(r.get("p", {})) != set(CIBO) | set(ALTRI) or not all(20 <= x <= 400 for x in r["p"].values()): E.append(f"{k}.v.p incompleto o fuori intervallo")
        elif abs(sum(A.v["UE"]["b"][c] * r["p"][c] / 100 for c in CIBO) - r["cart"]) > 1.5: E.append(f"{k}: il carrello non torna con i reparti")
        for g in ("anni", "src"):
            if set(r.get(g, {})) - set(r): E.append(f"{k}.v.{g}: riferimento a un dato assente")
    if any(abs(A.v["UE"].get(f, 0) - 100) > .01 for f in ("aic", "gdp", "pli", "food")): E.append("vita.json: la media UE non è 100")
    if sum(all(A.v[k].get(f) is not None for f in INDICE) for k in PAESI) < 25: E.append("vita.json: indice calcolabile per meno di 25 paesi")
    if any(A.v["UE"].get(f) is None for f in INDICE): E.append("vita.json: manca una media UE dell'indice")
    return E

# ---------------- serie dal 2015 e regioni (dati/serie.json, dati/regioni.json), usate dalla vista «Analisi»
INIZIO = 2015
SERIE = {"aic": ("VI_PPS_EU27_2020_HAB", "A01"), "gdp": ("VI_PPS_EU27_2020_HAB", "GDP"), "pli": ("PLI_EU27_2020", "E011")}
def passo_serie(A):
    try:
        fine = int(A.per["vita"]["ppa"]); anni = [str(y) for y in range(INIZIO, fine + 1)]; T = {"anni": anni}
        D = {ind: eurostat("prc_ppp_ind_1", str(INIZIO), uk=True, indic_ppp=ind, ppp_cat18=[c for i, c in SERIE.values() if i == ind]) for ind in {i for i, _ in SERIE.values()}}
        for f, (ind, cat) in SERIE.items():
            T[f] = {}
            for k in A.v:
                x = [n1(D[ind][k][cat][y], 0) for y in anni]; old = dict(zip(A.T.get("anni", []), A.T.get(f, {}).get(k, [])))
                for i, y in enumerate(anni):
                    if y in old and abs(x[i] - old[y]) > SALTI_V[f] and f"{k}.t.{f}" not in A.acc:
                        A.segn.append(f"SALTO {k}.t.{f} {y}: {old[y]} -> {x[i]}. Non applicato: controlla la fonte, poi eventualmente --accetta {k}.t.{f}"); x[i] = old[y]
                T[f][k] = x; n = sum(old.get(y) != v for y, v in zip(anni, x))
                if n: A.camb_r["serie " + f] = A.camb_r.get("serie " + f, 0) + n
        A.T = T
    except Exception as x: A.err.append(f"serie dal {INIZIO}: {type(x).__name__} {x}")
# red e pil: media UE = 100. Eurostat converte tutte le regioni con le parità NAZIONALI: parità regionali non esistono (metadati reg_eco10)
REG = {"red": ("nama_10r_2hhinc", dict(na_item="B6N", direct="BAL", unit="PPS_EU27_2020_HAB")), "pil": ("nama_10r_2gdp", dict(unit="PPS_HAB_EU27_2020")), "pov": ("ilc_peps11n", dict(unit="PC")),
       "dis": ("lfst_r_lfu3rt", dict(sex="T", age="Y20-64", isced11="TOTAL", unit="PC")), "vit": ("demo_r_mlifexp", dict(sex="T", age="Y_LT1"))}
SALTI_R = dict(red=20, pil=40, pov=14, dis=9, vit=3); LIM_R = dict(red=(20, 260), pil=(15, 450), pov=(2, 75), dis=(.3, 45), vit=(66, 90))
def regionale(ds, periodo, **filtri):
    """Tutti i territori di una tabella regionale: {codice: {anno: valore}} e nomi. Il Paese usa le sigle dell'Atlante, le regioni i codici NUTS 2."""
    q = "".join(f"&{a}={x}" for a, x in filtri.items())
    d = json.loads(scarica(f"https://ec.europa.eu/eurostat/api/dissemination/statistics/1.0/data/{ds}?format=JSON&lang=en{q}&sinceTimePeriod={periodo}", 60))
    ids, sz = d["id"], d["size"]
    if any(n != 1 for i, n in zip(ids, sz) if i not in ("geo", "time")): raise RuntimeError(f"{ds}: dimensione inattesa {dict(zip(ids, sz))}")
    c = lambda i: sorted(d["dimension"][i]["category"]["index"], key=d["dimension"][i]["category"]["index"].get); G, Y = c("geo"), c("time"); inv = {v: k for k, v in GEO.items()}; out = {}
    if ids.index("geo") > ids.index("time"): raise RuntimeError(f"{ds}: ordine delle dimensioni cambiato")
    for pos, v in d["value"].items(): g, y = divmod(int(pos), len(Y)); out.setdefault(inv.get(G[g], G[g]), {})[Y[y]] = v
    return out, d["dimension"]["geo"]["category"]["label"]
def nome_reg(n):
    n = re.sub(r"^(Prov\.|Provincia Autonoma di) ", "", n.replace("’", "'")); return n if "Bolzano" in n else n.split("/")[0].strip()
def passo_regioni(A):
    a = str(A.oggi.year - 5); D = {}; P = A.per.setdefault("reg", {}); vecchie = {r["id"]: r for r in A.R}
    def uno(n):
        try: D[n] = regionale(REG[n][0], a, **REG[n][1]) if n in REG else regionale("demo_r_d2jan", str(A.oggi.year - 3), sex="T", age="TOTAL")
        except Exception as x: A.err.append(f"regioni {n}: {x}")
    with ThreadPoolExecutor(3) as ex: list(ex.map(uno, [*REG, "pop"]))
    try:
        pop, nomi = D["pop"]; paesi = {GEO.get(k, k): k for k in PAESI}; eu = lambda c: len(c) == 4 and c[:2] in paesi and c[2:] != "ZZ"
        yp = max(y for y in {t for v in pop.values() for t in v} if sum(eu(c) and y in v for c, v in pop.items()) >= 240)
        codici = sorted(c for c, v in pop.items() if eu(c) and yp in v); righe = {i: {"id": i} for i in ["UE", *PAESI]}
        for c in codici: righe[c] = {"id": c, "c": paesi[c[:2]], "n": nome_reg(nomi[c]), "pop": round(pop[c][yp] / 1000)}
        for f in REG:
            if f not in D:      # fonte muta: restano i valori pubblicati
                for i, r in righe.items():
                    if f in vecchie.get(i, {}): r[f] = vecchie[i][f]; z = vecchie[i].get("anni", {}).get(f); z and r.setdefault("anni", {}).__setitem__(f, z)
                continue
            S = D[f][0]; anni = {t for v in S.values() for t in v}
            y = max((y for y in anni if sum(y in S.get(c, {}) for c in codici) >= 230), default=None)
            if y is None or y < P.get(f, ""): raise RuntimeError(f"{f}: nessun anno completo ({y}, pubblicato {P.get(f)})")
            if y != P.get(f): A.fatti["reg." + f] = y; P[f] = y
            for i, r in righe.items():
                t = max((t for t in S.get(i, {}) if t <= y and int(t) >= int(y) - 2 and (f != "red" or t in S["UE"])), default=None)
                if t is None: continue
                v = S[i][t]; v = n1(v / S["UE"][t] * 100, 0) if f == "red" else n1(v, 0 if f == "pil" else 1); old = vecchie.get(i, {}).get(f)
                if old is not None and abs(v - old) > SALTI_R[f] and f"{i}.r.{f}" not in A.acc:
                    A.segn.append(f"SALTO {i}.r.{f}: {old} -> {v}. Non applicato: controlla la fonte, poi eventualmente --accetta {i}.r.{f}"); v = old
                r[f] = v
                if t != y: r.setdefault("anni", {})[f] = t
                if v != old: A.camb_r["regioni " + f] = A.camb_r.get("regioni " + f, 0) + 1
        A.R = [r for r in righe.values() if len(r) > 1]
    except Exception as x: A.err.append(f"regioni: {type(x).__name__} {x}")
def verifica_analisi(A):
    E = []; T = A.T; anni = T.get("anni", [])
    if anni != [str(y) for y in range(INIZIO, INIZIO + len(anni))] or len(anni) < 11 or anni[-1] != A.per["vita"]["ppa"]: E.append("serie.json: anni incompleti")
    for f in SERIE:
        if set(T.get(f, {})) != set(A.v): E.append(f"serie.json: {f}, mancano paesi"); continue
        for k, x in T[f].items():
            if len(x) != len(anni) or not all(isinstance(v, (int, float)) and LIM_V[f][0] <= v <= LIM_V[f][1] for v in x): E.append(f"serie.json: {k}.{f} incompleta o fuori intervallo")
            elif abs(x[-1] - A.v[k][f]) > .6: E.append(f"serie.json: {k}.{f} non coincide con vita.json")
        if any(v != 100 for v in T[f]["UE"]): E.append(f"serie.json: la media UE di {f} non è 100")
    R = {r["id"]: r for r in A.R}; reg = [r for r in A.R if len(r["id"]) == 4]
    if len(reg) < 240: E.append(f"regioni.json: solo {len(reg)} regioni")
    conf = os.path.join(A.base, "dati/mappa_regioni.json")
    if not os.path.exists(conf): E.append("manca dati/mappa_regioni.json (confini, file fisso): scaricalo dall'artifact e rilancia --verifica")
    else:
        mappa = json.load(open(conf, encoding="utf-8"))
        if set(mappa["r"]) - set(R): E.append(f"regioni.json: senza riga {sorted(set(mappa['r']) - set(R))[:5]}")
    for f, (a, b) in LIM_R.items():
        if not A.per.get("reg", {}).get(f): E.append(f"meta.json: manca periodi.reg.{f}")
        if sum(f in r for r in reg) < 230: E.append(f"regioni.json: {f} in meno di 230 regioni")
        E += [f"regioni.json: {r['id']}.{f} = {r[f]} fuori intervallo" for r in A.R if f in r and not a <= r[f] <= b]
    if any(r["c"] not in PAESI or not r.get("n") or r.get("pop") is None for r in reg): E.append("regioni.json: riga incompleta")
    if any(R.get("UE", {}).get(f) != 100 for f in ("red", "pil")): E.append("regioni.json: la media UE non è 100")
    return E

# ---------------- congiuntura: inflazione armonizzata, PIL trimestrale sull'anno prima, rendimenti dei titoli di Stato a 10 anni
CONG = {"inf": ("prc_hicp_minr", dict(coicop18="TOTAL", unit="RCH_A")), "pil": ("namq_10_gdp", dict(na_item="B1GQ", unit="CLV_PCH_SM", s_adj="SCA")), "ren": ("irt_lt_mcby_m", dict(int_rt="MCBY"))}
NOMI_C = dict(inf="inflazione", pil="PIL trimestrale", ren="rendimenti a 10 anni"); QUANTI_C = dict(inf=60, pil=20, ren=60); DEC_C = dict(inf=1, pil=1, ren=2); MIN_C = dict(inf=25, pil=20, ren=24)
RIV_C = dict(inf=1.5, pil=4, ren=.5); NUOVO_C = dict(inf=4, pil=9, ren=1.2); LIM_C = dict(inf=(-6, 30), pil=(-20, 35), ren=(-2, 16)); SENZA_C = dict(inf=set(), pil=set(), ren={"IS"})
def periodi_c(fine, n):
    """Gli n mesi (2026-11) o trimestri (2026-Q3) che finiscono con «fine»."""
    q = "Q" in fine; b = 4 if q else 12; x = int(fine[:4]) * b + int(fine[6:] if q else fine[5:]) - 1
    return [f"{i // b}-Q{i % b + 1}" if q else f"{i // b}-{i % b + 1:02d}" for i in range(x - n + 1, x + 1)]
def per_it(p): return f"{p[6]}° trimestre {p[:4]}" if "Q" in p else f"{MESI_L[int(p[5:]) - 1]} {p[:4]}"
def passo_congiuntura(A):
    a = A.oggi.year - 6; D = {}; ons = lambda via, g: {(f"{x['year']}-{x['quarter']}" if g == "quarters" else f"{x['year']}-{[m.lower() for m in EN].index(x['month'].lower()) + 1:02d}"): float(x["value"]) for x in json.loads(scarica(f"https://www.ons.gov.uk/economy/{via}/data"))[g] if x["value"]}
    J = {f: (lambda ds=ds, q=q, f=f: {k: v[""] for k, v in eurostat(ds, f"{a}-Q1" if f == "pil" else f"{a}-01", **q).items()}) for f, (ds, q) in CONG.items()}
    J["ONS inf"] = lambda: ons("inflationandpriceindices/timeseries/d7g7/mm23", "months"); J["ONS pil"] = lambda: ons("grossdomesticproductgdp/timeseries/ihyr/qna", "quarters")
    J["OCSE ren"] = lambda: ocse("OECD.SDD.STES,DSD_STES@DF_FINMARK", "GBR+CHE+NOR.M.IRLT.PA.....", f"{a}-01")      # paesi che Eurostat non copre
    def uno(n):
        try: D[n] = J[n]()
        except Exception as x: A.err.append(f"congiuntura {n}: {x}")
    with ThreadPoolExecutor(3) as ex: list(ex.map(uno, J))
    for f in ("inf", "pil"):
        if f in D and "ONS " + f in D: D[f]["UK"] = D["ONS " + f]
    if "ren" in D:
        for r in D.get("OCSE ren", []):
            if r["OBS_VALUE"]: D["ren"].setdefault({"GBR": "UK", "CHE": "CH", "NOR": "NO"}[r["REF_AREA"]], {})[r["TIME_PERIOD"]] = float(r["OBS_VALUE"])
    P = A.per.setdefault("cong", {})
    for f in CONG:
        if f not in D: continue                      # fonte non letta: resta la serie pubblicata
        try:
            d = D[f]; fine = max((y for y in d["UE"] if sum(y in d.get(k, {}) for k in PAESI if k not in EXTRA) >= MIN_C[f]), default="")
            if fine < P.get(f, "") or not fine: raise RuntimeError(f"nessun periodo completo ({fine or 'vuoto'}, pubblicato {P.get(f)})")
            T = periodi_c(fine, QUANTI_C[f]); vecchi = A.C.get(f, {"t": [], "v": {}}); V = {}; diversi = 0
            for k in ["UE", *PAESI]:
                old = dict(zip(vecchi["t"], vecchi["v"].get(k, []))); x = []; ok = f"{k}.c.{f}" in A.acc
                for y in T:
                    v = d.get(k, {}).get(y); v = n1(v, DEC_C[f]) if v is not None else old.get(y); o = old.get(y)
                    if None not in (v, o) and abs(v - o) > RIV_C[f] and not ok: A.segn.append(f"SALTO {k}.c.{f} {y}: {o} -> {v}. Non applicato: controlla la fonte, poi eventualmente --accetta {k}.c.{f}"); v = o
                    elif old and o is None and v is not None and x and x[-1] is not None and abs(v - x[-1]) > (NUOVO_C[f] if (k, f) != ("IE", "pil") else 20) and not ok: A.segn.append(f"SALTO {k}.c.{f} {y}: {v} dopo {x[-1]}. Non applicato: controlla la fonte, poi eventualmente --accetta {k}.c.{f}"); v = None
                    diversi += v != o and bool(old); x.append(v)
                if any(v is not None for v in x): V[k] = x
            A.C[f] = {"t": T, "v": V}
            if fine != P.get(f): A.fatti["cong." + f] = per_it(fine)
            P[f] = fine
            if diversi: A.camb_r["congiuntura, " + NOMI_C[f]] = diversi
        except Exception as x: A.err.append(f"congiuntura {f}: {type(x).__name__} {x}")
def verifica_congiuntura(A):
    E = []
    for f in CONG:
        x = A.C.get(f)
        if not x: E.append(f"congiuntura.json: manca {f}"); continue
        fine = A.per.get("cong", {}).get(f, "")
        if not fine or x["t"] != periodi_c(fine, QUANTI_C[f]): E.append(f"congiuntura.json: periodi di {f} incompleti o diversi da meta.json"); continue
        manca = {"UE", *PAESI} - set(x["v"]) - SENZA_C[f]
        if manca: E.append(f"congiuntura.json: {f} senza {sorted(manca)}")
        for k, v in x["v"].items():
            if len(v) != len(x["t"]) or not all(y is None or isinstance(y, (int, float)) and LIM_C[f][0] <= y <= LIM_C[f][1] for y in v): E.append(f"congiuntura.json: {k}.{f} incompleta o fuori intervallo")
            elif all(y is None for y in v[-4:]): E.append(f"congiuntura.json: {k}.{f} ferma da oltre tre periodi")
        if any(v is None for k in ("UE", "DE") for v in x["v"].get(k, [None])): E.append(f"congiuntura.json: buchi in {f} per UE o Germania")
    return E

# ---------------- casa e giovani (dati/casa.json), usati dalla vista «Casa e giovani»
# voce: (tabella Eurostat, filtri, {dato: voce della dimensione a elenco}, decimali). Il dato che finisce in T vale per tutta la popolazione
CASA = {"eta": ("yth_demo_030", dict(sex=["T", "F", "M"]), {"eta": "T", "etaF": "F", "etaM": "M"}, 1), "gen": ("ilc_lvps08", dict(age="Y25-34", sex="T"), {"gen": ""}, 1),
        "prop": ("ilc_lvps05", dict(tenure="OWN_NL", age="Y55-64", sex="T"), {"prop": ""}, 1), "sov": ("ilc_lvho07a", dict(age=["Y15-29", "TOTAL"], rskpovth="TOTAL", sex="T"), {"sov": "Y15-29", "sovT": "TOTAL"}, 1),
        "ovc": ("ilc_lvho05a", dict(age=["Y15-29", "TOTAL"], rskpovth="TOTAL", sex="T"), {"ovc": "Y15-29", "ovcT": "TOTAL"}, 1), "neet": ("edat_lfse_20", dict(age="Y15-29", sex="T", wstatus="NEMP", training="NO_FE_NO_NFE"), {"neet": ""}, 1),
        "dis": ("une_rt_a", dict(age=["Y15-29", "Y15-74"], sex="T", unit="PC_ACT"), {"dis": "Y15-29", "disT": "Y15-74"}, 1), "tmp": ("lfsi_pt_a", dict(age=["Y15-29", "Y15-64"], sex="T", wstatus="EMP_TEMP", unit="PC_SAL"), {"tmp": "Y15-29", "tmpT": "Y15-64"}, 1),
        "laur": ("sdg_04_20", dict(sex="T"), {"laur": ""}, 1), "figlio": ("demo_find", dict(indic_de="AGEMOTH1"), {"figlio": ""}, 1)}
SALTI_Z = dict(eta=1.5, etaF=2, etaM=2, gen=9, prop=9, sov=9, sovT=6, ovc=9, ovcT=7, neet=4, dis=6, disT=3, tmp=8, tmpT=5, laur=7, figlio=1, pay=12, quota=15, quota2=12, m2=20)
LIM_Z = dict(affp=(200, 5000), affpE=(150, 5000), eta=(18, 36), etaF=(18, 36), etaM=(18, 36), gen=(1, 80), prop=(1, 99.9), sov=(.3, 50), sovT=(.3, 40), ovc=(.5, 75), ovcT=(.5, 55), neet=(1, 35), dis=(1.5, 45), disT=(1, 25), tmp=(.5, 65), tmpT=(.3, 35), laur=(12, 85), figlio=(24, 35), pay=(50, 115),
             aff=(150, 5000), affn=(150, 5000), aff2=(200, 7000), aff2n=(200, 7000), quota=(10, 130), quota2=(8, 100), m2=(30, 90))
LINEE = {"hpr": (40, 400), "pti": (25, 260), "can": (40, 300)}      # prezzi reali delle case, prezzi sui redditi, canoni reali
CITTA = lambda k: "NL_DEL" if k == "NL" else ("EL" if k == "GR" else k) + "_CAP"      # per i Paesi Bassi Eurostat rileva L'Aia
def passo_casa(A):
    """Affitti (rilevazione presso le agenzie immobiliari), prezzi, canoni e condizioni dei giovani. Va eseguito dopo passo_vita: la quota usa lo stipendio netto dello stesso anno."""
    a = str(A.oggi.year - 4); D = {}; metti = lambda *x: A.vita(*x, casa=True); P = A.per.setdefault("casa", {}); affitti = lambda ds, tipo, **q: regionale(ds, str(A.oggi.year - 4), building=tipo, **q)[0]
    J = {f: (lambda ds=ds, q=q: eurostat(ds, a, **q)) for f, (ds, q, _, _) in CASA.items()}
    J |= {"aff": lambda: affitti("prc_colc_rents", "FLAT1", currency="EUR"), "aff2": lambda: affitti("prc_colc_rents", "FLAT2", currency="EUR"), "m2": lambda: affitti("prc_colc_surf", "FLAT1"),
          "pay": lambda: eurostat("earn_ses_pub2a", str(A.oggi.year - 9), age=["Y_LT30", "TOTAL"], unit="EUR"), "hpr": lambda: eurostat("tipsho10", str(INIZIO), unit="I15_A_AVG"), "pti": lambda: eurostat("tipsho60", str(INIZIO), unit="PTIR_LT_AVG"),
          "can": lambda: eurostat("prc_hicp_ainr", str(INIZIO), coicop18=["CP041", "TOTAL"], unit="INX_A_AVG"), "ocse": lambda: ocse("OECD.ECO.MPD,DSD_AN_HOUSE_PRICES@DF_HOUSE_PRICES", "GBR+CHE+NOR+ISL.A..", INIZIO)}
    def uno(n):
        try: D[n] = J[n]()
        except Exception as x: A.err.append(f"casa {n}: {x}")
    with ThreadPoolExecutor(4) as ex: list(ex.map(uno, J))
    def prova(n, f, *serve):
        if all(x in D for x in serve):
            try: f()
            except Exception as x: A.err.append(f"casa {n}: {type(x).__name__} {x}")
    def sociale(f):
        voci, dec = CASA[f][2], CASA[f][3]; y = anno_v(A, f, D[f], tuple(voci.values()), "casa")
        for k in A.z:
            for g, voce in voci.items(): v, t = ultimo(D[f], k, y, voce=voce); metti(k, g, None if v is None else n1(v, dec), t, y)
    for f in CASA: prova(f, lambda f=f: sociale(f), f)
    def paga():
        y = anno_v(A, "pay", D["pay"], ("Y_LT30", "TOTAL"), "casa")
        for k in A.z: v, t = ultimo(D["pay"], k, y, voce="Y_LT30"); metti(k, "pay", n1(v / D["pay"][k]["TOTAL"][t] * 100, 0) if v else None, t, y)
    prova("paga oraria", paga, "pay")
    def affitto():
        ha = lambda y: all(y in D[n].get(CITTA(k), {}) for n in ("aff", "aff2") for k in PAESI if k not in EXTRA); y = max((t for t in D["aff"][CITTA("IT")] if ha(t)), default="")
        if not y or y < P.get("aff", ""): raise RuntimeError(f"nessun anno completo ({y or 'vuoto'}, pubblicato {P.get('aff')})")
        if y != P.get("aff"): A.fatti["casa.aff"] = y
        P["aff"] = y; P["quota"] = A.per["vita"]["net"]; P["affp"] = A.per["vita"]["ppa"]
        for k in PAESI:
            c = CITTA(k); r1, r2 = D["aff"].get(c, {}), D["aff2"].get(c, {}); n = A.v[k].get("anni", {}).get("net", P["quota"]); netto = A.v[k]["netE"]; q1, q2 = r1.get(n), r2.get(n)
            for f, v in (("aff", r1.get(y)), ("aff2", r2.get(y)), ("m2", D.get("m2", {}).get(c, {}).get(y, A.z[k].get("m2")))): metti(k, f, None if v is None else int(v), y, y)
            p = r1.get(P["affp"])                    # a parità di potere d'acquisto: affitto e prezzi dello stesso anno
            metti(k, "affpE", None if p is None else int(p)); metti(k, "affp", None if p is None else int(round(p / A.v[k]["pli"] * 10)) * 10)
            for f, v in (("affn", q1), ("aff2n", q2)): metti(k, f, None if v is None else int(v), n, P["quota"])
            z = A.z[k]; metti(k, "quota", n1(z["affn"] / netto * 100) if z.get("affn") else None, n, P["quota"]); metti(k, "quota2", n1(z["aff2n"] / 2 / netto * 100) if z.get("aff2n") else None, n, P["quota"])
    prova("affitti", affitto, "aff", "aff2")
    def linee():
        O = {}
        for x in D.get("ocse", []):
            if x["OBS_VALUE"]: O.setdefault({"GBR": "UK", "CHE": "CH", "NOR": "NO", "ISL": "IS"}[x["REF_AREA"]], {}).setdefault(x["MEASURE"], {})[x["TIME_PERIOD"]] = float(x["OBS_VALUE"])
        S = {f: {k: dict(v[""]) for k, v in D[f].items()} for f in ("hpr", "pti") if f in D}
        if "can" in D: S["can"] = {k: {y: v["CP041"][y] / v["CP041"][str(INIZIO)] / (v["TOTAL"][y] / v["TOTAL"][str(INIZIO)]) * 100 for y in v["CP041"] if y in v["TOTAL"]} for k, v in D["can"].items() if str(INIZIO) in v.get("CP041", {}) and str(INIZIO) in v.get("TOTAL", {})}
        fine = {}
        for f in S: fine[f] = anno_v(A, f, {k: {"": v} for k, v in S[f].items()}, dove="casa")
        anni = [str(y) for y in range(INIZIO, int(max(P[f] for f in LINEE if P.get(f))) + 1)]; vecchi = A.Z["t"]
        for f in LINEE:
            for k in A.z:
                old = dict(zip(vecchi, A.z[k].get(f, []))); nuovo = dict(S.get(f, {}).get(k, {})); src = None
                if f not in S: A.z[k][f] = [old.get(y) for y in anni]; (None if old else A.z[k].pop(f)); continue      # Eurostat non letta: resta tutto com'è
                if k in O and not nuovo:          # fuori UE: OCSE, che usa lo stesso deflatore di Eurostat
                    o = O[k]; src = "OCSE"; nuovo = {"hpr": lambda: o["RHP"], "pti": lambda: o.get("HPI_YDH_AVG", {}), "can": lambda: {y: v / (o["HPI"][y] / o["RHP"][y]) for y, v in o["RPI"].items() if y in o["HPI"] and y in o["RHP"]}}[f]()
                elif k in EXTRA and "ocse" not in D and not nuovo and old: A.z[k][f] = [old.get(y) for y in anni]; continue      # OCSE non ha risposto: resta la serie pubblicata
                x = []
                for y in anni:
                    v = n1(nuovo[y]) if y in nuovo and y <= P[f] else None; o_ = old.get(y); nome = f"{k}.casa.{f}"
                    if None not in (v, o_) and abs(v - o_) > max(10, o_ * .08) and nome not in A.acc: A.segn.append(f"SALTO {nome} {y}: {o_} -> {v}. Non applicato: controlla la fonte, poi eventualmente --accetta {nome}"); v = o_
                    x.append(v if v is not None else o_ if y <= P[f] else None)
                n = sum(old.get(y) != v for y, v in zip(anni, x))
                if all(v is None for v in x): A.z[k].pop(f, None); continue
                if n and old: A.camb_r["casa, " + f] = A.camb_r.get("casa, " + f, 0) + n
                A.z[k][f] = x
                s = A.z[k].setdefault("src", {}); s.pop(f, None)
                if src: s[f] = src
                A.z[k]["src"] = dict(sorted(s.items()))
                if not s: del A.z[k]["src"]
        A.Z["t"] = anni
    if any(f in D for f in LINEE): prova("prezzi e canoni", linee)
def verifica_casa(A):
    E = []; P = A.per.get("casa", {}); T = A.Z["t"]
    if set(A.z) != set(PAESI) | {"UE"}: return ["casa.json: mancano paesi"]
    for f in (*CASA, "pay", "aff", "affp", "quota", *LINEE):
        if not P.get(f): E.append(f"meta.json: manca periodi.casa.{f}")
    if T != [str(y) for y in range(INIZIO, INIZIO + len(T))] or T[-1] != max(P.get(f, "") for f in LINEE): E.append("casa.json: anni delle serie incompleti o diversi da meta.json")
    solo_paesi = {"aff", "aff2", "affn", "aff2n", "affp", "affpE", "quota", "quota2", "m2"}
    for f in (*LIM_Z, *LINEE):
        n = sum(f in A.z[k] for k in PAESI)
        if n < 25 or f not in A.z["UE"] and f not in solo_paesi: E.append(f"casa.json: {f} presente in {n} paesi, media UE {'presente' if f in A.z['UE'] else 'assente'}")
    for k, z in A.z.items():
        for f, (a, b) in LIM_Z.items():
            if f in z and not (isinstance(z[f], (int, float)) and a <= z[f] <= b): E.append(f"{k}.casa.{f} = {z[f]} fuori intervallo")
        for f, (a, b) in LINEE.items():
            x = z.get(f)
            if x is None: continue
            if len(x) != len(T) or not all(v is None or a <= v <= b for v in x) or any(v is None for v, y in zip(x, T) if y < P.get(f, "")): E.append(f"{k}.casa.{f} incompleta o fuori intervallo")
            elif f != "pti" and abs(x[0] - 100) > .05: E.append(f"{k}.casa.{f}: il {INIZIO} non vale 100")
        if z.get("quota") and (abs(z["affn"] / A.v[k]["netE"] * 100 - z["quota"]) > .1 or abs(z["aff2n"] / 2 / A.v[k]["netE"] * 100 - z["quota2"]) > .1): E.append(f"{k}: la quota dell'affitto non torna con lo stipendio di vita.json. Ripeti --solo casa")
        if z.get("affp") and abs(z["affpE"] / A.v[k]["pli"] * 100 - z["affp"]) > 5.1: E.append(f"{k}: l'affitto in PPA non torna con i prezzi di vita.json. Ripeti --solo casa")
        if "eta" in z and not min(z["etaF"], z["etaM"]) - .1 <= z["eta"] <= max(z["etaF"], z["etaM"]) + .1: E.append(f"{k}: età di uscita fuori da quella di donne e uomini")
        for g in ("anni", "src"):
            if set(z.get(g, {})) - set(z): E.append(f"{k}.casa.{g}: riferimento a un dato assente")
    return E

# ---------------- PIL (FMI) e vertici, da Wikipedia
ATT = r"""(?:[^<>"']|"[^"]*"|'[^']*')*"""   # attributi: possono contenere > tra virgolette
TAG = "<" + ATT + ">"
def righe_tabella(h):
    for r in re.findall(r"(?s)<tr.*?</tr>", h):
        yield [re.sub(r"\s*\[\s*\w+(\s\d+)?\s*\]", "", re.sub(r"\s+", " ", html.unescape(re.sub(TAG, " ", c)))).strip() for c in re.findall(r"(?s)<t[hd](?=[\s>])" + ATT + r">(.*?)</t[hd]>", r)]
def passo_wikipedia(A):
    try:
        t = re.search(r'(?s)<table[^>]*wikitable.*?</table>', scarica("https://en.wikipedia.org/wiki/List_of_countries_by_GDP_(nominal)"))[0]
        R = list(righe_tabella(t)); anno = re.search(r"IMF\s*\(?\s*(\d{4})", " ".join(R[0]))[1]
        v = {r[0]: float(r[1].replace(",", "")) / 1e3 for r in R if len(r) > 1 and re.fullmatch(r"[\d,]+", r[1])}
        manca = [k for k in EN_NOME if EN_NOME[k] not in v]
        if manca: A.segn.append(f"PIL: non trovati nella tabella FMI {manca}")
        if anno < A.per["pil"]: raise RuntimeError(f"la tabella FMI è del {anno}")
        if anno != A.per["pil"]: A.fatti["PIL FMI"] = anno
        A.per["pil"] = anno
        for k, n in EN_NOME.items():
            if n in v:
                x = n1(v[n], 0 if v[n] >= 40 else 1)
                if abs(x - A.p[k]["gdp"]) > max(1, A.p[k]["gdp"] * .004): A.metti(k, "p", "gdp", x, dove=A.p[k], soglia=A.p[k]["gdp"] * .15)
    except Exception as x: A.err.append(f"PIL FMI: {x}")
    time.sleep(1.5)
    try:
        t = re.search(r'(?s)<table[^>]*wikitable.*?</table>', scarica("https://en.wikipedia.org/wiki/List_of_current_heads_of_state_and_government"))[0]
        R = {re.sub(r"\W+$", "", r[0]): r[1:3] for r in righe_tabella(t) if len(r) > 1}
        for k, n in EN_NOME.items():
            ora = R.get(n) or R.get({"CZ": "Czechia"}.get(k)) or next((v for a, v in R.items() if a.endswith(n)), None)
            ora = [re.sub(r"\s+", " ", x).strip() for x in ora] if ora else None
            A.visto(k, "wikipedia", " | ".join(ora) if ora else None)
    except Exception as x: A.err.append(f"Vertici Wikipedia: {x}")
    for pagina, chiave in (("List_of_ruling_political_parties_by_country", "wikipedia_partiti"), ("List_of_next_general_elections", "wikipedia_elezioni")):
        time.sleep(1.5)
        try:
            t = scarica(f"https://en.wikipedia.org/w/index.php?action=raw&title={pagina}")
            for k, n in EN_NOME.items(): A.visto(k, chiave, riga_paese(t, n if n != "Czech Republic" or "|Czech Republic}}" in t else "Czechia", chiave))
        except Exception as x: A.err.append(f"{pagina}: {x}")
def riga_paese(t, n, chiave):
    """partiti al governo (in grassetto nell'elenco) oppure date dell'ultimo e del prossimo voto con i partiti al potere"""
    r = next((x for x in re.split(r"\n\|-[^\n]*", t) if re.match(r"\s*\|[^\n]*?\{\{\s*[Ff]lag[^{}]*\|\s*" + re.escape(n) + r"\s*\}\}", x)), None)
    if r is None: return None
    if chiave == "wikipedia_partiti":
        g = re.search(r"(?s)\n\|(?:[^\n|]*\|(?!\|))?\s*('{3}.*?)(?:<hr|\n\|)", r); return re.sub(r"[\s,]+$", "", cella_w(pulisci_w(g[1]))[0]) if g else None
    c = [cella_w(pulisci_w(x))[0] for x in re.split(r"\n\||\|\|", r)[2:]]; return " | ".join(x for x in c if x and "colspan" not in x and not re.fullmatch(r"\d{1,2}|–", x))
TITOLI = {"wikipedia": "VERTICI", "wikipedia_partiti": "GOVERNO", "wikipedia_elezioni": "ELEZIONI"}
def visto(s, k, chiave, ora):
    r = s.S["paesi"][k]
    if ora is None: s.segn.append(f"{TITOLI[chiave]} {k}: non trovato su {chiave}"); return
    if chiave not in r: r[chiave] = ora
    elif r[chiave] != ora: s.segn.append(f"{TITOLI[chiave]} {k} ({chiave}): prima «{r[chiave]}», ora «{ora}». Verifica su due fonti, correggi paesi.json, poi --conferma {k}"); s.S.setdefault("da_confermare", {}).setdefault(k, {})[chiave] = ora
Agg.visto = visto

def data_nota(a, b):
    """25 nov–24 dic 2026, 7–8 ott 2025, 2 ott 2026"""
    c = lambda d, m=True, y=True: f"{d.day}" + (f" {MESI[d.month-1]}" if m else "") + (f" {d.year}" if y else "")
    return c(b) if a == b else c(a, a.month != b.month or a.year != b.year, a.year != b.year) + "–" + c(b)

# ---------------- sondaggi: valori attuali e medie mensili, calcolati dalle singole rilevazioni elencate su Wikipedia (CC BY-SA 4.0)
# Valore attuale = media degli ultimi 30 giorni fino al sondaggio più recente, con il solo ultimo sondaggio di ogni istituto. Se in 30 giorni i sondaggi sono meno di tre si usano gli ultimi tre, non più vecchi di 90 giorni.
# Alla prova dei dati (3.516 previsioni, 21 paesi) è la media semplice che sbaglia meno nel prevedere i sondaggi dei 14 giorni successivi: 0,73 punti contro 1,10 dell'ultimo sondaggio da solo.
# Configurazione in stato.json -> paesi.K.wiki: p = pagina, sez = sezione da leggere, no = sezioni da saltare, col = colonna -> partito della scheda (più colonne sullo stesso partito si sommano), ns = colonna degli indecisi da togliere, capo = partiti a cui va il valore di una lista unica, nota = avvertenza mostrata sotto il grafico, somme = nota con le quote dei componenti di un partito, fermo = data dell'ultimo sondaggio se la pagina è giusta ma nessuno la aggiorna.
# paesi.K.sondaggi_extra: sondaggi assenti da Wikipedia, inseriti a mano da una fonte verificata: d = data, i = istituto, url = fonte, v = {partito: valore}. paesi.K.ignora = colonne da non segnalare come partiti nuovi; nonril = partiti della scheda che nessuno rileva; pre e post = testo attorno alla nota.
# paesi.BE.regioni: tabelle regionali; nella scheda finisce l'ultimo sondaggio di ogni regione.
MES_EN = {m[:3].lower(): i + 1 for i, m in enumerate(EN)}
def pulisci_w(t):
    t = re.sub(r"(?s)<!--.*?-->|(?i:<ref[^>/]*/>|<ref[^>]*>.*?</ref>)", "", t)
    def mod(m):
        a = m[1].split("|"); n = a[0].strip().lower().replace("_", " "); p = [x.strip() for x in a[1:] if "=" not in x]
        if n in ("opdrts", "opdrt", "dts", "start date"): return " ".join(x for x in p if x.lower() != "year")
        if n in ("nowrap", "small", "nobold", "center", "big", "longitem", "sort", "hidden sort key", "color", "smaller", "vertical header", "party color", "party colour"): return (p[0 if "party" in n else -1]).replace('"', "") if p else ""
        if n in ("abbr", "tooltip", "ill"): return p[0] if p else ""
        return "–" if n in ("n/a", "na", "dash", "snd") else " "
    for _ in range(12):
        n = re.sub(r"\{\{([^{}]*)\}\}", mod, t)
        if n == t: break
        t = n
    t = re.sub(r"\[\[(?:File|Image):([^\[\]]*(?:\[\[[^\[\]]*\]\][^\[\]]*)*)\]\]", lambda m: (re.findall(r"link=([^|\]]*)", m[1]) or [""])[0].strip(), t)
    return re.sub(r"\[https?://\S+ ?([^\]]*)\]", r"\1", re.sub(r"\[\[(?:[^\[\]|]*\|)?([^\[\]]*)\]\]", r"\1", t))
def cella_w(x):
    a = ""
    if "|" in x and ("=" in x.split("|")[0] or not x.split("|")[0].strip()): a, x = x.split("|", 1)
    y = re.sub(r"\s+", " ", html.unescape(re.sub(r"<[^>]+>", " ", re.sub("'''?", "", x)))).strip(" ]"); n = lambda s: int((re.findall(s + r"\s*=\s*[\"']?\s*(\d+)", a, re.I) or [1])[0])
    return y or (re.findall(r"background(?:-color)?:\s*([^;\"#]{2,60})", a) or [""])[0].strip(), n("rowspan"), n("colspan")
def tabelle_w(t):
    """[(sezione, righe)]; riga = (testata?, [(testo, id della cella)]): le celle unite sono ripetute con lo stesso id"""
    out = []; sez = []; R = None; prof = 0
    for l in pulisci_w(t).split("\n"):
        s = l.strip(); m = re.match(r"^(=+)\s*(.*?)\s*=+$", s)
        if m and R is None: sez = [x for x in sez if x[0] < len(m[1])] + [(len(m[1]), cella_w(m[2])[0])]; continue
        if re.match(r"^:*\{\|", s):
            prof += 1
            if prof == 1: R = []
            continue
        if R is None: continue
        if s.startswith("|}"):
            prof -= 1
            if not prof: out.append((" > ".join(x[1] for x in sez), griglia_w(R))); R = None
        elif s.startswith("|-"): R.append([])
        elif s[:1] in ("|", "!") and s[:2] != "|+":
            if not R: R.append([])
            R[-1] += [[s[0] == "!", c] for c in re.split(r"\|\||!!" if s[0] == "!" else r"\|\|", s[1:])]
        elif R and R[-1]: R[-1][-1][1] += " " + s
    return out
def griglia_w(R):
    G = []; giu = {}; ident = 0
    for r in R:
        if not r: continue
        riga = []; testa = True; celle = [(h, *cella_w(c)) for h, c in r]
        while celle or len(riga) in giu:
            i = len(riga)
            if i in giu:
                n, c, h = giu.pop(i); riga.append(c); testa &= h
                if n > 1: giu[i] = (n - 1, c, h)
                continue
            h, x, rs, cs = celle.pop(0); ident += 1; testa &= h
            for j in range(i, i + cs):
                riga.append((x, ident))
                if rs > 1: giu[j] = (rs - 1, (x, ident), h)
        G.append((testa, riga))
    return G
def numero_w(x): m = re.match(r"[<~≈]?\s*(\d{1,2}(?:[.,]\d+)?)\s*%?(?=\s|$|\*)", x); return float(m[1].replace(",", ".")) if m else None
def fine_w(x, anno):
    """ultimo giorno del rilevamento; senza giorno vale metà mese"""
    x = re.sub("[−–—]", " – ", x); y = re.findall(r"\b20\d\d\b", x); y = int(y[-1]) if y else anno; iso = re.search(r"(20\d\d)[- ](\d\d?)[- ](\d\d?)$", x)
    if iso: return datetime.date(*map(int, iso.groups()))
    M = list(re.finditer(r"(\d\d?)?\s*\b(" + "|".join(MES_EN) + r")[a-z]*\.?\s*(\d\d?(?!\d))?", x, re.I))
    if not M or not y: return None
    g = M[-1][1] or M[-1][3] or 15
    try: return datetime.date(y, MES_EN[M[-1][2].lower()], int(g))
    except ValueError: return None
GENERICHE = re.compile(r"(?i)(others?|oth|lead|sample.*|polled|abs.*|turnout|undecided|don.?t know.*|dk.*|blank.*|none.*|no one|margin.*|majority|maj|gov.*|opp.*|client|commission.*|method.*|source|ref.*|area|link|net|bloc.*|by bloc|coalitions?|left.*|right.*|date.*|field ?work.*|ind|independents?|non-?voters|n/?a|others? parties|o(/i)?|response.*)\.?$")
def sondaggi_w(testo_w, W, dal, oggi):
    """[(data, istituto, {partito: valore})], scarti, colonne mancanti, [{colonna senza partito: valore}]. Le righe vengono dalle tabelle nazionali; di uno stesso sondaggio con più scenari vale il primo; con «ns» le quote sono ricalcolate senza indecisi"""
    S = {}; scarti = []; altre = {}; ultima = (dal, set())
    for sez, G in tabelle_w(testo_w):
        if not re.search(W["sez"], sez) or re.search(W.get("no", "$^"), sez): continue
        T = [r for h, r in G if h]; anno = re.findall(r"20\d\d", sez); anno = int(anno[-1]) if anno else None
        if not T: continue
        et = [{r[i][0].strip("[] ") for r in T[:4] if i < len(r)} for i in range(max(map(len, T[:4])))]; col = {}; viste = set(); ns = next((i for i, e in enumerate(et) if W.get("ns") in e), None)
        for i, e in enumerate(et):
            p = [] if e & {"Blocs", "Bloc", "By bloc", "Coalition", "Coalitions"} else [W["col"][x] for x in e if x in W["col"]]
            if p: col[i] = p[0]; viste |= {x for x in e if x in W["col"]}
        d = next((i for i, e in enumerate(et) if any(re.match(r"(?i)(field ?work|date|dates? |last date|publication date|polling period)", x) for x in e)), None); ist = next((i for i, e in enumerate(et) if i != d and any(re.match(r"(?i)(polling (firm|org)|pollster|poll source|firm)", x) for x in e)), None)
        if d is None or ist is None or len(set(col.values())) < 2: continue
        fuori = {i: min(n, key=len) for i, e in enumerate(et) for n in [[x for x in e if re.search(r"[^\W\d_]", x)]] if i not in col and i not in (d, ist, ns) and n and not any(GENERICHE.match(x) for x in e)}
        parti = {i: n for i in col for x in W.get("somme", {}).values() for c, n in x["col"].items() if c in et[i]}
        for h, r in G:
            if h or len(r) < len(et) - 2 or len({c[1] for c in r}) < len(r) * .45: continue            # righe unite: avvenimenti politici
            data = fine_w(r[d][0], anno); nome = r[ist][0]
            if re.search(r"(?i)\belections?\b|referendum|\bresults?\b", nome): continue
            if data is None:
                if any(numero_w(r[i][0]) for i in col if i < len(r)): scarti.append(f"{sez[-20:]}: data «{r[d][0][:24]}» ({nome[:14]})")
                continue
            if data <= dal or data > oggi: continue
            celle = {}
            for i, p in col.items():
                if i < len(r): celle.setdefault(r[i][1], (numero_w(r[i][0]), set()))[1].add(p)
            for i, c in enumerate(r):                                                                  # cella unita anche con un partito fuori scheda: il valore non è di uno solo
                if c[1] in celle and i not in col: celle[c[1]][1].add("")
            v = {}; salta = set(); tot = sum(x or 0 for x, _ in celle.values())
            for x, P in celle.values():
                capo = P & set(W.get("capo", []))
                if len(P) > 1 and len(capo) == 1 and x is not None: v[min(capo)] = v.get(min(capo), 0) + x; salta |= P - capo
                elif len(P) > 1: salta |= P                                                            # un valore unico per più partiti: non è di nessuno
                elif x is not None: v[min(P)] = v.get(min(P), 0) + x
            q = 100 / (100 - ((numero_w(r[ns][0]) or 0) if ns is not None and ns < len(r) else 0)); v = {p: x * q for p, x in v.items() if p not in salta}; somma = tot * q
            if len(v) < 2 or not W.get("min", 55) <= somma <= 101.5: scarti.append(f"{data} {nome[:18]}: somma {somma:.0f}"); continue
            if data > ultima[0]: ultima = (data, viste)                                              # colonne presenti nella tabella più recente
            chiave = (data, re.sub(r"\W+", "", nome.lower())[:12]); S.setdefault(chiave, (nome, v))
            altre.setdefault(chiave, {n: x * q for i, n in fuori.items() if i < len(r) and r[i][1] not in celle for x in [numero_w(r[i][0])] if x is not None} | {"~" + parti[i]: x * q for i in parti if i < len(r) for x in [numero_w(r[i][0])] if x is not None})
    strani = []
    for m in {k[0].isoformat()[:7] for k in S}:                                                        # un valore lontanissimo dagli altri dello stesso mese è un errore di battitura
        K = [k for k in S if k[0].isoformat()[:7] == m]
        for p in set(W["col"].values()):
            x = sorted(S[k][1][p] for k in K if p in S[k][1])
            if len(x) >= 5: strani += [(k, p) for k in K if abs(S[k][1].get(p, x[len(x) // 2]) - x[len(x) // 2]) > 12]
    for k, p in strani:
        if k in S: scarti.insert(0, f"VALORE ANOMALO {k[0]} {S[k][0]}: {p} {S[k][1][p]:.1f}"); del S[k]
    K = sorted(S, key=lambda k: (k[0], S[k][0]))
    return [(k[0], *S[k]) for k in K], scarti, sorted(set(W["col"]) - ultima[1]) if S else sorted(W["col"]), [altre[k] for k in K]
def istituto(n): return re.split(r"\s*[/(]", n)[0].strip() or n
def recenti(S):
    """posizioni dei sondaggi che formano il valore attuale: il più recente di ogni istituto"""
    f = S[-1][0]; g = lambda n: f - datetime.timedelta(n); w = [i for i, x in enumerate(S) if x[0] > g(30)]
    if len(w) < 3: w = [i for i in range(max(0, len(S) - 3), len(S)) if S[i][0] > g(90)]
    return sorted({re.sub(r"\W+", "", istituto(S[i][1]).lower())[:8]: i for i in w}.values())
def valori_attuali(A, k, S, altre):
    st = A.S["paesi"][k]; w = recenti(S); X = [S[i] for i in w]; med = lambda L: sum(L) / len(L); prima = len(A.camb); col = set(st.get("wiki", {}).get("col", {}).values()) | {p for x in st.get("sondaggi_extra", []) for p in x["v"]}
    nuovi = {p["n"]: n1(med(L)) for p in A.p[k]["parties"] for L in [[x[2][p["n"]] for x in X if p["n"] in x[2]]] if L}
    if sum(nuovi.values()) > 101.5 or len(nuovi) < 2: A.segn.append(f"SONDAGGI {k}: somma {sum(nuovi.values()):.1f}, non applicati"); return
    for p in A.p[k]["parties"]:
        if p["n"] in nuovi: A.metti(k, "p", "s", nuovi[p["n"]], dove=p, soglia=SOGLIA["s"], nome=f"{k}.{p['n']}")
        elif p["n"] in col and p.get("s") is not None: A.segn.append(f"SONDAGGI {k}: {p['n']} non compare nei sondaggi recenti; valore lasciato a {p['s']}")
    a, b = min(x[0] for x in X), X[-1][0]; st["ultimo_sondaggio"] = b.isoformat()
    A.p[k]["pollNote"] = st.get("pre", "") + (f"media di {len(X)} istituti, {data_nota(a, b)}" if len(X) > 1 else f"{istituto(X[0][1])}, {data_nota(b, b)}") + st.get("post", "")
    if len(A.camb) > prima: A.fatti["sondaggi"] = A.fatti.get("sondaggi", 0) + 1
    N = {}
    for i in w:
        for c, v in (altre[i] if i < len(altre) else {}).items(): N.setdefault(c, []).append(v)
    for p in A.p[k]["parties"]:
        q = st.get("wiki", {}).get("somme", {}).get(p["n"])
        if q and all("~" + n in N for n in q["col"].values()): p["note"] = q["t"].format(", ".join(f"{n} {it(med(N['~' + n]) + 1e-9)}" for n in q["col"].values()))
    for c, L in sorted(N.items()):
        if c[0] != "~" and len(L) * 2 >= len(w) and med(L) >= (6 if c in st.get("ignora", []) else 3): A.segn.append(f"SONDAGGI {k}: la colonna «{c}» vale {med(L):.1f}% e non è nella scheda. Aggiungi il partito (paesi.json e wiki.col) o inserisci la colonna in stato.json -> paesi.{k}.ignora")
    eta = (A.oggi - b).days
    if st.get("sondaggi_extra") and eta > 60: A.segn.append(f"SONDAGGI {k}: ultimo sondaggio del {b}, inserito a mano. Cercane uno più recente e aggiungilo in stato.json -> paesi.{k}.sondaggi_extra")
    elif eta > 120 and st.get("wiki", {}).get("fermo") != b.isoformat(): A.segn.append(f"SONDAGGI {k}: ultimo sondaggio vecchio ({b}). La pagina «{st.get('wiki', {}).get('p')}» è ancora quella giusta? Se sì, scrivi \"fermo\": \"{b}\" in stato.json -> paesi.{k}.wiki")
def sondaggi_regionali(A, k, testo_w):
    """Belgio: nessuna media nazionale, ma l'ultimo sondaggio di ogni regione sotto ogni partito"""
    st = A.S["paesi"][k]; R = st["regioni"]; dal = datetime.date.fromisoformat(st["ultimo_voto"]); V = {}; chi = {}
    for reg, w in R["tab"].items():
        S, _, mai, _ = sondaggi_w(testo_w, w, dal, A.oggi)
        if not S: A.segn.append(f"SONDAGGI {k}: tabella «{w['sez']}» non trovata; valori lasciati"); return
        if mai: A.segn.append(f"SONDAGGI {k} {reg}: colonne assenti nella tabella più recente {mai}: aggiorna stato.json -> paesi.{k}.regioni")
        V[reg] = {p: n1(v) for p, v in S[-1][2].items()}; chi[reg] = (istituto(S[-1][1]), S[-1][0])
    for p in A.p[k]["parties"]:
        voci = {}
        for reg, v in V.items():
            for n, x in v.items():
                if n.split("~")[0] == p["n"]: voci.setdefault(n.partition("~")[2], []).append(f"{reg} {it(x)}%")
        if voci: p["note"] = "Sondaggi: " + " · ".join((s + ": " if s else "") + (", " if any(voci_ for voci_ in voci if voci_) else " · ").join(x) for s, x in voci.items()) + R.get("coda", {}).get(p["n"], "")
    f = max(d for _, d in chi.values()); A.p[k]["pollNote"] = f"{' e '.join(sorted({n for n, _ in chi.values()}))}, {data_nota(min(d for _, d in chi.values()), f)}: solo dati regionali ({', '.join(V)}), riportati sotto ogni partito"
    if V != R.get("v"): A.fatti["sondaggi"] = A.fatti.get("sondaggi", 0) + 1
    R["v"] = V; st["ultimo_sondaggio"] = f.isoformat()
    if (A.oggi - f).days > 150: A.segn.append(f"SONDAGGI {k}: ultimo sondaggio vecchio ({f})")
def extra_w(s, S=()):
    """sondaggi inseriti a mano, tranne quelli che nel frattempo sono arrivati su Wikipedia"""
    ist = lambda n: re.sub(r"\W+", "", istituto(n).lower())[:8]; X = [(datetime.date.fromisoformat(x["d"]), x["i"], x["v"]) for x in s.get("sondaggi_extra", []) if x["d"] > s["ultimo_voto"]]
    return [x for x in sorted(X, key=lambda x: x[0]) if not any(ist(y[1]) == ist(x[1]) and abs((y[0] - x[0]).days) <= 5 for y in S)]
def passo_storico(A, testi=None):
    W = {k: s.get("wiki") or s.get("regioni") for k, s in A.S["paesi"].items() if s.get("wiki") or s.get("regioni")}; A.H = [x for x in A.H if x["dal"] == A.S["paesi"][x["id"]]["ultimo_voto"]]     # dopo un voto si ricomincia
    prima = {x["id"]: x for x in A.H}; H = {}; cambi = 0
    if testi is None:                                                                                  # una pagina alla volta: le richieste cumulative vengono rifiutate (429)
        testi = {}; restano = list(W); inizio = time.time()
        for giro in range(4):
            for k in list(restano):
                if time.time() - inizio > 330: break
                try: testi[k] = scarica("https://en.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(W[k]["p"].replace(" ", "_")), 30, 1); restano.remove(k)
                except Exception as x:
                    if "404" in str(x): testi[k] = None; restano.remove(k)
                time.sleep(1.5)
            if not restano or time.time() - inizio > 300: break
            time.sleep(25)
        for k in list(testi):                                                                          # pagina spostata: si segue il rinvio una volta
            m = re.match(r"(?i)\s*#redirect\s*\[\[([^\]|#]+)", testi[k] or "")
            if m:
                try: testi[k] = scarica("https://en.wikipedia.org/w/index.php?action=raw&title=" + urllib.parse.quote(m[1].strip().replace(" ", "_")), 30, 2); A.segn.append(f"ANDAMENTO {k}: la pagina ora si chiama «{m[1].strip()}»: aggiorna stato.json -> paesi.{k}.wiki.p")
                except Exception: restano.append(k); testi.pop(k)
        if restano: A.err.append(f"Sondaggi (Wikipedia): non letti {', '.join(restano)}; valori precedenti lasciati, ripeti con --solo storico")
        for k in restano:
            if k in prima: H[k] = prima[k]
        W = {k: w for k, w in W.items() if k not in restano}
    for k, s in A.S["paesi"].items():                                                                  # paesi che hanno solo sondaggi inseriti a mano
        if s.get("sondaggi_extra") and not s.get("wiki"): valori_attuali(A, k, extra_w(s), [])
    for k, w in W.items():
        if "tab" in w:
            if testi.get(k): sondaggi_regionali(A, k, testi[k])
            else: A.segn.append(f"SONDAGGI {k}: pagina Wikipedia «{w['p']}» non trovata; valori lasciati")
            continue
        dal = datetime.date.fromisoformat(A.S["paesi"][k]["ultimo_voto"]); vec = prima.get(k); tieni = lambda m: (A.segn.append(f"ANDAMENTO {k}: {m}"), vec and H.__setitem__(k, vec))
        if not testi.get(k): tieni(f"pagina Wikipedia «{w['p']}» non trovata"); continue
        try: S, scarti, mai, altre = sondaggi_w(testi[k], w, dal, A.oggi)
        except Exception as x: tieni(f"tabelle non lette ({x!r})"); continue
        A.scarti = getattr(A, "scarti", {}); A.scarti[k] = scarti
        if mai: A.segn.append(f"ANDAMENTO {k}: colonne assenti nella tabella più recente {mai}: aggiorna stato.json -> paesi.{k}.wiki.col")
        if len(scarti) > 3 + len(S) * .05 or any("ANOMALO" in x for x in scarti): A.segn.append(f"ANDAMENTO {k}: {len(scarti)} righe scartate, per esempio {scarti[:3]}. Se la tabella è giusta non serve fare nulla")
        agg = extra_w(A.S["paesi"][k], S)
        if agg: Z = sorted([(x, y) for x, y in zip(S, altre)] + [(x, {}) for x in agg], key=lambda z: z[0][0]); S = [x for x, _ in Z]; altre = [y for _, y in Z]
        if S and len(S) < 3 and not vec: valori_attuali(A, k, S, altre)                                 # troppo pochi per un andamento, abbastanza per un valore
        if not S and A.S["paesi"][k].get("ultimo_sondaggio", "") <= dal.isoformat():                     # si è appena votato: i sondaggi di prima non valgono più
            for p in A.p[k]["parties"]: p["s"] = None
            A.p[k]["pollNote"] = f"nessuna rilevazione dopo il voto del {dal.day} {MESI_L[dal.month-1]} {dal.year}"
        if len(S) < 3: vec and tieni(f"solo {len(S)} sondaggi dopo l'ultimo voto"); continue
        if vec and len(S) < sum(vec["n"]) * .9: tieni(f"solo {len(S)} sondaggi, erano {sum(vec['n'])}: valori precedenti lasciati"); continue
        a, b = S[0][0], S[-1][0]; t = [f"{m // 12}-{m % 12 + 1:02d}" for m in range(a.year * 12 + a.month - 1, b.year * 12 + b.month)]; gr = {m: [v for d, _, v in S if d.isoformat()[:7] == m] for m in t}
        nomi = [p["n"] for p in A.p[k]["parties"] if p["n"] in set(w["col"].values())]; med = lambda L: n1(sum(L) / len(L)) if L else None
        x = {"id": k, "dal": dal.isoformat(), "al": b.isoformat(), "url": "https://en.wikipedia.org/wiki/" + urllib.parse.quote(w["p"].replace(" ", "_")), "t": t, "n": [len(gr[m]) for m in t], "v": {p: [med([v[p] for v in gr[m] if p in v]) for m in t] for p in nomi}}
        if w.get("nota"): x["nota"] = w["nota"]
        if vec:                                                             # i mesi già pubblicati cambiano poco: un salto è un errore o un vandalismo
            salti = [f"{p} {m}: {o} -> {v}" for p in nomi if p in vec["v"] for m, o, n in zip(vec["t"], vec["v"][p], vec["n"]) for v in [dict(zip(t, x["v"][p])).get(m)] if o is not None and n >= 4 and (v is None or abs(v - o) > 3)]
            if salti: tieni("mesi passati cambiati molto, valori precedenti lasciati: " + "; ".join(salti[:4])); continue
        H[k] = x; cambi += x != vec; valori_attuali(A, k, S, altre)
    if cambi: A.fatti["storico"] = cambi
    A.H = [H[c["id"]] for c in A.P if c["id"] in H]
def verifica_storico(A):
    E = []
    for k, s in A.S["paesi"].items():
        noti = set(s.get("wiki", {}).get("col", {}).values()) | {p for x in s.get("sondaggi_extra", []) for p in x["v"]} | {n.split("~")[0] for w in s.get("regioni", {}).get("tab", {}).values() for n in w["col"].values()} | set(s.get("nonril", []))
        for p in A.p[k]["parties"]:
            if p["n"] not in noti: E.append(f"{k}: {p['n']} non è collegato a nessun sondaggio: aggiungilo in stato.json -> paesi.{k}.wiki.col, oppure in nonril se nessuno lo rileva")
        via = set(s.get("wiki", {}).get("col", {}).values()) - {p["n"] for p in A.p[k]["parties"]}
        if via: E.append(f"stato.json {k}: wiki.col cita partiti che non sono nella scheda: {sorted(via)}")
    for x in A.H:
        k = x["id"]; n = len(x["t"]); nomi = {p["n"] for p in A.p[k]["parties"]}
        if x["dal"] != A.S["paesi"][k]["ultimo_voto"]: E.append(f"storico {k}: parte dal {x['dal']}, ultimo voto {A.S['paesi'][k]['ultimo_voto']}")
        if n != len(x["n"]) or any(len(v) != n for v in x["v"].values()) or x["t"] != sorted(set(x["t"])) or x["al"][:7] != x["t"][-1] or not x["n"][-1]: E.append(f"storico {k}: mesi e valori non combaciano")
        if set(x["v"]) - nomi or len(x["v"]) < 2: E.append(f"storico {k}: partiti {sorted(set(x['v']) - nomi)}")
        if any(v is not None and not 0 <= v <= 80 for V in x["v"].values() for v in V) or any(sum(V[i] or 0 for V in x["v"].values()) > 106 for i in range(n)): E.append(f"storico {k}: valori fuori scala")
    return E

# ---------------- tabelle annuali senza API: si segnala solo se cambiano
def passo_fonti(A):
    def uno(n):
        try:
            h = scarica(FONTI[n]); t = re.search(r"(?s)<table.*?</table>", h)
            x = re.sub(r"\s+", " ", testo(t[0])); return n, hashlib.sha256(x.encode()).hexdigest()[:16]
        except Exception as x: A.err.append(f"{n}: {x}"); return n, None
    with ThreadPoolExecutor(4) as ex:
        for n, f in ex.map(uno, FONTI):
            if f and A.S["fonti"].get(n) is None: A.S["fonti"][n] = f
            elif f and A.S["fonti"][n] != f: A.segn.append(f"TABELLA {n} cambiata: confronta i valori con {FONTI[n]}, poi --conferma-fonti"); A.S.setdefault("fonti_nuove", {})[n] = f

# ---------------- Consiglio UE
UE27 = [k for k in PAESI if k not in EXTRA]
def passo_consiglio(A):
    """Pesi di voto: popolazione residente al 1° gennaio (Eurostat demo_urespop). Quella dell'anno Y vale per i voti dell'anno Y+1, dopo una decisione del Consiglio.
    I pesi già adottati (src compilato) non si toccano più, anche se Eurostat rivede i dati; quelli nuovi restano provvisori (src vuoto) finché non si trova la decisione."""
    try:
        D = regionale("demo_urespop", str(A.oggi.year - 2))[0]; D["DE"] = D.get("DE_TOT") or D.get("DE") or {}; W = A.K["pesi"]
        y = max((a for a in D["DE"] if all(D.get(k, {}).get(a) for k in UE27)), default=None)
        if y is None: raise RuntimeError("nessun anno con tutti i 27 paesi")
        nuovo = int(y) + 1; ultimo_w = W[-1]; provv = not ultimo_w["src"]
        if nuovo > ultimo_w["anno"] or (nuovo == ultimo_w["anno"] and provv):
            p = {k: int(D[k][y]) for k in UE27}; prima = (W[-2] if provv and len(W) > 1 else ultimo_w)["p"]
            salti = [k for k in UE27 if abs(p[k] / prima[k] - 1) > .08 and f"CO.{k}" not in A.acc]
            if salti: A.segn.append(f"CONSIGLIO: popolazione {y} molto diversa dalla precedente per {', '.join(salti)}. Non applicata: controlla la fonte, poi eventualmente --accetta {','.join('CO.' + k for k in salti)}"); return
            p = {k: p[k] for k in sorted(p, key=p.get, reverse=True)}; riga = {"anno": nuovo, "dal": f"{nuovo}-01-01", "src": "", "p": p}
            if nuovo > ultimo_w["anno"]: W.append(riga); A.fatti["consiglio"] = nuovo
            elif ultimo_w["p"] != p: W[-1] = riga; A.fatti["consiglio"] = nuovo
            A.K["pesi"] = [w for i, w in enumerate(W) if i == len(W) - 1 or W[i + 1]["dal"] > A.oggi.isoformat()]     # via i pesi già superati, restano quelli di oggi
        if not A.K["pesi"][-1]["src"]: A.segn.append(f"CONSIGLIO: pesi di voto {A.K['pesi'][-1]['anno']} ancora provvisori, totale {sum(A.K['pesi'][-1]['p'].values())}. Cerca la decisione del Consiglio che modifica l'allegato III del regolamento interno; se il totale coincide, scrivine il numero in src")
    except Exception as x: A.err.append(f"Pesi di voto nel Consiglio (Eurostat): {type(x).__name__} {x}")
def verifica_consiglio(A):
    E = []; K = A.K; W = K["pesi"]; ue = set(UE27)
    for w in W:
        if set(w["p"]) != ue or not all(isinstance(v, int) and 3e5 < v < 1e8 for v in w["p"].values()) or not 4.2e8 < sum(w["p"].values()) < 5e8: E.append(f"consiglio: pesi {w['anno']} incompleti o fuori intervallo")
        if w["dal"] != f"{w['anno']}-01-01": E.append(f"consiglio: data dei pesi {w['anno']}")
    if [w["anno"] for w in W] != sorted({w["anno"] for w in W}) or W[0]["dal"] > A.oggi.isoformat(): E.append("consiglio: nessun peso valido per oggi o anni fuori ordine")
    if K["chi"][0]["id"] != "tutti" or any(set(x["fuori"]) - ue for x in K["chi"]) or any(set(g["p"]) - ue or not g["p"] for g in K["gruppi"]): E.append("consiglio: sigle sbagliate in chi o gruppi")
    for v in K["voti"]:
        no, a = set(v["no"]), set(v["ast"])
        if (no | a) - ue or no & a or not re.fullmatch(r"\d{4}-\d\d-\d\d", v["d"]) or v["d"] > A.oggi.isoformat() or not 0 < v["allora"] < 100 or not v["x"]: E.append(f"consiglio: voto {v['id']}")
    ids = [x["id"] for f in ("chi", "gruppi", "voti") for x in K[f]]
    if len(ids) != len(set(ids)): E.append("consiglio: codici ripetuti")
    return E

def agenda(A):
    for x in A.S["agenda"]:
        g = (datetime.date.fromisoformat(x["d"]) - A.oggi).days
        if g <= 7 and not x.get("fatto"): A.segn.append(f"AGENDA {x['d']} ({'passato' if g < 0 else 'tra ' + str(g) + ' giorni'}): {x['t']}")

def novita(A):
    F = A.fatti; b = []
    if F.get("sondaggi"): b.append(f"sondaggi in {F['sondaggi']} paesi" if F["sondaggi"] > 1 else "sondaggi in un paese")
    for a, l in (("disoccupazione", "disoccupazione a {}"), ("debito trimestrale", "debito a {}"), ("salari minimi", "salari minimi del {}"), ("fisco", "pressione fiscale {}"), ("spesa", "conti pubblici {}"), ("cofog", "spesa per funzione {}"), ("occupazione", "occupazione {}"), ("cuneo", "cuneo fiscale {}"), ("popolazione", "popolazione al {}"), ("PIL FMI", "PIL {}"),
                 ("consiglio", "pesi di voto {} nel Consiglio UE"), ("casa.aff", "affitti nelle capitali {}"), ("casa.hpr", "prezzi delle case {}"), ("casa.can", "canoni d'affitto {}"), ("casa.eta", "età di uscita da casa {}"), ("casa.gen", "giovani che vivono con i genitori {}"), ("casa.sov", "costo della casa per i giovani {}"), ("casa.dis", "disoccupazione sotto i 30 anni {}"), ("vita.ppa", "prezzi e potere d'acquisto {}"), ("vita.med", "redditi {}"), ("vita.net", "stipendi netti {}"), ("vita.arope", "povertà ed esclusione {}"), ("vita.sat", "soddisfazione per la vita {}"), ("vita.lex", "speranza di vita {}"), ("vita.ele", "prezzi dell'elettricità del {}"), ("reg.red", "redditi delle regioni {}"), ("reg.pil", "PIL delle regioni {}"), ("reg.pov", "povertà nelle regioni {}"), ("reg.dis", "disoccupazione nelle regioni {}"), ("reg.vit", "speranza di vita nelle regioni {}"), ("cong.inf", "inflazione di {}"), ("cong.pil", "PIL del {}"), ("cong.ren", "rendimenti a 10 anni di {}")):
        if a in F: b.append(l.format(F[a]))
    N = A.M["novita"]; oggi = A.oggi.isoformat()
    if b and N and N[0]["d"] == oggi and N[0]["t"].startswith("Aggiornati: "):                          # seconda esecuzione nello stesso giorno: si completa la riga
        gia = N[0]["t"][12:-1].split(", "); N[0]["t"] = "Aggiornati: " + ", ".join(gia + [x for x in b if x not in gia]) + "."
    elif b: A.M["novita"] = ([{"d": oggi, "t": "Aggiornati: " + ", ".join(b) + "."}] + N)[:10]

# ---------------- verifica
def verifica(base):
    A = Agg(base); E = []; ep = {"PPE", "SD", "RE", "ECR", "PFE", "ESN", "NI", "ND", "IND", "VER", "SIN"}; hexa = re.compile(r"#[0-9A-Fa-f]{6}$")
    if set(A.p) != set(PAESI) or set(A.e) != set(PAESI) | {"UE"}: E.append("mancano paesi")
    for x in json.dumps([A.P, A.E, A.M, A.V, A.R, A.C, A.H, A.K, A.Z], ensure_ascii=False).split('"'):
        if "<" in x or ">" in x: E.append("markup nel testo: " + x[:60])
    for k, c in A.p.items():
        for f in ("name", "capital", "pop", "gdp", "system", "hos", "hog", "ruling", "status", "gov", "govNote", "election", "next", "pollNote", "parties", "desc"):
            if not c.get(f): E.append(f"{k}: manca {f}")
        if not hexa.match(c["ruling"]["c"]) or c["ruling"]["ep"] not in ep: E.append(f"{k}: ruling {c['ruling']}")
        for p in c["parties"]:
            if not hexa.match(p["c"]) or set(p["ep"].split("+")) - ep: E.append(f"{k}: partito {p['n']} {p['c']} {p['ep']}")
            for f in ("e", "s"):
                if p.get(f) is not None and not (isinstance(p[f], (int, float)) and 0 <= p[f] <= 80): E.append(f"{k}: {p['n']}.{f} = {p[f]}")
        for g in c["gov"]:
            if set(g[1].split("+")) - ep: E.append(f"{k}: governo {g}")
        for f in ("e", "s"):
            if sum(p.get(f) or 0 for p in c["parties"]) > 100.6: E.append(f"{k}: somma {f} oltre 100")
        if c["status"]["k"] not in ("ok", "warn", "crit", "vote"): E.append(f"{k}: status")
    lim = {"tot": (15, 65), "sp": (4, 32), "hea": (1, 12), "edu": (1.5, 9), "eco": (1, 15), "int": (0, 9), "bal": (-15, 20), "debt": (10, 200), "def": (0, 8), "emp": (50, 95), "fem": (45, 95), "une": (1, 25), "yth": (3, 50)}
    for k, x in A.e.items():
        d = abs(x["t"]["ind"] + x["t"]["dir"] + x["t"]["ssc"] - x["t"]["tot"])
        if d > .7: E.append(f"{k}: componenti fiscali distanti {d:.1f} dal totale")
        for g in "tsl":
            for f, v in x[g].items():
                if f in lim and v is not None and not lim[f][0] <= v <= lim[f][1]: E.append(f"{k}.{g}.{f} = {v} fuori intervallo")
                if f in lim and v is None: E.append(f"{k}.{g}.{f} vuoto")
        if k != "UE" and (x["l"].get("mw") is None) and not x["l"].get("mwNote"): E.append(f"{k}: salario minimo senza nota")
    return E + verifica_vita(A) + verifica_analisi(A) + verifica_congiuntura(A) + verifica_storico(A) + verifica_casa(A) + verifica_consiglio(A)

# ---------------- prove: ogni frase sui sondaggi resta legata ai valori che la rendono vera
#  {"k": paese, "f": pezzo di testo da ritrovare nella scheda, "primo": partito}                    il partito è in testa
#  {"k", "f", "ordine": [partiti]}                                                                  i partiti sono in quest'ordine
#  {"k", "f", "piu": [partiti], "meno": [partiti], "tra": [minimo, massimo]}                        la somma, meno gli altri, sta tra i due valori (null = nessun limite)
#  {"k", "f", "scade": "AAAA-MM-GG"}                                                                dato con una data propria: da rinnovare entro quel giorno
def testi_paese(c): return [("govNote", c["govNote"])] + [(f"desc[{i}]", x) for i, x in enumerate(c["desc"])] + [(f"nota {p['n']}", p["note"]) for p in c["parties"] if p.get("note")]
def frasi_di(x): return re.split(r'(?<=[.!?])\s+(?=[A-ZÀÈÉÌÒÙ«"(])', x)
def prove_frasi(A):
    """Avvisi: frasi sui sondaggi smentite dai valori di oggi, prove senza più la frase, frasi sui sondaggi senza prova."""
    out = []; coperte = {}
    for q in A.S.get("prove", []):
        c = A.p.get(q["k"]); s = {p["n"]: p.get("s") for p in c["parties"]} if c else {}
        if "reg" in q: s = A.S["paesi"][q["k"]]["regioni"]["v"].get(q["reg"], {})
        fr = next((y for _, x in testi_paese(c) for y in frasi_di(x) if q["f"] in y), None) if c else None
        if fr is None: out.append(f"AVVISO {q['k']}: la prova «{q['f']}» non trova più la frase. Aggiorna o togli la prova in stato.json -> prove"); continue
        coperte.setdefault(q["k"], set()).add(fr); usati = [*q.get("piu", []), *q.get("meno", []), *q.get("ordine", []), *([q["primo"]] if "primo" in q else [])]
        senza = [n for n in usati if s.get(n) is None]
        if senza: out.append(f"AVVISO {q['k']}: «{q['f']}» si basa su {', '.join(senza)}, che non ha più un valore nei sondaggi"); continue
        vero = True; ora = ", ".join(f"{n} {it(s[n])}" for n in usati)
        if "primo" in q: vero = s[q["primo"]] == max(v for v in s.values() if v is not None); ora = ", ".join(f"{n} {it(v)}" for n, v in sorted(((n, v) for n, v in s.items() if v is not None), key=lambda z: -z[1])[:3])
        if "ordine" in q: v = [s[n] for n in q["ordine"]]; vero = vero and all(a > b for a, b in zip(v, v[1:]))
        if "tra" in q:
            x = round(sum(s[n] for n in q.get("piu", [])) - sum(s[n] for n in q.get("meno", [])), 2); lo, hi = q["tra"]; vero = vero and (lo is None or x >= lo) and (hi is None or x <= hi)
            ora += (f"; il conto dà {it(x)}" if len(q.get("piu", []) + q.get("meno", [])) > 1 else "") + f", attesi {'fino a ' + it(hi) if lo is None else 'da ' + it(lo) + ' in su' if hi is None else it(lo) + '–' + it(hi)}"
        if "scade" in q and q["scade"] < A.oggi.isoformat(): vero = False; ora = f"dato da rinnovare entro il {q['scade']}"
        if not vero: out.append(f"AVVISO {q['k']}: «{fr if len(fr) <= 150 else '…' + q['f'] + '…'}» non è più vera: {ora}")
    for k, c in A.p.items():
        for dove, x in testi_paese(c):
            for fr in frasi_di(x):
                if re.search(r"sondagg|Supermedia|Harris Interactive", fr) and re.search(r"\d|prim[oa]|testa|davanti|second|crescono|scesi|sotto", fr) and fr not in coperte.get(k, ()) and not dove.startswith("nota"): out.append(f"AVVISO {k} {dove}: frase sui sondaggi senza prova: «{fr[:150]}»")
    return out

MAX_PAROLE = 30
def frasi_lunghe(A):
    """Avvisi di lettura sui testi di paesi.json, economia.json e consiglio.json. Non sono errori. Un numero come 44,6 conta come una parola."""
    out = []
    def guarda(x, dove):
        if isinstance(x, dict):
            for f, v in x.items(): guarda(v, f"{dove}.{f}")
        elif isinstance(x, list):
            for i, v in enumerate(x): guarda(v, f"{dove}[{i}]")
        elif isinstance(x, str):
            for fr in re.split(r'(?<=[.!?])\s+(?=[A-ZÀÈÉÌÒÙ«"(])', x):
                n = len(re.findall(r"\d+(?:[.,]\d+)*|[^\W_]+", fr))
                if n > MAX_PAROLE: out.append(f"AVVISO {dove}: frase di {n} parole: «{fr if len(fr) <= 110 else fr[:110].rsplit(' ', 1)[0] + '…'}»")
    for r in A.P + A.E + A.K["chi"] + A.K["voti"]: guarda(r, r["id"])
    return out

def main():
    arg = sys.argv[1:]; base = arg[0]; val = lambda n: arg[arg.index(n) + 1].split(",") if n in arg else []
    if "--verifica" in arg:
        E = verifica(base); print("\n".join(E) or "verifica superata: 31 paesi, nessun errore")
        A = Agg(base); L = frasi_lunghe(A); print("\n".join(L) or f"nessuna frase oltre {MAX_PAROLE} parole")
        L = prove_frasi(A); print("\n".join(L) or f"{len(A.S.get('prove', []))} prove sulle frasi: tutte vere"); sys.exit(1 if E else 0)
    if "--conferma" in arg or "--conferma-fonti" in arg:
        A = Agg(base)
        for k in val("--conferma"): A.S["paesi"][k].update(A.S.get("da_confermare", {}).pop(k, {}))
        if "--conferma-fonti" in arg: A.S["fonti"].update(A.S.pop("fonti_nuove", {}))
        A.salva(); print("registrato"); return
    if "--solo" in arg:                                                                                   # ripete singoli passi, per esempio --solo storico
        A = Agg(base, val("--accetta"))
        for f in val("--solo"): globals()["passo_" + f](A)
        if A.camb or A.camb_v or A.camb_r or A.fatti: novita(A)
        A.salva(); print("\n".join([f"- segnalazione: {x}" for x in A.segn] + [f"- fonte non letta: {x}" for x in A.err] + [f"- aggiornato: {k} {v}" for k, v in A.fatti.items()]) or "nessun cambiamento"); return
    A = Agg(base, val("--accetta")); A.S["da_confermare"] = {}; t0 = time.time()
    with ThreadPoolExecutor(2) as ex:                    # Eurostat prima di OCSE: i periodi dipendono da Eurostat
        f1 = ex.submit(lambda: (passo_eurostat(A), passo_extra(A), passo_vita(A), passo_serie(A), passo_regioni(A), passo_congiuntura(A), passo_casa(A), passo_consiglio(A))); f2 = ex.submit(lambda: (passo_wikipedia(A), passo_fonti(A), passo_storico(A)))
        for f in (f1, f2): f.result()
    if not A.S["da_confermare"]: A.S.pop("da_confermare")
    agenda(A)
    if A.camb or A.camb_v or A.camb_r or A.fatti: novita(A)
    if len(A.err) < 12: A.M["aggiornato"] = A.oggi.isoformat()
    A.S["ultimo_giro"] = datetime.datetime.now().isoformat(timespec="minutes")   # traccia di ogni esecuzione
    A.salva(); V = verifica(base); L = frasi_lunghe(A); F = prove_frasi(A)
    R = [f"# Rapporto {A.oggi} ({time.time()-t0:.0f} s)", f"\n## Valori cambiati: {len(A.camb)}"] + [f"- {n}: {o} -> {v}" for _, n, o, v in A.camb] + \
        [f"\n## Tenore di vita, valori cambiati per voce: {sum(A.camb_v.values())}"] + [f"- {f}: {n} paesi" for f, n in sorted(A.camb_v.items())] + \
        [f"\n## Serie storiche, regioni e casa, valori cambiati per voce: {sum(A.camb_r.values())}"] + [f"- {f}: {n}" for f, n in sorted(A.camb_r.items())] + \
        [f"\n## Segnalazioni da valutare: {len(A.segn)}"] + [f"- {x}" for x in A.segn] + [f"\n## Testi che citano un valore cambiato: {len(A.testi)}"] + [f"- {x}" for x in A.testi] + \
        [f"\n## Frasi sui sondaggi da correggere: {len(F)}"] + [f"- {x}" for x in F] + \
        [f"\n## Fonti non lette: {len(A.err)}"] + [f"- {x}" for x in A.err] + [f"\n## Verifica: {'errori ' + str(len(V)) if V else 'superata'}"] + [f"- {x}" for x in V] + \
        [f"\n## Frasi oltre {MAX_PAROLE} parole, da spezzare: {len(L)}"] + [f"- {x}" for x in L]
    open(os.path.join(base, "rapporto.md"), "w", encoding="utf-8").write("\n".join(R) + "\n"); print("\n".join(R))
if __name__ == "__main__": main()
