"""Local entry point; environment settings are loaded by run.sh."""

import asyncio
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from better_morning.main import EmailDeliveryError, is_dry_run_enabled, main
from better_morning.delivery.failure_notification import notify_generation_failure


if __name__ == "__main__":
    try:
        asyncio.run(main())
    except Exception as error:
        if not is_dry_run_enabled() and not isinstance(error, EmailDeliveryError):
            if notify_generation_failure(error):
                print("Generation failure notification sent.")
        raise
