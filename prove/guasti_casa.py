"""Guasti simulati per l'aggiornamento dei dati di «Casa e giovani».

Fa girare passo_casa di aggiorna.py con risposte registrate di Eurostat e OCSE, poi le
rovina: fonti che non rispondono, anni nuovi incompleti, salti anomali, dati spariti.
In ogni caso controlla che i dati pubblicati restino coerenti. Non usa la rete.

Uso: python3 prove/guasti_casa.py
     python3 prove/guasti_casa.py --registra    scarica di nuovo le risposte (usa la rete)
"""

import copy
import datetime
import gzip
import json
import shutil
import sys
import tempfile
from pathlib import Path

PROVE = Path(__file__).resolve().parent
RISPOSTE = PROVE / "attesi" / "risposte_casa.json.gz"
OGGI = datetime.date(2026, 12, 27)  # il giorno in cui sono state registrate le risposte

sys.dont_write_bytecode = True
sys.path.insert(0, str(PROVE.parent / "aggiorna"))
import aggiorna  # noqa: E402

VERE = {nome: getattr(aggiorna, nome) for nome in ("eurostat", "regionale", "ocse")}
registrate, falliti = {}, []
TUTTI = ["UE", *aggiorna.PAESI]


def cartella_di_prova():
    """Copia temporanea dei dati fissi, con i file che non cambiano presi dal sito."""
    base = Path(tempfile.mkdtemp(prefix="atlante-"))
    shutil.copytree(PROVE.parent / "dati", base / "dati")
    shutil.copytree(PROVE / "dati", base / "dati", dirs_exist_ok=True)
    (base / "aggiorna").mkdir()
    shutil.copy(PROVE.parent / "aggiorna" / "stato.json", base / "aggiorna")
    return base


BASE = cartella_di_prova()


def risposta(tipo, tabella, *altro, **filtri):
    chiave = json.dumps([tipo, tabella, altro, filtri], sort_keys=True)
    if "--registra" in sys.argv and chiave not in registrate:
        registrate[chiave] = VERE[tipo](tabella, *altro, **filtri)
    return copy.deepcopy(registrate[chiave])


def giro(nome, atteso, guasto=None, prima=None, accetta=()):
    """Esegue passo_casa con un guasto e verifica la condizione attesa.

    guasto(tipo, tabella, dati) cambia la risposta oppure solleva un errore;
    prima(A) modifica i dati di partenza; atteso(A, vecchio) dice se l'esito è giusto.
    """
    A = aggiorna.Agg(str(BASE), accetta)
    A.oggi = OGGI
    if prima:
        prima(A)
    vecchio = copy.deepcopy((A.Z, A.per["casa"]))

    def finta(tipo):
        def leggi(tabella, *altro, **filtri):
            dati = risposta(tipo, tabella, *altro, **filtri)
            cambiati = guasto(tipo, tabella.split(",")[0], dati) if guasto else None
            return dati if cambiati is None else cambiati

        return leggi

    for tipo in VERE:
        setattr(aggiorna, tipo, finta(tipo))
    aggiorna.passo_casa(A)
    esito = atteso(A, vecchio)
    print("ok " if esito else "KO ", nome)
    if not esito:
        falliti.append(nome)
        print("    segnalazioni:", A.segn[:3], "errori:", A.err[:3], "verifica:", aggiorna.verifica_casa(A)[:3])


def invariato(A, vecchio):
    """Nessun dato è cambiato e la verifica passa."""
    return (json.dumps(A.Z), A.per["casa"]) == (json.dumps(vecchio[0]), vecchio[1]) and sana(A)


def sana(A):
    return not aggiorna.verifica_casa(A)


def segnalato(A, testo):
    return any(testo in s for s in A.segn)


# ---- guasti

def non_risponde(quando):
    def guasto(tipo, tabella, dati):
        if quando(tipo, tabella):
            raise RuntimeError("503")

    return guasto


def anno_nuovo(tabella_scelta, anno, paesi, cambia=lambda v: v):
    """La fonte pubblica un anno in più, solo per alcuni paesi."""

    def guasto(tipo, tabella, dati):
        if tabella != tabella_scelta:
            return None
        ultimo, nuovo = str(anno - 1), str(anno)
        for k, voci in (dati[0] if tipo == "regionale" else dati).items():
            if tipo == "regionale":
                sigla = k.split("_")[0]
                if {"EL": "GR"}.get(sigla, sigla) in paesi and ultimo in voci:
                    voci[nuovo] = cambia(voci[ultimo])
            elif k in paesi:
                for serie in voci.values():
                    if ultimo in serie:
                        serie[nuovo] = cambia(serie[ultimo])
        return dati

    return guasto


def eta_italiana_35(tipo, tabella, dati):
    if tabella == "yth_demo_030":
        dati["IT"]["T"]["2025"] = 35
        return dati


def prezzi_portoghesi_rivisti(tipo, tabella, dati):
    if tabella == "tipsho10":
        dati["PT"][""]["2024"] += 40
        return dati


