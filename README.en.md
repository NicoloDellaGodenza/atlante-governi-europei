# Atlas of European Governments

[![Test status](https://github.com/NicoloDellaGodenza/atlante-governi-europei/actions/workflows/prove.yml/badge.svg?branch=main)](https://github.com/NicoloDellaGodenza/atlante-governi-europei/actions/workflows/prove.yml)

Who governs, how money is spent and how well people live in 31 European countries: the EU-27, Norway, Switzerland, the United Kingdom and Iceland. The site is in Italian.

**[Open the site](https://nicolodellagodenza.github.io/atlante-governi-europei/)** · [Version on Claude](https://claude.ai/artifact/SCuiNwarYdHXC8XVXFAs6g) · [Italiano](README.md)

![Map of European governments by political family, with the page on Italy](immagini/mappa.png)

## What it contains

| View | What it shows |
|---|---|
| **Map and country pages** | 31 pages covering government, parties, polls, taxes, spending, labour and living standards. The map can show political family, party or any of 35 indicators. |
| **Country comparison** | Up to four countries at purchasing power parity: wages, the grocery basket, living conditions. |
| **Housing and young people** | Rents in capital cities relative to wages, real house prices since 2015, the age of leaving the parental home and related factors. |
| **Analysis** | Inflation, bond spreads, convergence, regional gaps, living standards and voting. |
| **Council of the EU** | A voting simulator based on the treaty rules, with pivotal governments and power indices. |

![Rent of a one-bedroom flat in the capital as a share of the average net wage, and real house prices](immagini/casa.png)

## Statistical method

- **Correlations.** Spearman, because with about 30 countries ranks matter and a few extreme values would distort Pearson.
- **Uncertainty.** 95% bootstrap intervals and p-values from 5,000 permutations, with no distributional assumptions.
- **Multiple comparisons.** The housing view tests 18 associations; 2 survive the Holm correction. The site also shows those that do not.
- **Controls.** Partial correlations holding consumption per head constant, and separate estimates for countries that joined the EU before and after 2004.
- **Purchasing power.** Amounts are divided by the consumer price level of the same year.
- **Power indices.** Banzhaf and Shapley-Shubik, computed exactly over every voting combination: 2²⁷ with 27 governments.
- **Polls.** Average of the last 30 days, using only the latest poll from each institute.

These are associations between countries, not causes.

## Data and updates

[`aggiorna/aggiorna.py`](aggiorna/aggiorna.py) downloads data from Eurostat, the OECD, the ONS and Wikipedia, using only the Python standard library and `curl`. A new year is published only once almost every country has it. Anomalous jumps are reported instead of applied. If a source does not respond, the published value stays. Changes of government need two independent sources.

The data are updated every Monday, both here and in the version on Claude: the date is shown at the top of the site. Sources and terms of use are listed in [FONTI.md](FONTI.md) (in Italian).

## Tests

The statistical results are computed twice: in JavaScript on the page and from scratch in Python, with separate code. Browser tests compare the two, then check texts, controls, contrast and screen widths from 320 to 1366 pixels, for a total of about 8,500 checks.

GitHub repeats everything on each change, including the Monday update: it first redoes the calculations in Python, then compares the page with the values just obtained.

```bash
npm install && npx playwright install chromium
npm test                                       # browser tests, about one minute
python3 prove/guasti_casa.py                   # 23 simulated failures in the update script
python3 prove/indipendente/casa.py             # recomputation from raw files (needs numpy)
python3 prove/indipendente/consiglio.py        # recomputation of the power indices (needs numpy)
```

## Limitations

- Rents cover upper-medium housing in capital cities, while the wage is a national average. For the Netherlands, Eurostat surveys The Hague, not Amsterdam.
- The United Kingdom, Iceland and Switzerland lack some recent social data.
- French legislative polls stop at October 2025, Belgium only has regional polls, and Cyprus has none since its last election.
- NATO defence spending estimates have not been rechecked at the source.
- Regional comparisons use national average prices, because regional purchasing power parities do not exist.

## Licence

The code is released under the [MIT Licence](LICENSE): you may use and modify it, also commercially, as long as you keep the copyright notice. The licence does not cover data, boundaries and fonts, which follow the terms of their sources: see [FONTI.md](FONTI.md) (in Italian).

## How it was made

Conceived and directed by [NicoloDellaGodenza](https://github.com/NicoloDellaGodenza): questions, criteria for sources, verification rules and content choices. The code was written with Claude, Anthropic's AI model.
