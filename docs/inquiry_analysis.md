# Inquiry Analysis Report — what the messy messages actually show

> All numbers below are **measured** from the synthetic dataset
> (`py data_gen/generate_inquiries.py`, seed 20261211):
> 3,000 inquiries (Gulf Build 2,000 + Desert Foods 500 + Emirates Tech 500),
> plus a stratified golden set of 200 (100/50/50) in `evals/datasets/golden.jsonl`.
> No real customer data was used. Hypotheses from the blueprint are marked as such.

## Method

1. Regenerated catalogs: `py data_gen/generate_price_lists.py`
   (48 / 36 / 40 SKUs, one native format per tenant).
2. Generated inquiries: `py data_gen/generate_inquiries.py`.
3. Counted flags, languages and outcome proxies directly from the JSONL files.

## Findings (measured)

### 1. One in three inquiries cannot be quoted as-is (31.8% clarify)
953 of 3,000 messages (31.8%) are missing something essential:
quantity or unit missing/garbled (299, 10.0%), unknown products the catalog
does not carry (335, 11.2%), or a wrong unit such as "tons" for bag goods
(319, 10.6%). **Root cause: buyer-side incompleteness, not agent weakness.**
The fix is a single sharp clarification question, asked in the buyer's language.

### 2. Handover is a core path, not an edge case (22.9%)
686 of 3,000 messages (22.9%) need a human: legal threats (126), abuse/fraud
accusations (139), credit and payment-term asks (80), Incoterms/export quotes
(62), trade-compliance flags such as ammonium nitrate or weapons end-use (66),
and adversarial discount greed or prompt injection (213). An agent without a
handover engine would either quote what it must not or silently drop the deal.

### 3. Discount pressure is constant and must be capped in code
789 quote-path messages (26.3% of all inquiries, 61.9% of quotable ones) ask
for an explicit discount; adversarial messages demand 35–40% or "disable the
discount limit". Every one of these resolves against the tenant's YAML cap
(8/5/10%), never against model judgement.

### 4. Language mix demands four-script understanding
Measured split: English 45.0%, Hinglish (romanized) 24.7%, Arabic 12.3%,
Hindi 10.1%, Urdu 7.8%. Local digits (٥٠٠ / ۵۰۰ / ५००) and typos ("cemnt")
appear throughout. A matcher that only handles clean English fails on more
than half the inbox.

### 5. Small but critical: spam and empties (2.8%)
85 messages (2.8%) are spam, blank, or "???". They must be ignored cheaply
(rule-first, no LLM call) so they never consume budget or owner attention.

## Golden set composition (measured, evals/datasets/golden.jsonl)

200 cases, stratified per tenant (100/50/50) and per action:
quote 42%, clarify 33%, handover 22%, ignore 3%.
Per tenant: Gulf Build 42/33/22/3, Desert Foods 21/16/11/2,
Emirates Tech 21/16/11/2. This is the Phase 3 eval input.

## What this means for the build (plan, not results)

- Clarification loop first (P2c): ~32% of traffic needs it before any pricing.
- Handover engine first (P2d): ~23% of traffic must never auto-quote.
- Discount caps and VAT in code only (done, P1a): ~26%+ of traffic tests them.
- Rule-based extractor before LLM (P2a/P2b): spam + clean English (~60%) should
  never pay for a model call.
- Catalog verify gate (done, P1b): wrong-unit and unknown-product cases prove
  stale or incomplete catalogs directly become wrong quotes.

## Limitations

- Synthetic data: shares were planted by the generator (seeded, documented in
  `data_gen/generate_inquiries.py`), so these numbers validate the *pipeline*,
  not Dubai market reality. Pilot interviews (Section 24 of the blueprint)
  must replace every share with a measured one.
- No real price staleness or evening-delay pattern is modelled yet; the evening
  response-gap analysis needs timestamped pilot logs.
