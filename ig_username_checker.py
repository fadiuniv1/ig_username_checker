import argparse
import concurrent.futures
import logging
import os
import string
import sys
import time
from itertools import islice, product

import requests

# Instagram profile URL template
INSTAGRAM_URL = "https://www.instagram.com/{}/"
INSTAGRAM_URL_ENV = "IG_USERNAME_CHECKER_BASE_URL"


def _url_template() -> str:
    return os.environ.get(INSTAGRAM_URL_ENV) or INSTAGRAM_URL

# Customize with a prefix/suffix (set to "" if not needed)
PREFIX = ""
SUFFIX = ""

REQUEST_TIMEOUT = 10
HEADERS = {"User-Agent": "Mozilla/5.0 (compatible; username-checker/1.0)"}
MAX_USERNAME_LENGTH = 30  # Instagram username limit

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')


class RateLimited(Exception):
    """Instagram refused further requests; the search should stop."""


def is_username_available(username):
    """Check if an Instagram username is available."""
    url = _url_template().format(username)
    try:
        response = requests.get(url, allow_redirects=False,
                                timeout=REQUEST_TIMEOUT, headers=HEADERS)
    except requests.Timeout:
        logging.warning("Timed out checking %s", username)
        return False
    except requests.RequestException as exc:
        logging.error("Error checking username %s: %s", username, exc)
        return False
    if response.status_code == 404:
        return True
    if response.status_code in (403, 429):
        raise RateLimited(response.status_code)
    return False


def _effective_affix(value, fallback):
    return fallback if value is None else value


def validate_affixes(prefix, suffix, max_length):
    """Raise ValueError if prefix + core + suffix can exceed Instagram's limit."""
    total = len(prefix) + len(suffix) + max_length
    if total > MAX_USERNAME_LENGTH:
        raise ValueError(
            f"prefix ({len(prefix)}) + suffix ({len(suffix)}) + --max-length "
            f"({max_length}) = {total} exceeds Instagram's "
            f"{MAX_USERNAME_LENGTH}-character username limit"
        )


def generate_all_usernames(length, prefix=None, suffix=None):
    """Generate all possible usernames of a given core length."""
    effective_prefix = _effective_affix(prefix, PREFIX)
    effective_suffix = _effective_affix(suffix, SUFFIX)
    characters = string.ascii_lowercase + string.digits
    for username_tuple in product(characters, repeat=length):
        yield effective_prefix + ''.join(username_tuple) + effective_suffix


BATCH_SIZE = 1000


def find_shortest_available_username(max_length=4, workers=5, delay=0.5, max_requests=5000,
                                     prefix=None, suffix=None):
    """Find the shortest available Instagram username up to max_length."""
    effective_prefix = _effective_affix(prefix, PREFIX)
    effective_suffix = _effective_affix(suffix, SUFFIX)
    validate_affixes(effective_prefix, effective_suffix, max_length)
    for length in range(1, max_length + 1):
        logging.info("Checking usernames of length %d...", length)
        candidates = generate_all_usernames(length, effective_prefix, effective_suffix)
        if max_requests > 0:
            candidates = islice(candidates, max_requests)
        if delay and length > 1:
            time.sleep(delay)
        checked = 0
        available = []
        try:
            with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
                # Stream candidates in bounded batches. With --max-requests 0 a
                # full length can hold billions of names, so listing them first
                # would exhaust memory before any request is sent.
                batch = list(islice(candidates, BATCH_SIZE))
                while batch:
                    checked += len(batch)
                    results = list(executor.map(is_username_available, batch))
                    available.extend(name for name, ok in zip(batch, results) if ok)
                    if available:
                        break
                    batch = list(islice(candidates, BATCH_SIZE))
        except RateLimited as exc:
            logging.error("Instagram rate-limited the search (HTTP %s). "
                          "Try again later with fewer workers.", exc.args[0])
            return None
        if available:
            logging.info("Available usernames found: %s", ", ".join(available[:10]))
            return available[0]
        if max_requests > 0 and checked >= max_requests:
            logging.warning("Stopped at --max-requests=%d for length %d. "
                            "Raise it or use --max-requests 0 to keep searching.",
                            max_requests, length)
    return None


def build_parser():
    parser = argparse.ArgumentParser(
        description="Find the shortest available Instagram username.")
    parser.add_argument("--max-length", type=int, default=4,
                        help="longest username length to try (1-8, default 4)")
    parser.add_argument("--workers", type=int, default=5,
                        help="concurrent requests (1-20, default 5)")
    parser.add_argument("--delay", type=float, default=0.5,
                        help="seconds to wait between lengths (default 0.5)")
    parser.add_argument("--max-requests", type=int, default=5000,
                        help="request cap per length, 0 for unlimited (default 5000)")
    parser.add_argument("--prefix", default=None,
                        help="fixed prefix prepended to every candidate (default: PREFIX in the script)")
    parser.add_argument("--suffix", default=None,
                        help="fixed suffix appended to every candidate (default: SUFFIX in the script)")
    return parser


if __name__ == "__main__":
    args = build_parser().parse_args()
    if not 1 <= args.max_length <= 8:
        sys.exit("--max-length must be between 1 and 8")
    if not 1 <= args.workers <= 20:
        sys.exit("--workers must be between 1 and 20")
    if args.delay < 0:
        sys.exit("--delay cannot be negative")
    if args.max_requests < 0:
        sys.exit("--max-requests cannot be negative")
    try:
        validate_affixes(_effective_affix(args.prefix, PREFIX),
                         _effective_affix(args.suffix, SUFFIX),
                         args.max_length)
    except ValueError as exc:
        sys.exit(str(exc))

    logging.info("Starting search for available usernames")
    available_username = find_shortest_available_username(
        args.max_length, args.workers, args.delay, args.max_requests,
        prefix=args.prefix, suffix=args.suffix)
    if available_username:
        logging.info("Available username found: %s", available_username)
    else:
        logging.info("No available username found in the given range.")
        sys.exit(1)
