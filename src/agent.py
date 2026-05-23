import sys
import time
import schedule
from datetime import datetime
from loguru import logger

from config.settings import Settings
from src.client import CryptoComClient
from src.data.collector import DataCollector
from src.portfolio.manager import PortfolioManager
from src.strategies.dca import DCAStrategy
from src.strategies.grid import GridStrategy
from src.utils.notifier import TelegramNotifier


def setup_logger(log_level: str):
    logger.remove()
    logger.add(
        sys.stdout,
        level=log_level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | {message}",
        colorize=True,
    )
    logger.add(
        "logs/agent_{time:YYYY-MM-DD}.log",
        level=log_level,
        rotation="00:00",
        retention="30 days",
        format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {message}",
    )


class CryptoAgent:
    def __init__(self, settings: Settings):
        self.settings = settings
        self._running = False
        setup_logger(settings.log_level)

        self.client = CryptoComClient(
            api_key=settings.api_key,
            api_secret=settings.api_secret,
            dry_run=settings.dry_run,
        )
        self.collector = DataCollector(self.client)
        self.portfolio = PortfolioManager(self.client, settings.rebalance)
        self.dca = DCAStrategy(self.client, self.collector, settings.dca)
        self.grid = GridStrategy(self.client, self.collector, settings.grid)
        self.notifier = TelegramNotifier(settings.telegram_bot_token, settings.telegram_chat_id)

    def start(self):
        if not self.settings.validate():
            logger.error(
                "API credentials are missing or invalid. "
                "Copy .env.example to .env and fill in your credentials."
            )
            sys.exit(1)

        mode = "DRY-RUN (no real orders)" if self.settings.dry_run else "LIVE TRADING"
        logger.info(f"{'='*50}")
        logger.info(f"  Crypto.com Autonomous Agent")
        logger.info(f"  Mode: {mode}")
        logger.info(f"  Pairs: {', '.join(self.settings.trading_pairs)}")
        logger.info(f"  DCA: {'ON' if self.settings.dca.enabled else 'OFF'}")
        logger.info(f"  Grid: {'ON' if self.settings.grid.enabled else 'OFF'}")
        logger.info(f"  Rebalance: {'ON' if self.settings.rebalance.enabled else 'OFF'}")
        logger.info(f"{'='*50}")

        self.client.connect()
        self._running = True

        # Initial portfolio snapshot
        self._collect_market_data()
        self._print_portfolio()

        # Initialize grid if enabled
        if self.settings.grid.enabled:
            self.grid.initialize()

        # Schedule recurring tasks
        schedule.every(5).minutes.do(self._collect_market_data)
        schedule.every(15).minutes.do(self._print_portfolio)
        schedule.every(1).minutes.do(self._run_dca)
        schedule.every(2).minutes.do(self._monitor_grid)
        schedule.every(6).hours.do(self._run_rebalance)
        schedule.every(24).hours.do(self._daily_summary)

        logger.info("Agent is running. Press Ctrl+C to stop.")
        self._loop()

    def stop(self):
        self._running = False
        if self.settings.grid.enabled:
            logger.info("Cancelling grid orders on shutdown...")
            self.grid.cancel_grid()
        logger.info("Agent stopped.")

    def _loop(self):
        while self._running:
            schedule.run_pending()
            time.sleep(10)

    def _collect_market_data(self):
        for symbol in self.settings.trading_pairs:
            try:
                self.collector.fetch_and_store_ohlcv(symbol, "1h", 200)
                self.collector.fetch_and_store_ohlcv(symbol, "15m", 100)
            except Exception as e:
                logger.warning(f"Data collection error for {symbol}: {e}")

    def _print_portfolio(self):
        try:
            portfolio, total = self.portfolio.get_portfolio_value()
            logger.info(f"Portfolio total: ${total:,.2f} USDT")
            self.portfolio.print_portfolio()

            coins = list(portfolio.keys())
            prices = self.portfolio.get_prices(coins)
            self.collector.save_portfolio_snapshot(
                {c: portfolio[c]["amount"] for c in coins},
                prices,
            )
        except Exception as e:
            logger.error(f"Portfolio update error: {e}")

    def _run_dca(self):
        if not self.settings.dca.enabled:
            return
        try:
            order = self.dca.execute()
            if order:
                basis = self.dca.get_cost_basis()
                logger.info(
                    f"DCA cost basis | trades={basis['trades']} | "
                    f"invested=${basis['total_invested']:.2f} | "
                    f"avg_price=${basis['avg_price']:,.4f}"
                )
                self.notifier.notify_trade(
                    "DCA",
                    self.settings.dca.symbol,
                    "buy",
                    order.get("amount", 0),
                    order.get("price", 0),
                    self.settings.dry_run,
                )
        except Exception as e:
            logger.error(f"DCA run error: {e}")

    def _monitor_grid(self):
        if not self.settings.grid.enabled:
            return
        try:
            self.grid.monitor()
        except Exception as e:
            logger.error(f"Grid monitor error: {e}")

    def _run_rebalance(self):
        if not self.settings.rebalance.enabled:
            return
        try:
            actions = self.portfolio.check_rebalance_needed()
            if actions:
                logger.info(f"Rebalance needed: {len(actions)} adjustments")
                self.portfolio.execute_rebalance(dry_run=self.settings.dry_run)
        except Exception as e:
            logger.error(f"Rebalance error: {e}")

    def _daily_summary(self):
        try:
            portfolio, total = self.portfolio.get_portfolio_value()
            history = self.collector.get_portfolio_history(limit=2)
            change = ""
            if len(history) >= 2:
                prev = history.iloc[-2]["total_usdt"]
                delta = total - prev
                pct = (delta / prev * 100) if prev > 0 else 0
                sign = "+" if delta >= 0 else ""
                change = f" ({sign}{pct:.2f}%)"

            logger.info(f"Daily summary: Portfolio = ${total:,.2f} USDT{change}")
            self.notifier.notify_portfolio(total, self.settings.dry_run)

            dca_basis = self.dca.get_cost_basis()
            if dca_basis["trades"] > 0:
                logger.info(
                    f"DCA summary: {dca_basis['trades']} trades | "
                    f"${dca_basis['total_invested']:.2f} invested | "
                    f"avg price ${dca_basis['avg_price']:,.4f}"
                )
        except Exception as e:
            logger.error(f"Daily summary error: {e}")
