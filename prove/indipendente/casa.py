"""Ricalcola la vista «Casa e giovani» dai file grezzi di Eurostat e OCSE.

Non usa aggiorna.py: legge le risposte originali in prove/grezzi, rifà i conti da zero
e li confronta con prove/dati/casa.json. I valori ottenuti finiscono in
prove/attesi/casa.json, che la prova nel browser confronta con ciò che la pagina mostra.

Uso: python3 prove/indipendente/casa.py        (serve numpy)
"""

import csv
import json
import sys
from pathlib import Path

import numpy as np

PROVE = Path(__file__).resolve().parents[1]
GREZZI, DATI, ATTESI = PROVE / "grezzi", PROVE / "dati", PROVE / "attesi"

PAESI = (
    "IT DE FR ES PT UK IE BE NL LU AT CH NO IS SE DK FI EE LV LT PL CZ SK HU SI HR GR RO BG MT CY"
).split()
ENTRATI_DAL_2004 = set("PL CZ SK HU SI HR RO BG EE LV LT MT CY".split())
CODICE = {"UE": "EU27_2020", "GR": "EL"}  # Eurostat usa sigle diverse
OCSE = {"UK": "GBR", "CH": "CHE", "NO": "NOR", "IS": "ISL"}
ANNI = [str(a) for a in range(2015, 2026)]
PERMUTAZIONI = 20_000

# misura: (tabella Eurostat, anno di riferimento, filtri)
SEMPLICI = {
    "eta": ("yth_demo_030", "2025", {"sex": "T"}),
    "etaF": ("yth_demo_030", "2025", {"sex": "F"}),
    "etaM": ("yth_demo_030", "2025", {"sex": "M"}),
    "gen": ("ilc_lvps08", "2025", {"age": "Y25-34", "sex": "T"}),
    "prop": ("ilc_lvps05", "2025", {"tenure": "OWN_NL", "age": "Y55-64"}),
    "sov": ("ilc_lvho07a", "2025", {"age": "Y15-29"}),
    "sovT": ("ilc_lvho07a", "2025", {"age": "TOTAL"}),
    "ovc": ("ilc_lvho05a", "2025", {"age": "Y15-29"}),
    "ovcT": ("ilc_lvho05a", "2025", {"age": "TOTAL"}),
    "neet": ("edat_lfse_20", "2025", {"age": "Y15-29"}),
    "dis": ("une_rt_a", "2025", {"age": "Y15-29"}),
    "disT": ("une_rt_a", "2025", {"age": "Y15-74"}),
    "tmp": ("lfsi_pt_a", "2025", {"age": "Y15-29", "wstatus": "EMP_TEMP", "unit": "PC_SAL"}),
    "tmpT": ("lfsi_pt_a", "2025", {"age": "Y15-64", "wstatus": "EMP_TEMP", "unit": "PC_SAL"}),
    "laur": ("sdg_04_20", "2025", {}),
    "figlio": ("demo_find", "2024", {}),
}
FATTORI = ("prop", "quota", "sov", "laur", "dis", "neet", "tmp", "hpr", "aic")
STESSO_ANNO = {"etaF": "eta", "etaM": "eta", "sovT": "sov", "ovcT": "ovc", "disT": "dis", "tmpT": "tmp"}
TOLLERANZA = {"pay": 0.5, "affp": 5}  # la pagina arrotonda all'unità e alla decina


def leggi_json(percorso):
    return json.loads(percorso.read_text(encoding="utf-8"))


def eurostat(tabella, **filtri):
    """Legge un file JSON-stat e restituisce {territorio: {anno: valore}}."""
    d = leggi_json(GREZZI / f"{tabella}.json")
    nomi, misure = d["id"], d["size"]
    voci = []
    for nome in nomi:
        indice = d["dimension"][nome]["category"]["index"]
        voci.append(sorted(indice, key=indice.get))
    territorio = "geo" if "geo" in nomi else "cities"
    serie = {}
    for posizione, valore in d["value"].items():
        resto, chiave = int(posizione), {}
        for nome, categorie, misura in zip(reversed(nomi), reversed(voci), reversed(misure)):
            chiave[nome] = categorie[resto % misura]
            resto //= misura
        if all(chiave.get(k) == v for k, v in filtri.items()):
            serie.setdefault(chiave[territorio], {})[chiave["time"]] = valore
    return serie


