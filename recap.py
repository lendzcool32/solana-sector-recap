#!/usr/bin/env python3
"""Solana Sector Rotation Daily — generated newsletter/recap from CoinGecko data.

Fetches one markets snapshot for a curated Solana-ecosystem universe, computes
sector aggregates (24h/7d), top movers, and market breadth, then renders:
  * a self-contained HTML page (sector bar chart, movers tables, narrative)
  * a Markdown newsletter a human can paste into X/Substack/Discord

For the largest 24h mover, it also pulls the token's Solana mint from
CoinGecko platform data and checks mint/freeze authorities over public
Solana JSON-RPC — spotlights are grounded, never vibes.

Stdlib only. Optional COINGECKO_API_KEY (free Demo key) raises rate limits.
"""

from __future__ import annotations

import argparse
import html
import json
import os
import statistics
import time
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone

COINGECKO_BASE = "https://api.coingecko.com/api/v3"
SOLANA_RPC = "https://api.mainnet-beta.solana.com"

# Curated Solana-ecosystem universe: sector -> CoinGecko coin ids.
# Ids CoinGecko doesn't return are reported in notes, never invented.
UNIVERSE = {
    "Solana core": ["solana"],
    "DEX & trading": ["jupiter-exchange-solana", "raydium", "orca", "drift-protocol"],
    "Liquid staking & MEV": ["marinade-staked-sol", "jito-governance-token"],
    "Memecoins": ["bonk", "dogwifcoin", "popcat"],
    "DePIN & AI infra": ["helium", "render-token", "io-net"],
    "Oracles & infra": ["pyth-network", "wormhole", "kamino", "chainlink"],
}


def http_json(url, *, method="GET", body=None, headers=None, timeout=25, retries=2):
    hdrs = {"User-Agent": "solana-sector-recap/1.0", "Accept": "application/json"}
    if headers:
        hdrs.update(headers)
    data = json.dumps(body).encode() if body is not None else None
    if data:
        hdrs["Content-Type"] = "application/json"
    for attempt in range(retries + 1):
        req = urllib.request.Request(url, data=data, headers=hdrs, method=method)
        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:
                return json.loads(resp.read().decode("utf-8", "replace"))
        except urllib.error.HTTPError as exc:
            if exc.code == 429 and attempt < retries:
                time.sleep(2 * (attempt + 1))
                continue
            raise RuntimeError(f"HTTP {exc.code} calling {url.split('?')[0]}") from exc
        except urllib.error.URLError as exc:
            if attempt < retries:
                time.sleep(1 + attempt)
                continue
            raise RuntimeError(f"network error calling {url.split('?')[0]}: {exc.reason}") from exc
    raise RuntimeError("request failed after retries")


def load_dotenv(path=".env"):
    if not os.path.isfile(path):
        return
    with open(path, encoding="utf-8") as fh:
        for line in fh:
            line = line.strip()
            if line and not line.startswith("#") and "=" in line:
                key, _, value = line.partition("=")
                os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


def fetch_markets(api_key=None, universe=UNIVERSE):
    ids = sorted({cid for cids in universe.values() for cid in cids})
    params = {
        "vs_currency": "usd",
        "ids": ",".join(ids),
        "order": "market_cap_desc",
        "per_page": 250,
        "page": 1,
        "sparkline": "false",
        "price_change_percentage": "24h,7d,30d",
    }
    headers = {"x-cg-demo-api-key": api_key} if api_key else {}
    url = f"{COINGECKO_BASE}/coins/markets?{urllib.parse.urlencode(params)}"
    rows = http_json(url, headers=headers)
    by_id = {r.get("id"): r for r in rows if isinstance(r, dict) and r.get("id")}
    return by_id, [cid for cid in ids if cid not in by_id]


def sector_of(coin_id, universe=UNIVERSE):
    for sector, cids in universe.items():
        if coin_id in cids:
            return sector
    return "Other Solana"


