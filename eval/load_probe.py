"""Latency and throughput probe for the assembly path.

Declared workload: POST /api/v1/scenarios/support-triage/run, N requests, C concurrent clients, each
request creates a new assembly (no Idempotency-Key). Reports p50, p95, p99 and requests per second.

Usage (from the project root):
    python eval/load_probe.py --base http://127.0.0.1:8210 --key-file <path-to-key> -n 200 -c 4
"""

import argparse
import asyncio
import statistics
import time
from pathlib import Path

import httpx


def percentile(sorted_values: list[float], fraction: float) -> float:
    if not sorted_values:
        return float("nan")
    index = min(len(sorted_values) - 1, max(0, round(fraction * (len(sorted_values) - 1))))
    return sorted_values[index]


async def run(base: str, key: str, total: int, concurrency: int) -> None:
    latencies: list[float] = []
    failures: list[int] = []
    queue: asyncio.Queue[int] = asyncio.Queue()
    for index in range(total):
        queue.put_nowait(index)

    async def worker(client: httpx.AsyncClient) -> None:
        while True:
            try:
                queue.get_nowait()
            except asyncio.QueueEmpty:
                return
            started = time.perf_counter()
            response = await client.post("/api/v1/scenarios/support-triage/run", json={})
            latencies.append((time.perf_counter() - started) * 1000)
            if response.status_code not in (200, 201):
                failures.append(response.status_code)

    async with httpx.AsyncClient(base_url=base, headers={"X-API-Key": key}, timeout=10) as client:
        started = time.perf_counter()
        await asyncio.gather(*(worker(client) for _ in range(concurrency)))
        elapsed = time.perf_counter() - started
    ordered = sorted(latencies)
    print(f"requests={len(latencies)} concurrency={concurrency} failures={len(failures)}")
    print(f"p50={percentile(ordered, 0.50):.1f}ms p95={percentile(ordered, 0.95):.1f}ms "
          f"p99={percentile(ordered, 0.99):.1f}ms mean={statistics.fmean(ordered):.1f}ms")
    print(f"throughput={len(latencies) / elapsed:.1f} req/s over {elapsed:.2f}s")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base", default="http://127.0.0.1:8210")
    parser.add_argument("--key-file", type=Path, required=True)
    parser.add_argument("-n", type=int, default=200)
    parser.add_argument("-c", type=int, default=4)
    args = parser.parse_args()
    asyncio.run(run(args.base, args.key_file.read_text().strip(), args.n, args.c))


if __name__ == "__main__":
    main()