def senza_lussemburgo(tipo, tabella, dati):
    if tabella == "ilc_lvps08":
        del dati["LU"]
        return dati


def senza_berna(tipo, tabella, dati):
    if tabella == "prc_colc_rents":
        dati[0].pop(aggiorna.CITTA("CH"))
        return dati


# ---- prove

def main():
    if "--registra" not in sys.argv:
        registrate.update(json.loads(gzip.decompress(RISPOSTE.read_bytes())))

    giro("nessun cambiamento", lambda A, v: invariato(A, v) and not A.err and not A.segn)
    if "--registra" in sys.argv:
        testo = json.dumps(registrate, sort_keys=True).encode()
        RISPOSTE.write_bytes(gzip.compress(testo, mtime=0))

    giro("rete assente", lambda A, v: invariato(A, v) and len(A.err) >= 15, non_risponde(lambda t, d: True))
    giro("solo l'OCSE non risponde", lambda A, v: invariato(A, v) and len(A.err) == 1, non_risponde(lambda t, d: t == "ocse"))
    giro("solo Eurostat non risponde", invariato, non_risponde(lambda t, d: t != "ocse"))
    for tabella in ("prc_hicp_ainr", "tipsho10", "tipsho60", "prc_colc_rents", "prc_colc_surf", "ilc_lvho07a", "yth_demo_030"):
        giro(f"manca {tabella}", lambda A, v: invariato(A, v) and A.err, non_risponde(lambda t, d, x=tabella: d == x))

    giro("età 2026 solo per dieci paesi: si aspetta", invariato, anno_nuovo("yth_demo_030", 2026, TUTTI[:10]))
    giro(
        "età 2026 per tutti tranne l'Italia: resta il 2025, con l'anno dichiarato",
        lambda A, v: A.per["casa"]["eta"] == "2026" and A.z["IT"]["anni"]["eta"] == "2025"
        and A.z["IT"]["eta"] == 30.2 and A.z["DE"]["eta"] == 24.3 and sana(A),
        anno_nuovo("yth_demo_030", 2026, [k for k in TUTTI if k != "IT"], lambda v: v + 0.2),
    )
    giro(
        "salto anomalo dell'Italia: segnalato e non applicato",
        lambda A, v: A.z["IT"]["eta"] == 30.2 and segnalato(A, "SALTO IT.casa.eta"),
        eta_italiana_35,
    )
    giro("lo stesso salto, accettato a mano", lambda A, v: A.z["IT"]["eta"] == 35, eta_italiana_35, accetta=["IT.casa.eta"])
    giro(
        "affitti 2027: la quota resta sull'anno degli stipendi",
        lambda A, v: A.per["casa"]["aff"] == "2027" and A.z["IT"]["aff"] == 1450 and A.z["IT"]["quota"] == 56.1 and sana(A),
        anno_nuovo("prc_colc_rents", 2027, TUTTI, lambda v: v + 100),
    )
    giro("affitti 2027 solo fuori dall'UE: si aspetta", invariato, anno_nuovo("prc_colc_rents", 2027, list(aggiorna.EXTRA)))
    giro(
        "stipendio italiano rivisto: la quota segue",
        lambda A, v: A.z["IT"]["quota"] == 54.2 and A.z["IT"]["quota2"] == 34.4 and sana(A),
        prima=lambda A: A.v["IT"].update(netE=2400),
    )
    giro(
        "stipendi 2026: la quota passa agli affitti 2026",
        lambda A, v: A.z["IT"]["affn"] == 1350 and A.z["IT"]["quota"] == 58.3 and A.per["casa"]["quota"] == "2026" and sana(A),
        prima=lambda A: A.per["vita"].update(net="2026"),
    )
    giro(
        "prezzi delle case 2026: le serie si allungano, dove manca il dato resta vuoto",
        lambda A, v: A.Z["t"][-1] == "2026" and len(A.z["IT"]["hpr"]) == 12 and A.z["IT"]["pti"][-1] is None
        and A.z["UK"]["hpr"][-1] is None and A.per["casa"]["pti"] == "2025",
        anno_nuovo("tipsho10", 2026, TUTTI),
    )
    giro(
        "serie rivista di molto: segnalata e non applicata",
        lambda A, v: segnalato(A, "PT.casa.hpr 2024") and invariato(A, v),
        prezzi_portoghesi_rivisti,
    )
    giro(
        "il Lussemburgo sparisce: dato tolto e segnalato",
        lambda A, v: "gen" not in A.z["LU"] and segnalato(A, "LU.casa.gen") and sana(A),
        senza_lussemburgo,
    )
    giro(
        "l'affitto di Berna sparisce: tolto con tutto ciò che ne deriva",
        lambda A, v: not {"aff", "quota", "affp", "quota2"} & set(A.z["CH"]) and sana(A),
        senza_berna,
    )

    print(f"\n{len(falliti)} prove non superate" if falliti else "\nTutte le prove superate.")
    shutil.rmtree(BASE)
    return 1 if falliti else 0


if __name__ == "__main__":
    sys.exit(main())
