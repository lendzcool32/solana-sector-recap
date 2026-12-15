# Solana Sector Rotation Daily

A **2-minute daily read** for Solana traders/readers, generated end-to-end
from CoinGecko market data:

- **Sector rotation at a glance** — average 24h/7d moves per sector (core, DEX,
  liquid staking, memecoins, DePIN/AI, oracles/infra) with an inline bar chart
- **The short story** — grounded template narrative: 24h vs 7d sector leaders
  (rotation signature), market breadth (% green, median move), biggest
  gainer/loser — every number computed from the same snapshot
- **Spotlight check** — the biggest 24h mover's Solana mint is resolved via
  CoinGecko platform data and its mint/freeze authorities are verified over
  Solana RPC, with an Explorer link
- **Two publishable outputs** — a self-contained HTML page and a Markdown
  newsletter ready to paste into X/Substack/Discord

Built for the **Long Tail hackathon** (CoinGecko API × Superteam),
**Analytics, Data & Media track**, 14 Dec 2026. Stdlib-only Python ≥3.9.
Market data via [CoinGecko API](https://www.coingecko.com/en/api).
This is a *different project* from our AI Agents track entry (a due-diligence
agent); this one is a read/share insight product, per this track's brief.

## Run it (judges: 30 seconds)

```bash
python recap.py                       # → recap.html + recap.md, prints the newsletter
# optional: cp .env.example .env  # add a free COINGECKO_API_KEY for higher limits
python -m unittest -v                 # offline fixture tests
```

Then open `recap.html` in any browser. No server, no build step, no keys required.

## How CoinGecko API is used

Core data source (attributed in every output footer):

- `GET /coins/markets?ids=<Solana universe>&price_change_percentage=24h,7d,30d`
  — one snapshot drives sectors, movers, breadth, and narrative. Ids with no
  market row are listed as missing, never invented.
- `GET /coins/{id}` (spotlight only) — resolves the biggest mover's Solana
  mint from `platforms.solana`.

Optional `COINGECKO_API_KEY` (free Demo key) sent as `x-cg-demo-api-key`;
keyless runs use public rate limits with retries/backoff.

## How Solana is used

The tracked universe *is* the Solana ecosystem (16 tokens across 6 sectors).
For the spotlight token, the mint from CoinGecko platform data is checked
directly on-chain: `getAccountInfo` (jsonParsed) over public Solana RPC →
mint authority / freeze authority / supply, linked to Solana Explorer for
independent verification. Example: the daily biggest-mover spotlight would
have flagged JUP's revoked authorities (and, from our sister agent project,
its still-mutable Metaplex metadata).

## Demo video (≤3 minutes)

Intro: play `assets/demo-intro.mp4` (8s Blender title) first — shared style
with this entry's sibling project, re-rendered per project as needed.

| Time | Shot | Say |
|---|---|---|
| 0:00–0:10 | Title animation | "One snapshot. Six sectors. Two minutes." |
| 0:10–0:50 | `python recap.py`, open `recap.html` | Short story + sector chart |
| 0:50–1:30 | Scroll: sectors table, movers, spotlight | Rotation signature, breadth, mint-authority check with Explorer link |
| 1:30–2:10 | Show `recap.md` | "This exact markdown is the publishable newsletter" |
| 2:10–2:40 | `python -m unittest -v` | Fixture tests, nothing fabricated |
| 2:40–3:00 | Attribution footer | "Generated from CoinGecko data, verified on Solana" |

Demo video link:
<!-- TODO(submitter): paste ≤3-min YouTube/Loom/X link here before submitting. -->

Screenshots (2–4) for this README:
<!-- TODO(submitter): add screenshots of recap.html here before submitting. -->

Live example captured 14 Dec 2026: [`example-recap.html`](example-recap.html) · [`example-recap.md`](example-recap.md)

## Limitations

- Universe is a curated 16-token watchlist, not the whole Solana market;
  missing CoinGecko rows are disclosed per run.
- Sector averages are simple (equal-weight) means of 24h/7d % changes.
- Narrative is template-grounded in the snapshot's own numbers; it asserts
  rotation as observed in these aggregates, not causality.
- Spotlight mint check is best-effort over public RPC (rate limits apply).

## Layout

```
recap.py        fetcher + sector/mover/breadth computation + HTML/Markdown renderers (single file)
test_recap.py   offline fixture tests
assets/         demo-intro.mp4 (title animation for the demo video)
example-recap.html / .md   live generated outputs
```
