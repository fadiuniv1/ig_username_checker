# Instagram Username Checker

A small script that generates short usernames and checks whether Instagram reports them as available.

## Requirements

- Python 3.x
- `requests`

```sh
pip install requests
```

## Usage

```sh
python ig_username_checker.py
```

By default it checks lengths 1 to 4, at most 5000 names per length, with 5 concurrent requests and a half-second pause between lengths. Those limits exist because the full length-4 space is about 1.7 million names; searching all of it will get your IP rate-limited.

```sh
# shorter search, gentler on Instagram
python ig_username_checker.py --max-length 3 --workers 2 --delay 1 --max-requests 500

# remove the per-length cap (use with care)
python ig_username_checker.py --max-length 4 --max-requests 0
```

| Flag | Meaning | Default |
| --- | --- | --- |
| `--max-length` | longest username length (1-8) | `4` |
| `--workers` | concurrent requests (1-20) | `5` |
| `--delay` | seconds between lengths | `0.5` |
| `--max-requests` | request cap per length, `0` for unlimited | `5000` |
| `--prefix` | fixed prefix on every candidate | `PREFIX` in script |
| `--suffix` | fixed suffix on every candidate | `SUFFIX` in script |

A `404` response means available, any other status means taken. `403`/`429` stops the search with an error so you can retry later; network errors and timeouts are logged as unavailable. Each request has a 10-second timeout.

Use `--prefix` / `--suffix` for a fixed prefix or suffix (or edit the
`PREFIX` / `SUFFIX` constants at the top of the script). Combinations that
could exceed Instagram's 30-character username limit are rejected up front.

## Logging

Progress and results are logged to the console with the `logging` module.

## Exit codes

- `0`: an available username was found
- `1`: no available username found, or Instagram rate-limited the search

## Tests

```sh
python -m pytest -q
```

The tests mock HTTP responses and make no network requests.

## License

MIT. See `LICENSE`.
