import argparse
import json
import math
import statistics
import sys
import time
from concurrent.futures import ThreadPoolExecutor, as_completed
from urllib.error import HTTPError, URLError
from urllib.request import Request, urlopen


def percentile(values: list[float], fraction: float) -> float:
    ordered = sorted(values)
    index = max(0, min(len(ordered) - 1, math.ceil(len(ordered) * fraction) - 1))
    return ordered[index]


def send_request(url: str, message: str) -> tuple[float, float]:
    body = json.dumps({"message": message}).encode("utf-8")
    request = Request(
        f"{url.rstrip('/')}/v1/chat",
        data=body,
        headers={"Content-Type": "application/json"},
        method="POST",
    )
    started = time.perf_counter()
    with urlopen(request, timeout=600) as response:
        payload = json.loads(response.read())
    elapsed_ms = (time.perf_counter() - started) * 1000
    return elapsed_ms, float(payload["latency_ms"])


def main() -> int:
    parser = argparse.ArgumentParser(description="Send synthetic concurrent requests to the chat API.")
    parser.add_argument("--url", default="http://127.0.0.1:8000", help="Base URL of the API")
    parser.add_argument("--requests", type=int, default=20, help="Number of requests to send")
    parser.add_argument("--concurrency", type=int, default=4, help="Maximum concurrent requests")
    parser.add_argument(
        "--message",
        default="I have had a stressful day and could use a little encouragement.",
        help="Synthetic message sent to the API; do not use real sensitive data",
    )
    args = parser.parse_args()
    if args.requests < 1 or args.concurrency < 1:
        parser.error("--requests and --concurrency must both be positive")

    client_latencies: list[float] = []
    model_latencies: list[float] = []
    failures = 0
    started = time.perf_counter()
    with ThreadPoolExecutor(max_workers=args.concurrency) as executor:
        futures = [
            executor.submit(send_request, args.url, args.message)
            for _ in range(args.requests)
        ]
        for future in as_completed(futures):
            try:
                client_ms, model_ms = future.result()
                client_latencies.append(client_ms)
                model_latencies.append(model_ms)
            except (HTTPError, URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
                failures += 1
                print(f"Request failed: {exc}", file=sys.stderr)

    elapsed_seconds = time.perf_counter() - started
    print(f"Completed: {len(client_latencies)}/{args.requests}; failed: {failures}")
    if client_latencies:
        print(f"Throughput: {len(client_latencies) / elapsed_seconds:.2f} requests/second")
        print(
            "Client latency (ms): "
            f"median={statistics.median(client_latencies):.2f}, "
            f"p95={percentile(client_latencies, 0.95):.2f}"
        )
        print(
            "API generation latency (ms): "
            f"median={statistics.median(model_latencies):.2f}, "
            f"p95={percentile(model_latencies, 0.95):.2f}"
        )
    return 1 if failures else 0


if __name__ == "__main__":
    raise SystemExit(main())