def ocse():
    """Prezzi e canoni delle case fuori dall'UE: {paese: {misura: {anno: valore}}}."""
    tabella = {}
    with open(GREZZI / "ocse_prezzi_case.csv", encoding="utf-8") as f:
        for r in csv.DictReader(f):
            if r["OBS_VALUE"]:
                paese = tabella.setdefault(r["REF_AREA"], {})
                paese.setdefault(r["MEASURE"], {})[r["TIME_PERIOD"]] = float(r["OBS_VALUE"])
    return tabella


def calcola_valori(vita):
    attesi = {p: {} for p in ["UE", *PAESI]}
    anni = {p: {} for p in attesi}

    # indicatori sociali: l'ultimo anno disponibile, purché non più vecchio di tre anni
    for misura, (tabella, anno, filtri) in SEMPLICI.items():
        serie = eurostat(tabella, **filtri)
        for p in attesi:
            valori = serie.get(CODICE.get(p, p), {})
            validi = [a for a in valori if int(anno) - 3 <= int(a) <= int(anno) and valori[a] is not None]
            if validi:
                anni[p][misura] = max(validi)
                attesi[p][misura] = valori[max(validi)]

    # paga oraria mediana sotto i 30 anni, in % di quella di tutti i dipendenti
    giovani = eurostat("earn_ses_pub2a", age="Y_LT30", unit="EUR")
    tutti = eurostat("earn_ses_pub2a", age="TOTAL", unit="EUR")
    for p in attesi:
        a = giovani.get(CODICE.get(p, p), {}).get("2022")
        b = tutti.get(CODICE.get(p, p), {}).get("2022")
        if a and b:
            attesi[p]["pay"], anni[p]["pay"] = a / b * 100, "2022"

    # affitti nelle capitali (per i Paesi Bassi Eurostat rileva L'Aia)
    uno, due = (eurostat("prc_colc_rents", building=t) for t in ("FLAT1", "FLAT2"))
    metri = eurostat("prc_colc_surf", building="FLAT1")
    for p in PAESI:
        citta = "NL_DEL" if p == "NL" else CODICE.get(p, p) + "_CAP"
        a, b, stipendio = uno[citta], due[citta], vita[p]["netE"]
        attesi[p].update(
            aff=a["2026"], aff2=b["2026"], affn=a["2025"], aff2n=b["2025"], m2=metri[citta]["2026"],
            quota=a["2025"] / stipendio * 100,
            quota2=b["2025"] / 2 / stipendio * 100,
            affpE=a["2025"],
            affp=a["2025"] / vita[p]["pli"] * 100,  # a parità di potere d'acquisto
        )

    # prezzi reali, canoni reali e rapporto tra prezzi e redditi, 2015-2025
    prezzi = eurostat("tipsho10", unit="I15_A_AVG")
    redditi = eurostat("tipsho60", unit="PTIR_LT_AVG")
    canoni = eurostat("prc_hicp_ainr", coicop18="CP041")
    inflazione = eurostat("prc_hicp_ainr", coicop18="TOTAL")
    fuori = ocse()
    for p in attesi:
        k, o = CODICE.get(p, p), fuori.get(OCSE.get(p), {})
        if k in prezzi:
            attesi[p]["hpr"] = [prezzi[k][a] for a in ANNI]
        elif o:
            attesi[p]["hpr"] = [o["RHP"][a] for a in ANNI]
        if k in redditi:
            attesi[p]["pti"] = [redditi[k][a] for a in ANNI]
        elif "HPI_YDH_AVG" in o:
            attesi[p]["pti"] = [o["HPI_YDH_AVG"].get(a) for a in ANNI]
        if all(a in canoni.get(k, {}) for a in ANNI):
            c, i = canoni[k], inflazione[k]
            attesi[p]["can"] = [c[a] / c["2015"] / (i[a] / i["2015"]) * 100 for a in ANNI]
        elif o:  # stesso deflatore dei prezzi reali: HPI / RHP
            attesi[p]["can"] = [o["RPI"][a] * o["RHP"][a] / o["HPI"][a] for a in ANNI]
    return attesi, anni


def ranghi(x):
    """Ranghi medi: i valori uguali ricevono la media delle loro posizioni."""
    x = np.asarray(x, float)
    return np.array([(np.sum(x < v) + np.sum(x <= v) - 1) / 2 for v in x])


def spearman(x, y):
    return float(np.corrcoef(ranghi(x), ranghi(y))[0, 1])


def valore_p(x, y, caso):
    """Test di permutazione a due code: quanto spesso il caso dà un legame così forte."""
    a, b = ranghi(x) - np.mean(ranghi(x)), ranghi(y) - np.mean(ranghi(y))
    a, b = a / np.linalg.norm(a), b / np.linalg.norm(b)
    osservato = abs(a @ b)
    forti = sum(abs(a @ caso.permutation(b)) >= osservato - 1e-9 for _ in range(PERMUTAZIONI))
    return float((forti + 1) / (PERMUTAZIONI + 1))


