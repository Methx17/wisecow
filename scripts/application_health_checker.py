import argparse
import logging
import math
import sys
import time
from pathlib import Path
from urllib.parse import urlparse

import requests


def check_application(url, timeout, certificate):
    start_time = time.perf_counter()

    try:
        response = requests.get(
            url,
            timeout=timeout,
            verify=certificate if certificate else True,
            allow_redirects=False
        )

        response_time = (
            time.perf_counter() - start_time
        ) * 1000

        if 200 <= response.status_code < 300:
            logging.info(
                "UP | URL: %s | Status: %d | Response: %.2f ms",
                url,
                response.status_code,
                response_time
            )
            return 0

        logging.warning(
            "UNHEALTHY | URL: %s | Status: %d | Response: %.2f ms",
            url,
            response.status_code,
            response_time
        )
        return 1

    except requests.exceptions.SSLError:
        logging.error("SSL certificate error | URL: %s", url)
        return 1

    except requests.exceptions.Timeout:
        logging.error("Request timed out | URL: %s", url)
        return 1

    except requests.exceptions.ConnectionError:
        logging.error("Connection failed | URL: %s", url)
        return 1

    except (requests.exceptions.RequestException, OSError) as error:
        logging.error("Health check failed: %s", error)
        return 2


def main():
    parser = argparse.ArgumentParser(
        description="Application Health Checker"
    )

    parser.add_argument(
        "--url",
        required=True,
        help="Application URL to monitor"
    )

    parser.add_argument(
        "--timeout",
        type=float,
        default=10,
        help="Request timeout in seconds"
    )

    parser.add_argument(
        "--cert",
        help="Path to a trusted TLS certificate"
    )

    args = parser.parse_args()

    try:
        parsed_url = urlparse(args.url)
        valid_url = (
            parsed_url.scheme in ("http", "https")
            and parsed_url.hostname
            and parsed_url.username is None
            and parsed_url.port != 0
        )
    except ValueError:
        valid_url = False

    if not valid_url:
        parser.error("Provide a valid HTTP or HTTPS URL without embedded credentials")

    if not math.isfinite(args.timeout) or args.timeout <= 0:
        parser.error("Timeout must be greater than zero")

    if args.cert and not Path(args.cert).is_file():
        parser.error("Certificate file does not exist")

    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(message)s",
        handlers=[
            logging.StreamHandler(),
            logging.FileHandler("application_health.log")
        ]
    )

    return check_application(
        args.url,
        args.timeout,
        args.cert
    )


if __name__ == "__main__":
    sys.exit(main())
