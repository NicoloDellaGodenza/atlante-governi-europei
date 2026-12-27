"""Ricalcola il simulatore di voto del Consiglio UE con un algoritmo diverso da quello della pagina.

Applica le soglie dei trattati (articolo 16 TUE, articolo 238 TFUE) alla popolazione
Eurostat e conta in modo esatto tutte le combinazioni di voto: con 27 paesi sono
2^27, circa 134 milioni. Scrive in prove/attesi/consiglio.json gli esiti di 960 votazioni
casuali e gli indici di potere di Banzhaf e Shapley-Shubik.

Uso: python3 prove/indipendente/consiglio.py        (serve numpy)
"""

import json
import random
from math import factorial
from pathlib import Path

import numpy as np

PROVE = Path(__file__).resolve().parents[1]
UE = "BE BG CZ DK DE EE IE GR ES FR HR IT CY LV LT LU HU MT NL AT PL PT RO SI SK FI SE".split()
CODICE = {"DE": "DE_TOT", "GR": "EL"}  # Eurostat usa sigle diverse
FUORI = {  # chi non vota in ciascun formato
    "tutti": [],
    "euro": "CZ DK HU PL RO SE".split(),
    "dk": ["DK"],
    "dkie": ["DK", "IE"],
}
# regola: (quota minima di paesi in %, vale la minoranza di blocco)
REGOLE = {"qp": (55, True), "rf": (72, False)}
QUOTA_POPOLAZIONE = 65


def popolazione(anno):
    d = json.loads((PROVE / "grezzi" / f"demo_urespop_{anno}.json").read_text(encoding="utf-8"))
    indice = d["dimension"]["geo"]["category"]["index"]
    return {k: d["value"][str(indice[CODICE.get(k, k)])] for k in UE}


def minoranza_di_blocco(pop):
    """Quattro paesi se votano tutti; altrimenti il minimo che supera il 35%, più uno."""
    if len(pop) == len(UE):
        return 4
    totale, somma = sum(pop.values()), 0
    for i, abitanti in enumerate(sorted(pop.values(), reverse=True), 1):
        somma += abitanti
        if somma * 100 > (100 - QUOTA_POPOLAZIONE) * totale:
            return i + 1


class Voto:
    """Una regola di voto applicata a un gruppo di paesi."""

    def __init__(self, pop, quota, blocco):
        self.pop, self.n = pop, len(pop)
        self.paesi_minimi = -(-quota * self.n // 100)  # arrotondato per eccesso
        self.abitanti_minimi = -(-QUOTA_POPOLAZIONE * sum(pop.values()) // 100)
        self.contrari_minimi = minoranza_di_blocco(pop) if blocco else 0

    def passa(self, favorevoli):
        s = len(favorevoli)
        if self.n - s < self.contrari_minimi:  # contrari troppo pochi per bloccare
            return True
        return s >= self.paesi_minimi and sum(self.pop[k] for k in favorevoli) >= self.abitanti_minimi

    def vincenti(self, paesi, con=None):
        """Quante coalizioni di `paesi`, per dimensione, vincono con l'aggiunta di `con`.

        Divide i paesi in due metà, elenca le coalizioni di ciascuna e le abbina con una
        ricerca binaria: 2 x 2^13 somme al posto di 2^26.
        """
        aggiunti = 1 if con else 0
        abitanti = self.abitanti_minimi - (self.pop[con] if con else 0)
        meta = len(paesi) // 2
        prima, seconda = self._somme(paesi[:meta]), self._somme(paesi[meta:])
        conteggio = [0] * (len(paesi) + 1)
        for i, x in enumerate(prima):
            for j, y in enumerate(seconda):
                s = i + j + aggiunti
                if self.n - s < self.contrari_minimi:
                    conteggio[i + j] += len(x) * len(y)
                elif s >= self.paesi_minimi:
                    conteggio[i + j] += int(np.sum(len(y) - np.searchsorted(y, abitanti - x)))
        return conteggio

    def _somme(self, paesi):
        """Popolazione di ogni coalizione, raggruppata per numero di paesi e ordinata."""
        gruppi = [[] for _ in range(len(paesi) + 1)]
        for maschera in range(1 << len(paesi)):
            dentro = [self.pop[k] for i, k in enumerate(paesi) if maschera >> i & 1]
            gruppi[len(dentro)].append(sum(dentro))
        return [np.sort(np.array(g, dtype=np.int64)) for g in gruppi]

    def potere(self):
        """Indici di potere: un paese conta quando il suo sì trasforma una sconfitta in vittoria."""
        banzhaf, shapley = {}, {}
        for k in self.pop:
            altri = [x for x in self.pop if x != k]
            decisivi = [a - b for a, b in zip(self.vincenti(altri, con=k), self.vincenti(altri))]
            banzhaf[k] = sum(decisivi)
            shapley[k] = sum(
                volte * factorial(s) * factorial(self.n - 1 - s) for s, volte in enumerate(decisivi)
            ) / factorial(self.n)
        totale = sum(banzhaf.values())
        passa = sum(self.vincenti(list(self.pop))) / 2**self.n
        return {k: v / totale for k, v in banzhaf.items()}, shapley, passa


def votazione_casuale(voto, caso):
    """Un voto a caso, con i governi determinanti e quanti ne servono per cambiare l'esito."""
    favore = caso.choice((0.5, 0.65, 0.75, 0.85, 0.92))
    voti = {k: "s" if caso.random() < favore else caso.choice("na") for k in UE}
    si = [k for k in voto.pop if voti[k] == "s"]
    altri = [k for k in voto.pop if voti[k] != "s"]
    ok = voto.passa(si)
    grandi = sorted(si if ok else altri, key=voto.pop.get, reverse=True)
    cambi = 0
    while voto.passa([x for x in si if x not in grandi[:cambi]] if ok else si + grandi[:cambi]) == ok:
        cambi += 1
    return {
        "v": voti,
        "ok": ok,
        "n": len(si),
        "p": 100 * sum(voto.pop[x] for x in si) / sum(voto.pop.values()),
        "det": [k for k in si if not voto.passa([x for x in si if x != k])] if ok else [],
        "uno": [k for k in altri if voto.passa(si + [k])] if not ok else [],
        "k": cambi,
    }


def main():
    caso = random.Random(5)
    esito = {"voti": [], "pot": []}
    for anno in (2025, 2026):  # la popolazione di un anno vale per i voti dell'anno dopo
        tutti = popolazione(anno)
        for chi, fuori in FUORI.items():
            pop = {k: v for k, v in tutti.items() if k not in fuori}
            for regola, (quota, blocco) in REGOLE.items():
                voto = Voto(pop, quota, blocco)
                nome = {"anno": anno + 1, "chi": chi, "r": regola}
                banzhaf, shapley, passa = voto.potere()
                percento = lambda indice: {k: 100 * v for k, v in indice.items()}
                esito["pot"].append({**nome, "passa": 100 * passa, "bz": percento(banzhaf), "sh": percento(shapley)})
                esito["voti"] += [{**nome, **votazione_casuale(voto, caso)} for _ in range(60)]
    (PROVE / "attesi").mkdir(exist_ok=True)
    (PROVE / "attesi" / "consiglio.json").write_text(json.dumps(esito), encoding="utf-8")
    print(f"{len(esito['voti'])} votazioni, {len(esito['pot'])} calcoli degli indici di potere")


if __name__ == "__main__":
    main()
