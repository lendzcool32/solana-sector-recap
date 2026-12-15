"""Offline fixture tests. Run: python -m unittest -v"""

import unittest

from recap import (
    UNIVERSE,
    breadth,
    movers,
    render_html,
    render_markdown,
    sector_of,
    sector_stats,
)


def coin(cid, name, sym, ch24, ch7, mcap=1000.0, price=1.0):
    return {
        "id": cid, "name": name, "symbol": sym, "current_price": price,
        "market_cap": mcap,
        "price_change_percentage_24h_in_currency": ch24,
        "price_change_percentage_7d_in_currency": ch7,
    }


def fixture_by_id():
    coins = [
        coin("solana", "Solana", "sol", 2.0, 5.0),
        coin("jupiter-exchange-solana", "Jupiter", "jup", 6.0, 9.0),
        coin("raydium", "Raydium", "ray", 4.0, 7.0),
        coin("bonk", "Bonk", "bonk", -8.0, -12.0),
        coin("dogwifcoin", "dogwifhat", "wif", -4.0, -6.0),
        coin("helium", "Helium", "hnt", 1.0, -2.0),
    ]
    return {c["id"]: c for c in coins}


class TestSectorStats(unittest.TestCase):
    def test_aggregates_and_missing(self):
        stats = sector_stats(fixture_by_id())
        by_sector = {s["sector"]: s for s in stats}
        self.assertEqual(by_sector["DEX & trading"]["count"], 2)
        self.assertEqual(by_sector["DEX & trading"]["avg_24h_pct"], 5.0)
        self.assertEqual(by_sector["Memecoins"]["avg_7d_pct"], -9.0)
        # absent universe ids are reported missing, not invented
        self.assertIn("popcat", by_sector["Memecoins"]["missing"])

    def test_sector_of(self):
        self.assertEqual(sector_of("bonk"), "Memecoins")
        self.assertEqual(sector_of("unknown-coin"), "Other Solana")


class TestMoversBreadth(unittest.TestCase):
    def test_movers_order(self):
        gainers, losers = movers(fixture_by_id(), n=2)
        self.assertEqual(gainers[0]["id"], "jupiter-exchange-solana")
        self.assertEqual(losers[0]["id"], "bonk")

    def test_breadth(self):
        b = breadth(fixture_by_id())
        self.assertEqual(b["total"], 6)
        self.assertEqual(b["green"], 4)


class TestRender(unittest.TestCase):
    def _report(self):
        by_id = fixture_by_id()
        gainers, losers = movers(by_id)
        return {
            "generated_at": "2026-12-14T00:00:00+00:00",
            "coins_fetched": len(by_id),
            "missing_coin_ids": ["popcat"],
            "sectors": sector_stats(by_id),
            "gainers_24h": gainers,
            "losers_24h": losers,
            "breadth": breadth(by_id),
            "narrative": ["DEX & trading leads the last 24h at +5.00% average."],
            "spotlight": {"coin": "Jupiter", "symbol": "JUP", "mint": "Mint111",
                          "authorities": {"exists": True, "mint_authority": None, "freeze_authority": None}},
        }

    def test_html_and_markdown_render(self):
        report = self._report()
        html_doc = render_html(report)
        self.assertIn("Solana Sector Rotation Daily", html_doc)
        self.assertIn("<svg", html_doc)  # sector bar chart
        self.assertIn("Jupiter", html_doc)
        self.assertIn("coingecko.com/en/api", html_doc)
        md = render_markdown(report)
        self.assertIn("## Top gainers (24h)", md)
        self.assertIn("popcat", md)  # missing ids disclosed

    def test_html_escapes_token_name(self):
        report = self._report()
        report["gainers_24h"] = [dict(report["gainers_24h"][0], name="<script>alert(1)</script>")]
        out = render_html(report)
        self.assertNotIn("<script>alert(1)</script>", out)
        self.assertIn("&lt;script&gt;", out)


if __name__ == "__main__":
    unittest.main()
