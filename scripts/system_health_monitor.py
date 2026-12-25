import argparse
import logging
import sys
from pathlib import Path

import psutil


def main():
    parser = argparse.ArgumentParser(
        description="Check host health once"
    )

    parser.add_argument("--threshold", type=int, default=80)
    parser.add_argument("--disk", default=Path.home().anchor)

    parser.add_argument("--max-processes", type=int, default=1000)
    args = parser.parse_args()

    if not 0 <= args.threshold <= 100:
        parser.error("Threshold must be between 0 and 100")

    if args.max_processes < 1:
        parser.error("Process limit must be positive")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler("system_health.log")
        ]
    )

    try:
        usage = {
            "CPU": psutil.cpu_percent(interval=1),
            "Memory": psutil.virtual_memory().percent,
            f"Disk {args.disk}": psutil.disk_usage(args.disk).percent
        }

        count = len(psutil.pids())

    except (OSError, psutil.Error) as error:
        logging.error("Check failed: %s", error)
        return 2

    alert = count > args.max_processes
    if alert:
        logging.warning("Processes: %d exceeds %d", count, args.max_processes)
    else:
        logging.info("Processes: %d", count)

    for name, value in usage.items():
        if value > args.threshold:
            logging.warning(
                "%s: %.1f%% exceeds %d%%",
                name, value, args.threshold
            )
            alert = True
        else:
            logging.info("%s: %.1f%%", name, value)

    return 1 if alert else 0


if __name__ == "__main__":
    sys.exit(main())