def sector_stats(by_id, universe=UNIVERSE):
    """Aggregate fetched coins per sector. Pure function (fixture-tested)."""
    stats = []
    for sector, cids in universe.items():
        coins = [by_id[c] for c in cids if c in by_id]
        if not coins:
            continue

        def avg(field):
            vals = [c.get(field) for c in coins if isinstance(c.get(field), (int, float))]
            return round(sum(vals) / len(vals), 2) if vals else None

        stats.append({
            "sector": sector,
            "count": len(coins),
            "missing": [c for c in cids if c not in by_id],
            "avg_24h_pct": avg("price_change_percentage_24h_in_currency"),
            "avg_7d_pct": avg("price_change_percentage_7d_in_currency"),
            "total_market_cap_usd": sum(c.get("market_cap") or 0 for c in coins),
            "tokens": [
                {
                    "symbol": (c.get("symbol") or "").upper(),
                    "change_24h_pct": c.get("price_change_percentage_24h_in_currency"),
                }
                for c in coins
            ],
        })
    return stats


def movers(by_id, n=5):
    coins = list(by_id.values())

    def key24(c):
        v = c.get("price_change_percentage_24h_in_currency")
        return v if isinstance(v, (int, float)) else float("-inf")

    gainers = sorted(coins, key=key24, reverse=True)[:n]
    losers = sorted(coins, key=lambda c: -key24(c) if key24(c) > float("-inf") else float("inf"))[:n]
    losers = [c for c in sorted(coins, key=key24) if isinstance(c.get("price_change_percentage_24h_in_currency"), (int, float))][:n]
    return gainers, losers


def breadth(by_id):
    vals = [c.get("price_change_percentage_24h_in_currency") for c in by_id.values()
            if isinstance(c.get("price_change_percentage_24h_in_currency"), (int, float))]
    if not vals:
        return None
    green = sum(1 for v in vals if v >= 0)
    return {"total": len(vals), "green": green, "green_pct": round(green / len(vals) * 100, 1),
            "median_24h_pct": round(statistics.median(vals), 2)}


def rotation_narrative(stats, movers_gainers, movers_losers, breadth_info):
    sentences = []
    with24 = [s for s in stats if s.get("avg_24h_pct") is not None]
    with7 = [s for s in stats if s.get("avg_7d_pct") is not None]
    if with24 and with7:
        lead24 = max(with24, key=lambda s: s["avg_24h_pct"])
        lead7 = max(with7, key=lambda s: s["avg_7d_pct"])
        sentences.append(
            f"7-day sector leader is {lead7['sector']} ({lead7['avg_7d_pct']:+.2f}% avg), "
            f"while the 24-hour leader is {lead24['sector']} ({lead24['avg_24h_pct']:+.2f}% avg)."
        )
        if lead24["sector"] != lead7["sector"]:
            sentences.append(
                f"Money rotated today toward {lead24['sector']} — it leads the last 24h without "
                f"leading the week, the classic early-rotation signature in this universe."
            )
    if breadth_info:
        sentences.append(
            f"Breadth: {breadth_info['green']}/{breadth_info['total']} tracked Solana tokens are green "
            f"on 24h ({breadth_info['green_pct']}%), median move {breadth_info['median_24h_pct']:+.2f}%."
        )
    if movers_gainers:
        top = movers_gainers[0]
        sentences.append(
            f"Biggest 24h gainer in the universe: {top.get('name')} ({(top.get('symbol') or '').upper()}) "
            f"at {top.get('price_change_percentage_24h_in_currency'):+.2f}% (sector: {sector_of(top.get('id'))})."
        )
    if movers_losers:
        bot = movers_losers[0]
        sentences.append(
            f"Weakest: {bot.get('name')} ({(bot.get('symbol') or '').upper()}) "
            f"at {bot.get('price_change_percentage_24h_in_currency'):+.2f}% (sector: {sector_of(bot.get('id'))})."
        )
    sentences.append("All figures are a CoinGecko snapshot at generation time — see sources in the report.")
    return sentences


def solana_mint_authorities(mint_address):
    payload = http_json(
        SOLANA_RPC, method="POST",
        body={"jsonrpc": "2.0", "id": 1, "method": "getAccountInfo",
              "params": [mint_address, {"encoding": "jsonParsed", "commitment": "finalized"}]},
    )
    value = ((payload.get("result") or {}).get("value") or {})
    parsed = ((value.get("data") or {}).get("parsed") or {})
    info = parsed.get("info") or {}
    if not info:
        return {"exists": False}
    return {
        "exists": True,
        "mint_authority": info.get("mintAuthority"),
        "freeze_authority": info.get("freezeAuthority"),
        "ui_supply": info.get("supply"),
        "decimals": info.get("decimals"),
    }


