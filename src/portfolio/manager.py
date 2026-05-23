from typing import Dict, Tuple, List
from loguru import logger
from tabulate import tabulate

from src.client import CryptoComClient
from config.settings import RebalanceConfig


class PortfolioManager:
    def __init__(self, client: CryptoComClient, rebalance_config: RebalanceConfig):
        self.client = client
        self.config = rebalance_config

    def get_balances(self) -> Dict[str, float]:
        return self.client.get_balance()

    def get_prices(self, coins: List[str]) -> Dict[str, float]:
        symbols = [f"{coin}/USDT" for coin in coins if coin != "USDT"]
        prices = {"USDT/USDT": 1.0}
        if not symbols:
            return prices
        try:
            tickers = self.client.get_tickers(symbols)
            for sym, ticker in tickers.items():
                prices[sym] = ticker.get("last", 0) or 0
        except Exception as e:
            logger.warning(f"Failed to fetch batch tickers, falling back: {e}")
            for sym in symbols:
                try:
                    ticker = self.client.get_ticker(sym)
                    prices[sym] = ticker.get("last", 0) or 0
                except Exception:
                    prices[sym] = 0
        return prices

    def get_portfolio_value(self) -> Tuple[Dict[str, Dict], float]:
        balances = self.get_balances()
        prices = self.get_prices(list(balances.keys()))

        portfolio = {}
        total_usdt = 0.0

        for coin, amount in balances.items():
            if amount <= 0:
                continue
            if coin == "USDT":
                value = amount
                price = 1.0
            else:
                symbol = f"{coin}/USDT"
                price = prices.get(symbol, 0)
                value = amount * price

            portfolio[coin] = {
                "amount": amount,
                "price_usdt": price,
                "value_usdt": value,
            }
            total_usdt += value

        for coin in portfolio:
            pct = (portfolio[coin]["value_usdt"] / total_usdt * 100) if total_usdt > 0 else 0
            portfolio[coin]["allocation_pct"] = round(pct, 2)

        return portfolio, total_usdt

    def print_portfolio(self):
        portfolio, total = self.get_portfolio_value()
        rows = []
        for coin, data in sorted(portfolio.items(), key=lambda x: -x[1]["value_usdt"]):
            rows.append([
                coin,
                f"{data['amount']:.6f}",
                f"${data['price_usdt']:,.4f}",
                f"${data['value_usdt']:,.2f}",
                f"{data['allocation_pct']:.1f}%",
            ])
        rows.append(["", "", "TOTAL", f"${total:,.2f}", "100%"])
        print(tabulate(rows, headers=["Asset", "Amount", "Price", "Value (USDT)", "Allocation"]))

    def check_rebalance_needed(self) -> List[Dict]:
        if not self.config.enabled or not self.config.allocations:
            return []

        portfolio, total = self.get_portfolio_value()
        actions = []

        for coin, target_pct in self.config.allocations.items():
            current = portfolio.get(coin, {})
            current_pct = current.get("allocation_pct", 0)
            diff = target_pct - current_pct

            if abs(diff) > self.config.threshold_pct:
                current_value = current.get("value_usdt", 0)
                target_value = total * target_pct / 100
                delta_usdt = target_value - current_value

                price = current.get("price_usdt", 1) if coin != "USDT" else 1.0
                delta_amount = delta_usdt / price if price > 0 else 0

                actions.append({
                    "coin": coin,
                    "side": "buy" if delta_usdt > 0 else "sell",
                    "delta_usdt": abs(delta_usdt),
                    "delta_amount": abs(delta_amount),
                    "current_pct": current_pct,
                    "target_pct": target_pct,
                    "price": price,
                })

        return actions

    def execute_rebalance(self, dry_run: bool = True) -> List[Dict]:
        actions = self.check_rebalance_needed()
        if not actions:
            logger.info("Portfolio is balanced — no rebalance needed")
            return []

        executed = []
        for action in actions:
            coin = action["coin"]
            symbol = f"{coin}/USDT"
            amount = action["delta_amount"]
            side = action["side"]

            logger.info(
                f"Rebalance: {side.upper()} {amount:.6f} {coin} "
                f"({action['current_pct']:.1f}% -> {action['target_pct']:.1f}%)"
            )

            try:
                if side == "buy":
                    order = self.client.place_market_buy(symbol, amount)
                else:
                    order = self.client.place_market_sell(symbol, amount)
                executed.append({"action": action, "order": order})
            except Exception as e:
                logger.error(f"Rebalance order failed for {coin}: {e}")

        return executed
