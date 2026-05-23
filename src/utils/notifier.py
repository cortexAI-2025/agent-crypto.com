import requests
from loguru import logger


class TelegramNotifier:
    def __init__(self, bot_token: str, chat_id: str):
        self.bot_token = bot_token
        self.chat_id = chat_id
        self.enabled = bool(bot_token and chat_id)

    def send(self, message: str):
        if not self.enabled:
            return
        url = f"https://api.telegram.org/bot{self.bot_token}/sendMessage"
        try:
            resp = requests.post(url, json={"chat_id": self.chat_id, "text": message, "parse_mode": "Markdown"}, timeout=10)
            resp.raise_for_status()
        except Exception as e:
            logger.warning(f"Telegram notification failed: {e}")

    def notify_trade(self, strategy: str, symbol: str, side: str, amount: float, price: float, dry_run: bool):
        mode = "[DRY-RUN] " if dry_run else ""
        emoji = "🟢" if side == "buy" else "🔴"
        msg = (
            f"{emoji} *{mode}{strategy} Trade*\n"
            f"Pair: `{symbol}`\n"
            f"Side: `{side.upper()}`\n"
            f"Amount: `{amount:.6f}`\n"
            f"Price: `${price:,.4f}`\n"
            f"Value: `${amount * price:,.2f} USDT`"
        )
        self.send(msg)

    def notify_portfolio(self, total_usdt: float, dry_run: bool):
        mode = "[DRY-RUN] " if dry_run else ""
        msg = f"📊 *{mode}Portfolio Update*\nTotal Value: `${total_usdt:,.2f} USDT`"
        self.send(msg)
