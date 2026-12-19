"""Separate worker process; never executes application automation."""
import logging
import os
import socket
import time

from .queue import RedisJobs
from .semantic import configured_retriever


def main():
    logging.basicConfig(level=logging.INFO)
    store = RedisJobs.from_url(os.environ["DISCOVERY_REDIS_URL"])
    store.ensure_group()
    retrieve = configured_retriever()
    consumer = f"{socket.gethostname()}-{os.getpid()}"
    idle_ms = int(os.getenv("DISCOVERY_RECLAIM_MS", "120000"))
    while True:
        try:
            item = store.next(consumer,idle_ms)
            if item:
                store.handle(*item,retrieve)
        except Exception as exc:
            logging.warning("Worker dependency unavailable (%s)",type(exc).__name__)
            time.sleep(2)


if __name__ == "__main__":
    main()
