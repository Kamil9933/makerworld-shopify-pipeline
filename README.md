# MakerWorld to Shopify Pipeline

A two-stage pipeline that collects 3D model listings from MakerWorld and turns them into structured, publishable Shopify products.

I run a 3D printing store. Building a catalogue by hand meant opening a model page, copying the title, saving images, writing a description, choosing colour variants, working out a price, and creating the product. Several minutes per item, hundreds of items. This automates the whole path.

## How it works

**Stage 1 — Collection (`collect_model_urls.py`, `scrape_model_data.py`)**

Playwright-driven crawlers that walk MakerWorld listings and extract model data: titles, descriptions, images, designer attribution, and metadata. `collect_model_urls.py` gathers model URLs; `scrape_model_data.py` visits each one and pulls the full record.

Handles the usual realities of scraping at volume: pagination, lazy-loaded content, rate limiting between requests, retries on transient failure, and resuming a run that was interrupted rather than starting over.

**Stage 2 — Publishing (`publish_to_shopify.py`)**

Takes the collected records and creates Shopify products through the Admin API. For each item it generates a product description with an LLM, builds colour variants from a defined palette, uploads images as base64, sets pricing, and creates the product as a draft for review rather than publishing straight to the storefront.

Products are created as drafts deliberately. Automated catalogue creation gets things wrong, and a wrong product that is live is a customer problem, while a wrong product that is a draft is just a draft.

## Setup

```bash
pip install -r requirements.txt
playwright install chromium
cp .env.example .env   # then fill in your own values
```

Required environment variables:

| Variable | Purpose |
|---|---|
| `SHOPIFY_STORE` | Your store handle, e.g. `your-store.myshopify.com` |
| `SHOPIFY_ACCESS_TOKEN` | Admin API access token with product write scope |
| `GEMINI_API_KEY` | Used for generating product descriptions |
| `SCRAPE_OUTPUT_DIR` | Optional. Where scraped data is written. Defaults to `./output` |

## Running

```bash
python collect_model_urls.py    # stage 1a: gather model URLs
python scrape_model_data.py     # stage 1b: extract full records
python publish_to_shopify.py    # stage 2: create Shopify drafts
```

## Notes on the approach

**Credentials come from the environment, never from the source.** An Admin API token with product write scope can change every price in a store. It does not belong in a file.

**LLM output is treated as a draft, not an answer.** Generated descriptions go into unpublished products so a human sees them before a customer does. The model produces a hypothesis; the review step is what makes a wrong hypothesis cheap to catch.

**Scrapers break, so failure is expected rather than exceptional.** Sites change their markup without warning. The crawlers are built to fail on a single record and continue rather than lose an entire run.

## Related

The store these products land in is managed by a separate operations platform, also open source, which handles bulk catalogue operations, daily data-quality audits, unit economics, and cash-on-delivery reconciliation against courier records.

## Licence

MIT