def spotlight_for_top_gainer(by_id, api_key=None):
    """For the #1 gainer: resolve Solana mint via CoinGecko, check authorities."""
    gainers, _ = movers(by_id, n=1)
    if not gainers:
        return None
    coin = gainers[0]
    headers = {"x-cg-demo-api-key": api_key} if api_key else {}
    try:
        detail = http_json(
            f"{COINGECKO_BASE}/coins/{urllib.parse.quote(coin.get('id'), safe='')}"
            "?localization=false&tickers=false&market_data=false&community_data=false&developer_data=false",
            headers=headers,
        )
    except RuntimeError:
        return {"coin": coin.get("name"), "note": "CoinGecko detail lookup failed"}
    platforms = detail.get("platforms") or {}
    mint = platforms.get("solana") if isinstance(platforms, dict) else None
    if not mint:
        return {"coin": coin.get("name"), "symbol": (coin.get("symbol") or "").upper(),
                "note": "no Solana mint listed in CoinGecko platform data"}
    try:
        auth = solana_mint_authorities(mint)
    except RuntimeError as exc:
        return {"coin": coin.get("name"), "symbol": (coin.get("symbol") or "").upper(),
                "mint": mint, "note": f"Solana RPC check failed: {exc}"}
    return {"coin": coin.get("name"), "symbol": (coin.get("symbol") or "").upper(),
            "mint": mint, "authorities": auth}


def build_report(api_key=None, generated_at=None):
    by_id, missing_global = fetch_markets(api_key=api_key)
    stats = sector_stats(by_id)
    gainers, losers = movers(by_id)
    breadth_info = breadth(by_id)
    spotlight = spotlight_for_top_gainer(by_id, api_key=api_key)
    return {
        "generated_at": generated_at or datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "coins_fetched": len(by_id),
        "missing_coin_ids": missing_global,
        "sectors": stats,
        "gainers_24h": gainers,
        "losers_24h": losers,
        "breadth": breadth_info,
        "narrative": rotation_narrative(stats, gainers, losers, breadth_info),
        "spotlight": spotlight,
    }


def _usd(v):
    return "n/a" if not isinstance(v, (int, float)) else f"${v:,.0f}"


def _pct(v):
    return "n/a" if not isinstance(v, (int, float)) else f"{v:+.2f}%"


def esc(v):
    return html.escape("" if v is None else str(v), quote=True)


def sector_bar_svg(stats, width=720, bar_h=26):
    rows = [s for s in stats if s.get("avg_24h_pct") is not None]
    if not rows:
        return "<p>No sector data.</p>"
    rows.sort(key=lambda s: s["avg_24h_pct"])
    vmax = max(abs(s["avg_24h_pct"]) for s in rows) or 1.0
    mid = width * 0.38
    scale = (width * 0.55) / vmax
    parts = [f"<svg viewBox='0 0 {width} {len(rows) * (bar_h + 10) + 10}' style='width:100%;height:auto;display:block' role='img' aria-label='sector 24h change'>"]
    y = 6
    for s in rows:
        v = s["avg_24h_pct"]
        w = abs(v) * scale
        x = mid if v >= 0 else mid - w
        color = "#4ade80" if v >= 0 else "#f87171"
        parts.append(
            f"<text x='0' y='{y + bar_h - 6}' fill='#cbd5e1' font-size='12'>{esc(s['sector'])}</text>"
            f"<rect x='{x:.1f}' y='{y}' width='{max(w,1):.1f}' height='{bar_h - 8}' fill='{color}' rx='3'/>"
            f"<text x='{mid + (w + 6 if v >= 0 else -w - 6):.1f}' y='{y + bar_h - 6}' fill='#94a3b8' font-size='11' "
            f"text-anchor='{'start' if v >= 0 else 'end'}'>{v:+.2f}%</text>"
        )
        y += bar_h + 10
    parts.append(f"<line x1='{mid}' y1='0' x2='{mid}' y2='{y}' stroke='#334155'/>")
    parts.append("</svg>")
    return "".join(parts)


