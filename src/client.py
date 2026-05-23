import ccxt
from typing import Optional, List, Dict, Any
from loguru import logger


class CryptoComClient:
    def __init__(self, api_key: str, api_secret: str, dry_run: bool = True):
        self.dry_run = dry_run
        self.exchange = ccxt.cryptocom({
            "apiKey": api_key,
            "secret": api_secret,
            "enableRateLimit": True,
            "options": {"defaultType": "spot"},
        })
        self._markets_loaded = False

    def connect(self):
        try:
            self.exchange.load_markets()
            self._markets_loaded = True
            logger.info(f"Connected to Crypto.com | dry_run={self.dry_run}")
        except ccxt.AuthenticationError:
            logger.error("Authentication failed — check your API key and secret")
            raise
        except ccxt.NetworkError as e:
            logger.error(f"Network error during connection: {e}")
            raise

    def get_balance(self) -> Dict[str, Any]:
        balance = self.exchange.fetch_balance()
        return {
            coin: info
            for coin, info in balance["total"].items()
            if info and info > 0
        }

    def get_ticker(self, symbol: str) -> Dict[str, Any]:
        return self.exchange.fetch_ticker(symbol)

    def get_tickers(self, symbols: List[str]) -> Dict[str, Any]:
        return self.exchange.fetch_tickers(symbols)

    def get_ohlcv(self, symbol: str, timeframe: str = "1h", limit: int = 100) -> List:
        return self.exchange.fetch_ohlcv(symbol, timeframe, limit=limit)

    def get_open_orders(self, symbol: Optional[str] = None) -> List[Dict]:
        return self.exchange.fetch_open_orders(symbol)

    def get_closed_orders(self, symbol: Optional[str] = None, limit: int = 50) -> List[Dict]:
        return self.exchange.fetch_closed_orders(symbol, limit=limit)

    def get_my_trades(self, symbol: Optional[str] = None, limit: int = 50) -> List[Dict]:
        return self.exchange.fetch_my_trades(symbol, limit=limit)

    def place_market_buy(self, symbol: str, amount: float) -> Optional[Dict]:
        if self.dry_run:
            ticker = self.get_ticker(symbol)
            price = ticker["last"]
            logger.info(f"[DRY-RUN] Market BUY {amount:.6f} {symbol} @ ~{price:.4f}")
            return {"id": "dry-run", "symbol": symbol, "side": "buy", "amount": amount, "price": price, "status": "closed"}
        logger.info(f"Market BUY {amount:.6f} {symbol}")
        return self.exchange.create_market_buy_order(symbol, amount)

    def place_market_sell(self, symbol: str, amount: float) -> Optional[Dict]:
        if self.dry_run:
            ticker = self.get_ticker(symbol)
            price = ticker["last"]
            logger.info(f"[DRY-RUN] Market SELL {amount:.6f} {symbol} @ ~{price:.4f}")
            return {"id": "dry-run", "symbol": symbol, "side": "sell", "amount": amount, "price": price, "status": "closed"}
        logger.info(f"Market SELL {amount:.6f} {symbol}")
        return self.exchange.create_market_sell_order(symbol, amount)

    def place_limit_buy(self, symbol: str, amount: float, price: float) -> Optional[Dict]:
        if self.dry_run:
            logger.info(f"[DRY-RUN] Limit BUY {amount:.6f} {symbol} @ {price:.4f}")
            return {"id": "dry-run", "symbol": symbol, "side": "buy", "amount": amount, "price": price, "status": "open"}
        logger.info(f"Limit BUY {amount:.6f} {symbol} @ {price:.4f}")
        return self.exchange.create_limit_buy_order(symbol, amount, price)

    def place_limit_sell(self, symbol: str, amount: float, price: float) -> Optional[Dict]:
        if self.dry_run:
            logger.info(f"[DRY-RUN] Limit SELL {amount:.6f} {symbol} @ {price:.4f}")
            return {"id": "dry-run", "symbol": symbol, "side": "sell", "amount": amount, "price": price, "status": "open"}
        logger.info(f"Limit SELL {amount:.6f} {symbol} @ {price:.4f}")
        return self.exchange.create_limit_sell_order(symbol, amount, price)

    def cancel_order(self, order_id: str, symbol: str) -> Dict:
        if self.dry_run:
            logger.info(f"[DRY-RUN] Cancel order {order_id} for {symbol}")
            return {"id": order_id, "status": "canceled"}
        return self.exchange.cancel_order(order_id, symbol)

    def cancel_all_orders(self, symbol: str) -> List[Dict]:
        orders = self.get_open_orders(symbol)
        results = []
        for order in orders:
            results.append(self.cancel_order(order["id"], symbol))
        return results

    def get_market_info(self, symbol: str) -> Dict:
        return self.exchange.market(symbol)
