import argparse
import json
import sys
import urllib.error
import urllib.request


def request_json(base_url: str, path: str):
    request = urllib.request.Request(
        url=f"{base_url.rstrip('/')}{path}",
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return response.status, json.loads(response.read().decode("utf-8"))


def main():
    parser = argparse.ArgumentParser(
        description="Read-only smoke test for the trading research API."
    )
    parser.add_argument(
        "--base-url",
        default="http://127.0.0.1:8000",
        help="Backend base URL. Default: http://127.0.0.1:8000",
    )
    args = parser.parse_args()

    try:
        for path in ("/health", "/market-data/status"):
            status, payload = request_json(args.base_url, path)
            print(f"\n{path} — HTTP {status}")
            print(json.dumps(payload, indent=2))
            if status != 200:
                return 1
            if path == "/health" and payload.get("order_execution_enabled") is not False:
                print("Unsafe configuration: order execution must remain disabled.", file=sys.stderr)
                return 1
            if path == "/market-data/status" and payload.get("connected") is True:
                print("Unexpected provider connection before Groww setup.", file=sys.stderr)
                return 1
        return 0
    except urllib.error.HTTPError as exc:
        print(f"HTTP error {exc.code}: {exc.read().decode('utf-8', errors='replace')}", file=sys.stderr)
        return 1
    except Exception as exc:
        print(f"Smoke test failed: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
