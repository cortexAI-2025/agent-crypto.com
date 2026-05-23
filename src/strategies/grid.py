import math
from typing import List, Dict, Optional
from loguru import logger

from src.client import CryptoComClient
from src.data.collector import DataCollector
from config.settings import GridConfig


class GridStrategy:
    """
    Grid Trading: place limit buy/sell orders at equal price intervals
    in a price range. Profit from price oscillations.
    """

    STRATEGY_NAME = "GRID"

    def __init__(self, client: CryptoComClient, collector: DataCollector, config: GridConfig):
        self.client = client
        self.collector = collector
        self.config = config
        self._grid_orders: List[Dict] = []
        self._initialized = False

    def _compute_grid_levels(self) -> List[float]:
        lower = self.config.lower_price
        upper = self.config.upper_price
        n = self.config.levels

        if lower >= upper or n < 2:
            logger.error("Invalid grid configuration: lower >= upper or levels < 2")
            return []

        step = (upper - lower) / (n - 1)
        return [round(lower + i * step, 8) for i in range(n)]

    def initialize(self) -> bool:
        if not self.config.enabled:
            return False

        symbol = self.config.symbol
        try:
            ticker = self.client.get_ticker(symbol)
            current_price = ticker["last"]
        except Exception as e:
            logger.error(f"Grid init: cannot get price for {symbol}: {e}")
            return False

        lower = self.config.lower_price
        upper = self.config.upper_price

        if current_price < lower or current_price > upper:
            logger.warning(
                f"Grid init: current price {current_price} is outside grid range "
                f"[{lower}, {upper}]. Adjust GRID_LOWER_PRICE / GRID_UPPER_PRICE."
            )

        levels = self._compute_grid_levels()
        if not levels:
            return False

        market_info = self.client.get_market_info(symbol)
        amount_per_level = self.config.amount_per_level

        buy_count = 0
        sell_count = 0

        for price in levels:
            amount_coin = amount_per_level / price
            amount_coin = self._round_amount(amount_coin, market_info)

            if price < current_price:
                order = self.client.place_limit_buy(symbol, amount_coin, price)
                if order:
                    self._grid_orders.append({"price": price, "side": "buy", "order": order})
                    buy_count += 1
            elif price > current_price:
                order = self.client.place_limit_sell(symbol, amount_coin, price)
                if order:
                    self._grid_orders.append({"price": price, "side": "sell", "order": order})
                    sell_count += 1

        logger.info(
            f"Grid initialized for {symbol}: {buy_count} buy orders + {sell_count} sell orders "
            f"| range [{lower}, {upper}] | {self.config.levels} levels"
        )
        self._initialized = True
        return True

    def monitor(self):
        if not self._initialized or not self.config.enabled:
            return

        symbol = self.config.symbol
        try:
            open_orders = self.client.get_open_orders(symbol)
            open_ids = {o["id"] for o in open_orders}

            for grid_order in self._grid_orders:
                order_id = grid_order["order"].get("id")
                if order_id and order_id not in open_ids and order_id != "dry-run":
                    side = grid_order["side"]
                    price = grid_order["price"]
                    logger.info(f"Grid order filled: {side} @ {price}")

                    self.collector.log_trade(
                        strategy=self.STRATEGY_NAME,
                        symbol=symbol,
                        side=side,
                        amount=grid_order["order"].get("amount", 0),
                        price=price,
                        order_id=order_id,
                        dry_run=self.client.dry_run,
                    )

            logger.debug(f"Grid monitor: {len(open_orders)} open orders for {symbol}")
        except Exception as e:
            logger.error(f"Grid monitor error: {e}")

    def cancel_grid(self):
        if not self.config.enabled:
            return
        symbol = self.config.symbol
        logger.info(f"Cancelling all grid orders for {symbol}")
        self.client.cancel_all_orders(symbol)
        self._grid_orders.clear()
        self._initialized = False

    def _round_amount(self, amount: float, market_info: Dict) -> float:
        precision = market_info.get("precision", {}).get("amount", 8)
        if precision < 1:
            decimal_places = int(-math.log10(precision))
            return round(amount, decimal_places)
        return round(amount, int(precision))
