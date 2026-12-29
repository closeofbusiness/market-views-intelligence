# Market Views Intelligence (demo idea)

**Live demo:** https://closeofbusiness.github.io/market-views-intelligence/

A concept illustration of one place where a bank can see what the market expects and how that is changing: published views on rates, FX, inflation, policy rates and commodities, where forecasts cluster, how far they spread, who sits outside the pack, and the sentence behind each number. In a later phase it would also hold views recorded inside that bank, such as sales call reports and desk emails on what clients think. AI reads and extracts each forecast and view together with its source.

## What this is

- A **demo idea**, not a product and not a service.
- A static page with **real, publicly available research data collected once** (snapshot of 30 October 2026). It is **not updated**.
- 827 forecasts and 64 qualitative views from 48 public research documents of 18 institutions, extracted by two independent language-model readings with an adjudicating pass, a word-for-word quotation check in code and a blind human sample check. Every figure links to the source sentence and the original document.
- 21 spoken views from 8 named speakers on free, public podcasts, each with a transcript excerpt and a link to the episode. Excerpts come from machine transcripts and may contain transcription errors; the episode audio is the source of record. These views are qualitative and do not enter the consensus numbers.
- An Assumption check page: type a number and see where it sits among the published views, with the number of sources and their dates. Descriptive only; nothing is stored or sent.
- A Sources page listing 67 institutions (banks, asset managers, insurers) that publish market research freely on the open web; 37 were opened and read without login on 17 November 2026. Free to read does not mean free to copy, store or redistribute: the list is a starting point to investigate.
- The concept is meant for internal use only, inside a financial institution, for sales, trading, research, risk, credit, modelling groups, treasury and ALM, and management. It is not a client product.
- The track-record page shows a design with placeholder forecasters. It contains no real scores.

## What this is not

- Not a market survey. The sample is small and mixes publication dates.
- Not an employer’s project. It is private and non-commercial, with no link to any employer.
- Not investment advice.
- Not affiliated with, or endorsed by, any institution named. Quotations are short excerpts for illustration; the original documents remain the source of record and belong to their publishers.

## Method in brief

Consensus is the median of the latest value per forecaster for a variable and target period, shown only with at least four sources. Outliers are values further from the median than the larger of a per-variable floor and three scaled median absolute deviations. Forecasts more than 90 days older than the newest in their group are treated as stale and excluded by default. Central-bank projections are shown separately and do not enter the consensus. Details are on the Method page of the demo.

## Toolkit

[`toolkit/`](toolkit/README.md) holds code to download published bank research yourself, with a list of banks and their addresses, the taxonomy (variables, places, topics) and labelled examples. The classifier is left for you to build.

## Running it

The demo: open `docs/index.html` in a browser. There is no build step and the page makes no network requests.

If a publisher would like an excerpt removed, please open an issue.

## Licence

The code, the taxonomy and the labels are under the [MIT licence](LICENSE): use, change and share them, also commercially. It does not cover the short quotations and document titles from banks, other institutions and podcasts, in the demo and in `toolkit/training/`. Those belong to their publishers.
