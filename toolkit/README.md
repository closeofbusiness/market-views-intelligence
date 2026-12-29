# Toolkit: download bank research and work with it

Code to download the research that banks publish on the open web, a store for it, a taxonomy to describe what it says, and labelled examples to build your own classifier with. It covers research from banks only.

There are no keys, no accounts and no trained classifier in here.

## Start

```bash
cd toolkit
pip install -r requirements.txt
export MARKETVIEWS_USER_AGENT="your project name (you@example.com)"   # your contact, sent to every site

python -m marketviews fetch --only ing cibc_capital_markets --limit 3
python -m marketviews list
```

`fetch` without `--only` goes through every bank in the list. Some banks build their pages with JavaScript. For those, run `pip install playwright && playwright install chromium` once and add `--browser`.

Files go to `data/files`, named by their content, and `data/documents.db` (SQLite) says where each came from. A document is downloaded once. `fetch_log` in the same database holds every attempt, with the reason when one failed.

## How the reports are found

`config/banks.yaml` lists the banks with every address we know, and one or more routes to their reports:

| Method | Reads | Example |
|---|---|---|
| `html` | links on a page | ANZ, Commerzbank, OCBC, UOB |
| `rss` | a feed | ING, CaixaBank |
| `sitemap` | a sitemap, newest first | Nordea, Westpac |
| `json` | the data feed behind a page | CIBC, J.P. Morgan, RBC, SEB |
| `browser` | a page that needs JavaScript | Danske Bank, Erste, Barclays, UBS |
| `direct` | one fixed address | BBVA forecasts, DBS |

`link_pattern` says which links are research. To add a bank, copy an entry and change the address and the pattern. The code is in `marketviews/research.py`.

On 29 December 2026 each route was tried once: 29 of the 46 banks gave reports, 6 of them with `--browser`. The other 17 are in the list with their addresses and a note, but have no automatic way in.

Sites change. When a route stops working, `fetch` says `no_links` and the log says why.

The downloader identifies itself, waits between requests and follows robots.txt. Free to read does not mean free to copy, store or redistribute: check each bank's terms.

## Taxonomy

In `taxonomy/`:

- `variables.yaml`: 85 market variables a view can be about, with definitions, units and plausible ranges
- `aliases.yaml`: names that research tables use for them
- `places.yaml`: countries, regions and the words that name them, as a starting point
- `topics.yaml`, `indicators.yaml`, `drivers_and_events.yaml`, `document_classes.yaml`

`python -m marketviews check-taxonomy` checks that the files agree with each other.

## Build your own classifier

This part is yours: which documents matter, which model reads them, and how sure it has to be. Write a function and run it over the store:

```bash
python -m marketviews classify --with my_module:classify
```

`marketviews/classify.py` shows the function to write.

`training/` holds labelled examples, one JSON record per line, each with the sentence it was read from and the address of the document:

| File | Records | Train | Test |
|---|---|---|---|
| `forecasts.jsonl` | 1,248 | 1,145 | 103 |
| `views.jsonl` | 177 | 165 | 12 |
| `documents.jsonl` | 87 | 81 | 6 |

`label_source` says how a label was made: `checked` was read twice by models, adjudicated, checked word for word in code and sampled by a person; `parser` came from a table parser and `model` from one model reading, neither double-checked. The test part holds `checked` rows only, and no document is in both parts.

The forecasts cover 47 of the 85 variables, 20 of them with 20 examples or more. No example yet for: `AU_CPI_YOY`, `AU_UNRATE`, `BUND_2Y_YIELD`, `COPPER`, `CREDIT_RISK_THEME`, `EA_GDP_QOQ`, `EA_UNRATE`, `EURNOK`, `EURSEK`, `EXTREME_BULL_VIEW`, `JP_GDP_YOY`, `MARKET_RISK_THEME`, `NATGAS_HENRY_HUB`, `NATGAS_TTF`, `NDX`, `NKY`, `NORGES_BANK_RATE_LEVEL`, `NO_CPI_YOY`, `NO_GDP_MAINLAND_YOY`, `NO_UNRATE`, `NZDUSD`, `NZ_10Y_YIELD`, `NZ_CPI_YOY`, `NZ_GDP_YOY`, `NZ_UNRATE`, `RBA_RATE_LEVEL`, `RBNZ_RATE_LEVEL`, `RIKSBANK_RATE_LEVEL`, `SE_CPIF_YOY`, `SE_GDP_YOY`, `SPX`, `SX5E`, `UK_GDP_YOY`, `UK_UNRATE`, `USDCAD`, `US_GDP_QOQ_SAAR`, `US_PAYROLLS_CHG`, `VIX`. Label some yourself before you rely on a classifier there.

```python
from marketviews import training
training.load("forecasts", "train")
training.score(my_function)      # share of the test rows your function gets right
```

Quotations are short excerpts and belong to their publishers.

## Two more helpers

- `quotes.py`: is a quotation in the document word for word, and is the number in the quotation?
- `consensus.py`: median, outliers and stale values, as on the demo's Method page

## Tests

`python -m unittest` runs offline in under a second.