def render_html(report):
    def mover_rows(coins):
        return "".join(
            f"<tr><td>{esc(c.get('name'))} ({esc((c.get('symbol') or '').upper())})</td>"
            f"<td>{esc(sector_of(c.get('id')))}</td><td class='num'>{_usd(c.get('current_price')) if isinstance(c.get('current_price'), float) else '$' + str(c.get('current_price'))}</td>"
            f"<td class='num'>{_pct(c.get('price_change_percentage_24h_in_currency'))}</td>"
            f"<td class='num'>{_pct(c.get('price_change_percentage_7d_in_currency'))}</td>"
            f"<td class='num'>{_usd(c.get('market_cap'))}</td></tr>"
            for c in coins
        )

    narrative = "".join(f"<li>{esc(s)}</li>" for s in report.get("narrative", []))
    spotlight = report.get("spotlight") or {}
    auth = spotlight.get("authorities") or {}
    if spotlight.get("mint") and auth.get("exists"):
        spot_html = (
            f"<p><b>{esc(spotlight.get('coin'))} ({esc(spotlight.get('symbol'))})</b> — Solana mint "
            f"<code>{esc(spotlight.get('mint'))}</code>: mint authority <code>{esc(auth.get('mint_authority') or 'none (revoked)')}</code>, "
            f"freeze authority <code>{esc(auth.get('freeze_authority') or 'none (revoked)')}</code> "
            f"(<a href='https://explorer.solana.com/address/{esc(spotlight.get('mint'))}'>verify on Solana Explorer</a>).</p>"
        )
    elif spotlight:
        spot_html = f"<p><b>{esc(spotlight.get('coin'))}</b> spotlight: {esc(spotlight.get('note') or 'unavailable')}</p>"
    else:
        spot_html = "<p>No spotlight available.</p>"

    sector_rows = "".join(
        f"<tr><td>{esc(s['sector'])}</td><td class='num'>{s['count']}</td>"
        f"<td class='num'>{_pct(s.get('avg_24h_pct'))}</td><td class='num'>{_pct(s.get('avg_7d_pct'))}</td>"
        f"<td class='num'>{_usd(s.get('total_market_cap_usd'))}</td></tr>"
        for s in report.get("sectors", [])
    )
    missing = report.get("missing_coin_ids") or []
    missing_note = f"<p class='muted'>CoinGecko returned no market row for: {', '.join(esc(m) for m in missing)} (excluded, not invented).</p>" if missing else ""
    return f"""<!DOCTYPE html><html lang="en"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Solana Sector Rotation Daily — {esc(report.get('generated_at'))}</title>
<style>body{{margin:0;font-family:system-ui,Segoe UI,Roboto,sans-serif;background:#0b1220;color:#e2e8f0}}
main{{max-width:1000px;margin:0 auto;padding:24px}} h1{{font-size:28px;margin:0 0 4px}} h2{{font-size:18px;margin:18px 0 8px}}
.card{{background:#111a2e;border:1px solid #1e293b;border-radius:12px;padding:16px;margin:14px 0}}
table{{border-collapse:collapse;width:100%;font-size:14px}} th,td{{padding:6px 8px;border-bottom:1px solid #1e293b;text-align:left}}
.num{{text-align:right;font-variant-numeric:tabular-nums}} .muted{{color:#94a3b8;font-size:13px}} a{{color:#38bdf8}}</style></head>
<body><main>
<h1>Solana Sector Rotation Daily</h1>
<p class="muted">Generated {esc(report.get('generated_at'))} UTC · {esc(report.get('coins_fetched'))} Solana-ecosystem tokens tracked · a 2-minute read</p>
<section class="card"><h2>The short story</h2><ul>{narrative}</ul></section>
<section class="card"><h2>Sector 24h average change</h2>{sector_bar_svg(report.get('sectors', []))}</section>
<section class="card"><h2>Sectors</h2><table><thead><tr><th>Sector</th><th>Tokens</th><th>Avg 24h</th><th>Avg 7d</th><th>Combined mcap</th></tr></thead><tbody>{sector_rows}</tbody></table>{missing_note}</section>
<section class="card"><h2>Top gainers (24h)</h2><table><thead><tr><th>Token</th><th>Sector</th><th>Price</th><th>24h</th><th>7d</th><th>Mcap</th></tr></thead><tbody>{mover_rows(report.get('gainers_24h', []))}</tbody></table></section>
<section class="card"><h2>Weakest (24h)</h2><table><thead><tr><th>Token</th><th>Sector</th><th>Price</th><th>24h</th><th>7d</th><th>Mcap</th></tr></thead><tbody>{mover_rows(report.get('losers_24h', []))}</tbody></table></section>
<section class="card"><h2>Spotlight: biggest mover's Solana mint</h2>{spot_html}</section>
<p class="muted">Market data via <a href="https://www.coingecko.com/en/api">CoinGecko API</a> · Solana checks via public JSON-RPC ·
Generated by solana-sector-recap · Research tool, not financial advice.</p>
</main></body></html>"""


