import math
from datetime import datetime
from typing import Optional, Dict
from loguru import logger

from src.client import CryptoComClient
from src.data.collector import DataCollector
from config.settings import DCAConfig


class DCAStrategy:
    """
    Dollar Cost Averaging: buy a fixed USDT amount of a coin on schedule.
    """

    STRATEGY_NAME = "DCA"

    def __init__(self, client: CryptoComClient, collector: DataCollector, config: DCAConfig):
        self.client = client
        self.collector = collector
        self.config = config
        self._last_run: Optional[datetime] = None

    def should_run(self) -> bool:
        if not self.config.enabled:
            return False
        if self._last_run is None:
            return True

        now = datetime.utcnow()
        elapsed = (now - self._last_run).total_seconds()

        thresholds = {"hourly": 3600, "daily": 86400, "weekly": 604800}
        return elapsed >= thresholds.get(self.config.interval, 86400)

    def execute(self) -> Optional[Dict]:
        if not self.should_run():
            return None

        symbol = self.config.symbol
        amount_usdt = self.config.amount_usdt

        try:
            ticker = self.client.get_ticker(symbol)
            price = ticker["last"]

            if price <= 0:
                logger.warning(f"DCA: invalid price {price} for {symbol}")
                return None

            amount_coin = amount_usdt / price
            market_info = self.client.get_market_info(symbol)
            min_amount = market_info.get("limits", {}).get("amount", {}).get("min", 0)

            if amount_coin < min_amount:
                logger.warning(
                    f"DCA: calculated amount {amount_coin:.8f} is below minimum {min_amount}. "
                    f"Increase DCA_AMOUNT_USDT."
                )
                return None

            # Round to the allowed precision
            precision = market_info.get("precision", {}).get("amount", 8)
            decimal_places = int(-math.log10(precision)) if precision < 1 else int(precision)
            amount_coin = round(amount_coin, decimal_places)

            order = self.client.place_market_buy(symbol, amount_coin)
            if order:
                self._last_run = datetime.utcnow()
                self.collector.log_trade(
                    strategy=self.STRATEGY_NAME,
                    symbol=symbol,
                    side="buy",
                    amount=amount_coin,
                    price=price,
                    order_id=order.get("id", "unknown"),
                    dry_run=self.client.dry_run,
                )
                logger.info(
                    f"DCA executed: bought {amount_coin:.6f} {symbol.split('/')[0]} "
                    f"for ${amount_usdt:.2f} USDT @ ${price:,.4f}"
                )
            return order

        except Exception as e:
            logger.error(f"DCA execution error for {symbol}: {e}")
            return None

    def get_cost_basis(self) -> Dict:
        df = self.collector.get_trade_history(strategy=self.STRATEGY_NAME)
        if df.empty:
            return {"trades": 0, "total_invested": 0, "total_bought": 0, "avg_price": 0}

        symbol_df = df[df["symbol"] == self.config.symbol]
        total_invested = symbol_df["cost_usdt"].sum()
        total_bought = symbol_df["amount"].sum()
        avg_price = total_invested / total_bought if total_bought > 0 else 0

        return {
            "trades": len(symbol_df),
            "total_invested": round(total_invested, 2),
            "total_bought": round(total_bought, 8),
            "avg_price": round(avg_price, 4),
        }


