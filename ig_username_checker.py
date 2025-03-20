import requests
import string
import concurrent.futures
import logging
import argparse
import sys  # Added import
from itertools import product

# Instagram profile URL template
INSTAGRAM_URL = "https://www.instagram.com/{}/"

# Customize with a prefix/suffix (set to "" if not needed)
PREFIX = ""
SUFFIX = ""

# Configure logging
logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

def is_username_available(username):
    """Check if an Instagram username is available."""
    url = INSTAGRAM_URL.format(username)
    try:
        response = requests.get(url, allow_redirects=False)
        return response.status_code == 404  # If 404, username is available
    except requests.RequestException as e:
        logging.error(f"Error checking username {username}: {e}")
        return False

def generate_all_usernames(length):
    """Generate all possible usernames of a given length."""
    characters = string.ascii_lowercase + string.digits
    for username_tuple in product(characters, repeat=length):
        yield PREFIX + ''.join(username_tuple) + SUFFIX

def find_shortest_available_username():
    """Find the shortest available Instagram username with 1 to 4 letters."""
    for length in range(1, 5):  # Check lengths 1 to 4
        logging.info(f"Checking usernames of length {length}...")

        with concurrent.futures.ThreadPoolExecutor(max_workers=10) as executor:
            results = list(executor.map(is_username_available, generate_all_usernames(length)))
        
        available_usernames = [username for username, available in zip(generate_all_usernames(length), results) if available]
        
        if available_usernames:
            logging.info(f"Available usernames found: {available_usernames}")
            return available_usernames[0]  # Return the first available username

    return None  # No available username found

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="Find the shortest available Instagram username.")
    args = parser.parse_args()

    logging.info("Starting search for available usernames")
    available_username = find_shortest_available_username()
    if available_username:
        logging.info(f"✅ Available username found: {available_username}")
    else:
        logging.info("❌ No available username found in the given range.")
        sys.exit(1)  # Exit with status 1 if no username is found
