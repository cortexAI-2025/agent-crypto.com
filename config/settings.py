import os
from dataclasses import dataclass, field
from typing import Dict, List
from dotenv import load_dotenv

load_dotenv()


@dataclass
class DCAConfig:
    enabled: bool = False
    symbol: str = "BTC/USDT"
    amount_usdt: float = 20.0
    interval: str = "daily"


@dataclass
class GridConfig:
    enabled: bool = False
    symbol: str = "ETH/USDT"
    lower_price: float = 0.0
    upper_price: float = 0.0
    levels: int = 10
    amount_per_level: float = 50.0


@dataclass
class RebalanceConfig:
    enabled: bool = False
    allocations: Dict[str, float] = field(default_factory=dict)
    threshold_pct: float = 5.0


@dataclass
class Settings:
    api_key: str = ""
    api_secret: str = ""
    dry_run: bool = True
    trading_pairs: List[str] = field(default_factory=list)
    dca: DCAConfig = field(default_factory=DCAConfig)
    grid: GridConfig = field(default_factory=GridConfig)
    rebalance: RebalanceConfig = field(default_factory=RebalanceConfig)
    log_level: str = "INFO"
    telegram_bot_token: str = ""
    telegram_chat_id: str = ""

    def __post_init__(self):
        self.api_key = os.getenv("CRYPTO_COM_API_KEY", "")
        self.api_secret = os.getenv("CRYPTO_COM_API_SECRET", "")
        self.dry_run = os.getenv("DRY_RUN", "true").lower() == "true"
        self.log_level = os.getenv("LOG_LEVEL", "INFO")
        self.telegram_bot_token = os.getenv("TELEGRAM_BOT_TOKEN", "")
        self.telegram_chat_id = os.getenv("TELEGRAM_CHAT_ID", "")

        pairs_raw = os.getenv("TRADING_PAIRS", "BTC/USDT,ETH/USDT")
        self.trading_pairs = [p.strip() for p in pairs_raw.split(",")]

        self.dca = DCAConfig(
            enabled=os.getenv("DCA_ENABLED", "true").lower() == "true",
            symbol=os.getenv("DCA_SYMBOL", "BTC/USDT"),
            amount_usdt=float(os.getenv("DCA_AMOUNT_USDT", "20")),
            interval=os.getenv("DCA_INTERVAL", "daily"),
        )

        self.grid = GridConfig(
            enabled=os.getenv("GRID_ENABLED", "false").lower() == "true",
            symbol=os.getenv("GRID_SYMBOL", "ETH/USDT"),
            lower_price=float(os.getenv("GRID_LOWER_PRICE", "0")),
            upper_price=float(os.getenv("GRID_UPPER_PRICE", "0")),
            levels=int(os.getenv("GRID_LEVELS", "10")),
            amount_per_level=float(os.getenv("GRID_AMOUNT_PER_LEVEL", "50")),
        )

        raw_alloc = os.getenv("REBALANCE_ALLOCATIONS", "BTC:60,ETH:30,USDT:10")
        allocations = {}
        for item in raw_alloc.split(","):
            if ":" in item:
                coin, pct = item.strip().split(":")
                allocations[coin.strip()] = float(pct.strip())

        self.rebalance = RebalanceConfig(
            enabled=os.getenv("REBALANCE_ENABLED", "false").lower() == "true",
            allocations=allocations,
            threshold_pct=float(os.getenv("REBALANCE_THRESHOLD", "5")),
        )

    def validate(self) -> bool:
        if not self.api_key or self.api_key == "your_api_key_here":
            return False
        if not self.api_secret or self.api_secret == "your_api_secret_here":
            return False
        return True
