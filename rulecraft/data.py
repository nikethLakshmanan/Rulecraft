"""Daily price data: committed CSVs in data/, refreshable from CoinGecko.

CoinGecko's free public API returns at most the last 365 days of daily
prices, so that is the backtest horizon. The CSVs are committed so backtests
and tests are reproducible offline.
"""

from __future__ import annotations

import csv
import datetime as dt
import json
import urllib.request
from dataclasses import dataclass
from decimal import Decimal
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parent.parent / "data"
COINGECKO_IDS = {"BTC": "bitcoin", "ETH": "ethereum", "SOL": "solana"}
COINGECKO_URL = "https://api.coingecko.com/api/v3/coins/{id}/market_chart?vs_currency=usd&days=365&interval=daily"


@dataclass(frozen=True)
class PriceSeries:
    asset: str
    prices: dict[dt.date, Decimal]

    @property
    def dates(self) -> list[dt.date]:
        return sorted(self.prices)

    def pct_change(self, day: dt.date, lookback_days: int) -> Decimal | None:
        """Percent change from `lookback_days` ago to `day`, e.g. Decimal('-8.5')."""
        now = self.prices.get(day)
        then = self.prices.get(day - dt.timedelta(days=lookback_days))
        if now is None or then is None:
            return None
        return (now / then - 1) * 100

    def window(self, start: dt.date | None = None, end: dt.date | None = None) -> list[dt.date]:
        return [d for d in self.dates if (start is None or d >= start) and (end is None or d <= end)]


def load_prices(asset: str, data_dir: Path = DATA_DIR) -> PriceSeries:
    path = data_dir / f"{asset}.csv"
    if not path.exists():
        raise FileNotFoundError(f"No price data for {asset} at {path}. Run `rulecraft refresh-data`.")
    with path.open() as f:
        prices = {dt.date.fromisoformat(r["date"]): Decimal(r["price_usd"]) for r in csv.DictReader(f)}
    return PriceSeries(asset, prices)


def fetch_coingecko(asset: str, timeout: float = 30) -> dict[dt.date, Decimal]:
    req = urllib.request.Request(
        COINGECKO_URL.format(id=COINGECKO_IDS[asset]), headers={"User-Agent": "rulecraft/0.1"}
    )
    with urllib.request.urlopen(req, timeout=timeout) as resp:
        payload = json.load(resp)
    prices: dict[dt.date, Decimal] = {}
    for ts_ms, price in payload["prices"]:
        day = dt.datetime.fromtimestamp(ts_ms / 1000, dt.UTC).date()
        prices.setdefault(day, Decimal(str(price)))  # first point of each UTC day (00:00 snapshot)
    return prices


def refresh(asset: str, data_dir: Path = DATA_DIR) -> PriceSeries:
    """Fetch the last 365 days and merge them into the cached CSV (old rows are kept)."""
    path = data_dir / f"{asset}.csv"
    existing = load_prices(asset, data_dir).prices if path.exists() else {}
    merged = {**existing, **fetch_coingecko(asset)}
    data_dir.mkdir(parents=True, exist_ok=True)
    with path.open("w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["date", "price_usd"])
        for d in sorted(merged):
            w.writerow([d.isoformat(), f"{merged[d]:.6f}"])
    return PriceSeries(asset, merged)
