import sqlite3
import os
import pandas as pd
from datetime import datetime
from typing import List, Dict, Any, Optional
from loguru import logger

from src.client import CryptoComClient

DB_PATH = os.path.join(os.path.dirname(__file__), "../../db/agent.db")


class DataCollector:
    def __init__(self, client: CryptoComClient):
        self.client = client
        self.db_path = os.path.abspath(DB_PATH)
        self._init_db()

    def _init_db(self):
        os.makedirs(os.path.dirname(self.db_path), exist_ok=True)
        with self._conn() as conn:
            conn.execute("""
                CREATE TABLE IF NOT EXISTS ohlcv (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    symbol TEXT NOT NULL,
                    timeframe TEXT NOT NULL,
                    ts INTEGER NOT NULL,
                    open REAL, high REAL, low REAL, close REAL, volume REAL,
                    UNIQUE(symbol, timeframe, ts)
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS portfolio_snapshots (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts INTEGER NOT NULL,
                    coin TEXT NOT NULL,
                    amount REAL,
                    value_usdt REAL
                )
            """)
            conn.execute("""
                CREATE TABLE IF NOT EXISTS trades_log (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    ts INTEGER NOT NULL,
                    strategy TEXT,
                    symbol TEXT,
                    side TEXT,
                    amount REAL,
                    price REAL,
                    cost_usdt REAL,
                    order_id TEXT,
                    dry_run INTEGER DEFAULT 0
                )
            """)
        logger.debug(f"Database initialized at {self.db_path}")

    def _conn(self) -> sqlite3.Connection:
        return sqlite3.connect(self.db_path)

    def fetch_and_store_ohlcv(self, symbol: str, timeframe: str = "1h", limit: int = 200):
        try:
            candles = self.client.get_ohlcv(symbol, timeframe, limit)
            with self._conn() as conn:
                conn.executemany(
                    "INSERT OR IGNORE INTO ohlcv (symbol, timeframe, ts, open, high, low, close, volume) VALUES (?,?,?,?,?,?,?,?)",
                    [(symbol, timeframe, c[0], c[1], c[2], c[3], c[4], c[5]) for c in candles]
                )
            logger.debug(f"Stored {len(candles)} candles for {symbol} {timeframe}")
            return candles
        except Exception as e:
            logger.error(f"Error fetching OHLCV for {symbol}: {e}")
            return []

    def get_ohlcv_df(self, symbol: str, timeframe: str = "1h", limit: int = 200) -> pd.DataFrame:
        with self._conn() as conn:
            df = pd.read_sql_query(
                "SELECT ts, open, high, low, close, volume FROM ohlcv WHERE symbol=? AND timeframe=? ORDER BY ts DESC LIMIT ?",
                conn, params=(symbol, timeframe, limit)
            )
        if df.empty:
            return df
        df["datetime"] = pd.to_datetime(df["ts"], unit="ms")
        df.set_index("datetime", inplace=True)
        return df.sort_index()

    def save_portfolio_snapshot(self, balances: Dict[str, float], prices: Dict[str, float]):
        ts = int(datetime.utcnow().timestamp() * 1000)
        rows = []
        for coin, amount in balances.items():
            if amount <= 0:
                continue
            if coin == "USDT":
                value = amount
            else:
                symbol = f"{coin}/USDT"
                value = amount * prices.get(symbol, 0)
            rows.append((ts, coin, amount, value))

        with self._conn() as conn:
            conn.executemany(
                "INSERT INTO portfolio_snapshots (ts, coin, amount, value_usdt) VALUES (?,?,?,?)",
                rows
            )
        logger.debug(f"Portfolio snapshot saved: {len(rows)} assets")

    def log_trade(self, strategy: str, symbol: str, side: str, amount: float,
                  price: float, order_id: str, dry_run: bool):
        ts = int(datetime.utcnow().timestamp() * 1000)
        with self._conn() as conn:
            conn.execute(
                "INSERT INTO trades_log (ts, strategy, symbol, side, amount, price, cost_usdt, order_id, dry_run) VALUES (?,?,?,?,?,?,?,?,?)",
                (ts, strategy, symbol, side, amount, price, amount * price, order_id, int(dry_run))
            )
        logger.info(f"Trade logged | {strategy} | {side} {amount:.6f} {symbol} @ {price:.4f}")

    def get_trade_history(self, strategy: Optional[str] = None, limit: int = 50) -> pd.DataFrame:
        with self._conn() as conn:
            if strategy:
                df = pd.read_sql_query(
                    "SELECT * FROM trades_log WHERE strategy=? ORDER BY ts DESC LIMIT ?",
                    conn, params=(strategy, limit)
                )
            else:
                df = pd.read_sql_query(
                    "SELECT * FROM trades_log ORDER BY ts DESC LIMIT ?",
                    conn, params=(limit,)
                )
        if not df.empty:
            df["datetime"] = pd.to_datetime(df["ts"], unit="ms")
        return df

    def get_portfolio_history(self, limit: int = 100) -> pd.DataFrame:
        with self._conn() as conn:
            df = pd.read_sql_query(
                """SELECT ts, SUM(value_usdt) as total_usdt FROM portfolio_snapshots
                   GROUP BY ts ORDER BY ts DESC LIMIT ?""",
                conn, params=(limit,)
            )
        if not df.empty:
            df["datetime"] = pd.to_datetime(df["ts"], unit="ms")
        return df