def render_markdown(report):
    lines = [
        f"# Solana Sector Rotation Daily — {report.get('generated_at')}",
        "",
        f"_{report.get('coins_fetched')} Solana-ecosystem tokens tracked · 2-minute read_",
        "",
        "## The short story",
        "",
    ]
    lines += [f"- {s}" for s in report.get("narrative", [])]
    lines += ["", "## Sectors", "", "| Sector | Tokens | Avg 24h | Avg 7d | Combined mcap |", "|---|---:|---:|---:|---:|"]
    for s in report.get("sectors", []):
        lines.append(f"| {s['sector']} | {s['count']} | {_pct(s.get('avg_24h_pct'))} | {_pct(s.get('avg_7d_pct'))} | {_usd(s.get('total_market_cap_usd'))} |")
    lines += ["", "## Top gainers (24h)", "", "| Token | Sector | 24h | 7d | Mcap |", "|---|---|---:|---:|---:|"]
    for c in report.get("gainers_24h", []):
        lines.append(f"| {c.get('name')} ({(c.get('symbol') or '').upper()}) | {sector_of(c.get('id'))} | {_pct(c.get('price_change_percentage_24h_in_currency'))} | {_pct(c.get('price_change_percentage_7d_in_currency'))} | {_usd(c.get('market_cap'))} |")
    lines += ["", "## Weakest (24h)", "", "| Token | Sector | 24h | 7d | Mcap |", "|---|---|---:|---:|---:|"]
    for c in report.get("losers_24h", []):
        lines.append(f"| {c.get('name')} ({(c.get('symbol') or '').upper()}) | {sector_of(c.get('id'))} | {_pct(c.get('price_change_percentage_24h_in_currency'))} | {_pct(c.get('price_change_percentage_7d_in_currency'))} | {_usd(c.get('market_cap'))} |")
    spotlight = report.get("spotlight") or {}
    auth = spotlight.get("authorities") or {}
    lines += ["", "## Spotlight: biggest mover's Solana mint", ""]
    if spotlight.get("mint") and auth.get("exists"):
        lines.append(
            f"{spotlight.get('coin')} ({spotlight.get('symbol')}) — mint `{spotlight['mint']}`: "
            f"mint authority `{auth.get('mint_authority') or 'none (revoked)'}`, "
            f"freeze authority `{auth.get('freeze_authority') or 'none (revoked)'}`."
        )
    else:
        lines.append(f"{spotlight.get('coin') or 'unavailable'} — {spotlight.get('note') or 'unavailable'}")
    if report.get("missing_coin_ids"):
        lines += ["", f"CoinGecko returned no row for: {', '.join(report['missing_coin_ids'])} (excluded, not invented)."]
    lines += ["", "Market data via CoinGecko API (https://www.coingecko.com/en/api) · Research tool, not financial advice.", ""]
    return "\n".join(lines)


def main(argv=None):
    load_dotenv()
    parser = argparse.ArgumentParser(description="Solana sector daily recap/newsletter generator.")
    parser.add_argument("--html-out", default="recap.html")
    parser.add_argument("--md-out", default="recap.md")
    parser.add_argument("--json-out", default=None)
    parser.add_argument("--api-key", default=os.environ.get("COINGECKO_API_KEY"))
    args = parser.parse_args(argv)
    report = build_report(api_key=args.api_key)
    with open(args.html_out, "w", encoding="utf-8") as fh:
        fh.write(render_html(report))
    with open(args.md_out, "w", encoding="utf-8") as fh:
        fh.write(render_markdown(report))
    if args.json_out:
        with open(args.json_out, "w", encoding="utf-8") as fh:
            json.dump(report, fh, indent=2, default=str)
    print(render_markdown(report))
    print(f"[wrote {args.html_out} and {args.md_out}]")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
