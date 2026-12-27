# Atlante dei Governi Europei

[![Esito delle prove](https://github.com/NicoloDellaGodenza/atlante-governi-europei/actions/workflows/prove.yml/badge.svg?branch=main)](https://github.com/NicoloDellaGodenza/atlante-governi-europei/actions/workflows/prove.yml)

Chi governa, come si spende e quanto si vive bene in 31 paesi europei: UE-27, Norvegia, Svizzera, Regno Unito e Islanda.

**[Apri il sito](https://nicolodellagodenza.github.io/atlante-governi-europei/)** · [Versione su Claude](https://claude.ai/artifact/SCuiNwarYdHXC8XVXFAs6g) · [English](README.en.md)

![Mappa dei governi europei per famiglia politica, con la scheda dell'Italia](immagini/mappa.png)

## Che cosa contiene

| Vista | Che cosa mostra |
|---|---|
| **Mappa e schede** | 31 schede con governo, partiti, sondaggi, tasse, spesa, lavoro e tenore di vita. La mappa si colora per famiglia politica, partito o uno dei 35 indicatori. |
| **Confronto tra paesi** | Fino a quattro paesi a parità di potere d'acquisto: stipendi, carrello della spesa, condizioni di vita. |
| **Casa e giovani** | Affitti nelle capitali rispetto allo stipendio, prezzi reali delle case dal 2015, età di uscita dalla famiglia e fattori collegati. |
| **Analisi** | Inflazione, spread, convergenza, divari tra regioni, tenore di vita e voto. |
| **Consiglio UE** | Simulatore di voto con le regole dei trattati, governi determinanti e indici di potere. |

![Affitto di un bilocale nella capitale in percentuale dello stipendio netto medio e prezzi reali delle case](immagini/casa.png)

## Metodo statistico

- **Correlazioni.** Spearman, perché con circa 30 paesi contano gli ordinamenti e qualche valore estremo distorcerebbe Pearson.
- **Incertezza.** Intervalli al 95% con bootstrap e valori p con 5.000 permutazioni, senza ipotesi sulla distribuzione.
- **Confronti multipli.** In «Casa e giovani» i legami provati sono 18: la correzione di Holm ne lascia in piedi 2. Il sito mostra anche quelli che non reggono.
- **Controlli.** Correlazioni parziali a parità di consumi pro capite e calcolo separato per i membri UE entrati prima e dopo il 2004.
- **Potere d'acquisto.** Gli importi si dividono per il livello dei prezzi al consumo dello stesso anno: 1.000 euro non comprano le stesse cose a Berna e a Sofia.
- **Indici di potere.** Banzhaf e Shapley-Shubik calcolati in modo esatto su tutte le combinazioni di voto, 2²⁷ con 27 governi.
- **Sondaggi.** Media degli ultimi 30 giorni con un solo sondaggio per istituto, il più recente.

<img src="immagini/correlazioni.png" width="620" alt="Nove fattori e la loro correlazione con la quota di 25-34enni che vive con i genitori">

Sono legami tra paesi, non cause. Nel grafico qui sopra, la disoccupazione giovanile ha correlazione 0,01 con la quota di giovani che vive con i genitori.

## Dati e aggiornamento

[`aggiorna/aggiorna.py`](aggiorna/aggiorna.py) scarica i dati da Eurostat, OCSE, ONS e Wikipedia, usando solo la libreria standard di Python e `curl`. Le regole principali:

- un anno nuovo si pubblica solo quando c'è per quasi tutti i paesi; chi resta indietro mantiene il valore vecchio, con l'anno dichiarato;
- un salto anomalo non viene applicato: finisce in un rapporto, da controllare a mano alla fonte;
- se una fonte non risponde, resta il dato già pubblicato;
- i cambi di governo richiedono la conferma di due fonti indipendenti.

I dati si aggiornano ogni lunedì, qui e nella versione su Claude: la data è in cima al sito. Fonti e condizioni d'uso sono in [FONTI.md](FONTI.md).

## Prove

I risultati statistici sono calcolati due volte: in JavaScript nella pagina e in Python da zero, con codice separato. Le prove nel browser confrontano i due risultati, poi controllano testi, comandi, contrasto e larghezze di schermo da 320 a 1366 pixel. In tutto sono circa 8.500 controlli.

GitHub ripete tutto a ogni modifica, compreso l'aggiornamento del lunedì: prima rifà i calcoli in Python, poi confronta la pagina con i valori appena ottenuti.

```bash
npm install && npx playwright install chromium
npm test                                       # prove nel browser, circa un minuto
python3 prove/guasti_casa.py                   # 23 guasti simulati nell'aggiornamento
python3 prove/indipendente/casa.py             # ricalcolo dai file grezzi (serve numpy)
python3 prove/indipendente/consiglio.py        # ricalcolo degli indici di potere (serve numpy)
python3 aggiorna/aggiorna.py . --verifica      # coerenza dei dati pubblicati
```

Le prove usano una fotografia dei dati del 27 dicembre 2026, conservata in `prove/dati`. Così un errore indica un difetto del codice e non un dato cambiato.

## Struttura

```
index.html          il sito: HTML, CSS e JavaScript senza librerie
dati/               i dati mostrati, in JSON
aggiorna/           script di aggiornamento e suo stato
prove/browser/      prove con Playwright
prove/indipendente/ ricalcolo in Python
prove/grezzi/       risposte originali di Eurostat e OCSE usate dal ricalcolo
font/  immagini/    caratteri e immagini
.github/workflows/  prove automatiche a ogni modifica
```

Per vederlo sul proprio computer:

```bash
python3 -m http.server 8000
```

Poi si apre `http://localhost:8000`.

## Limiti

- Gli affitti riguardano alloggi di fascia medio-alta nelle capitali, mentre lo stipendio è la media nazionale. Per i Paesi Bassi Eurostat rileva L'Aia, non Amsterdam.
- Regno Unito, Islanda e Svizzera non hanno tutti i dati sociali recenti.
- I sondaggi francesi per le legislative sono fermi a ottobre 2025. Il Belgio ha solo sondaggi regionali e Cipro non ne ha dopo il voto.
- Le stime NATO sulla spesa per la difesa non sono state ricontrollate alla fonte.
- I confronti regionali usano i prezzi medi nazionali, perché parità di potere d'acquisto regionali non esistono.

## Licenza

Il codice è distribuito con [licenza MIT](LICENSE): si può usare e modificare, anche a fini commerciali, conservando la nota di copyright. La licenza non copre dati, confini e caratteri, che seguono le condizioni delle rispettive fonti: vedi [FONTI.md](FONTI.md).

## Come è stato realizzato

Il progetto è ideato e diretto da [NicoloDellaGodenza](https://github.com/NicoloDellaGodenza): domande, criteri sulle fonti, regole di verifica e scelte di contenuto. Il codice è stato scritto con Claude, il modello di IA di Anthropic.
