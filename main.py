#!/usr/bin/env python3
import signal
import sys
from config.settings import Settings
from src.agent import CryptoAgent


def main():
    settings = Settings()
    agent = CryptoAgent(settings)

    def _shutdown(sig, frame):
        agent.stop()
        sys.exit(0)

    signal.signal(signal.SIGINT, _shutdown)
    signal.signal(signal.SIGTERM, _shutdown)

    agent.start()


if __name__ == "__main__":
    main()