def parziale(x, y, z):
    """Correlazione tra x e y a parità di z."""
    xy, xz, yz = spearman(x, y), spearman(x, z), spearman(y, z)
    return (xy - xz * yz) / ((1 - xz**2) * (1 - yz**2)) ** 0.5


def correlazioni(casa, vita):
    """Nove fattori per due misure, sui valori arrotondati che la pagina mostra."""

    def fattore(p, f):
        if f == "aic":  # consumi pro capite a parità di potere d'acquisto
            return vita[p].get("aic")
        if f == "hpr":
            return round(casa[p]["hpr"][-1] - 100, 1) if "hpr" in casa[p] else None
        return casa[p].get(f)

    caso = np.random.default_rng(5)
    legami = []
    for g in ("eta", "gen"):
        for f in FATTORI:
            chi = [p for p in PAESI if fattore(p, f) is not None and casa[p].get(g) is not None]
            x, y, z = ([h(p) for p in chi] for h in (
                lambda p: fattore(p, f), lambda p: casa[p][g], lambda p: vita[p]["aic"]))
            est = [i for i, p in enumerate(chi) if p in ENTRATI_DAL_2004]
            ovest = [i for i, p in enumerate(chi) if p not in ENTRATI_DAL_2004]
            gruppo = lambda indici: spearman([x[i] for i in indici], [y[i] for i in indici])
            legami.append({
                "g": g, "f": f, "n": len(chi), "r": spearman(x, y), "p": valore_p(x, y, caso),
                "par": None if f == "aic" else parziale(x, y, z),
                "e": gruppo(est), "w": gruppo(ovest), "ne": len(est),
            })

    # correzione di Holm: soglia sempre meno severa, ci si ferma al primo legame che non passa
    regge = True
    for i, legame in enumerate(sorted(legami, key=lambda m: m["p"])):
        regge = regge and legame["p"] <= 0.05 / (len(legami) - i)
        legame["holm"] = regge
    return legami


def confronta(attesi, anni, casa, periodi):
    """Conta le differenze tra i valori ricalcolati e quelli pubblicati."""
    prove, errori = 0, []

    def vicini(a, b, tolleranza):
        return (a is None) == (b is None) and (a is None or abs(a - b) <= tolleranza)

    for p in attesi:
        for f in set(attesi[p]) | set(casa[p]) - {"id", "anni", "src"}:
            a, b, tolleranza = attesi[p].get(f), casa[p].get(f), TOLLERANZA.get(f, 0.0501)
            prove += 1
            if a is None or b is None:
                errori.append(f"{p}.{f}: atteso {a}, pubblicato {b}")
            elif isinstance(b, list):
                if len(a) != len(b) or not all(vicini(u, w, tolleranza) for u, w in zip(a, b)):
                    errori.append(f"{p}.{f}: serie diversa")
            elif not vicini(a, b, tolleranza):
                errori.append(f"{p}.{f}: atteso {a}, pubblicato {b}")
            if f in anni[p]:
                prove += 1
                pubblicato = casa[p].get("anni", {}).get(f, periodi[STESSO_ANNO.get(f, f)])
                if anni[p][f] != pubblicato:
                    errori.append(f"{p}.{f}: anno {anni[p][f]}, pubblicato {pubblicato}")
    return prove, errori


def main():
    vita = {r["id"]: r for r in leggi_json(DATI / "vita.json")}
    casa = {r["id"]: r for r in leggi_json(DATI / "casa.json")["v"]}
    periodi = leggi_json(DATI / "meta.json")["periodi"]["casa"]

    attesi, anni = calcola_valori(vita)
    prove, errori = confronta(attesi, anni, casa, periodi)
    legami = correlazioni(casa, vita)

    ATTESI.mkdir(exist_ok=True)
    esito = {"v": attesi, "anni": anni, "M": legami, "T": ANNI}
    (ATTESI / "casa.json").write_text(json.dumps(esito), encoding="utf-8")

    print(f"{prove} confronti, {len(errori)} differenze", *errori, sep="\n  ")
    print("legami che reggono alla correzione di Holm:")
    for m in legami:
        if m["holm"]:
            print(f"  {m['g']} ~ {m['f']}: rho = {m['r']:+.2f}, p = {m['p']:.4f}, n = {m['n']}")
    return 1 if errori else 0


if __name__ == "__main__":
    sys.exit(main())
