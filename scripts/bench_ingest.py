"""
Simple ingestion benchmark: generate synthetic CSV in-memory and post to API.
Records throughput and latency for a given row count and chunk size.
"""

import argparse
import io
import random
import time
from datetime import datetime, timedelta

import pandas as pd
import httpx


def generate_csv(rows: int) -> bytes:
    regions = ["Prague", "Turin", "London", "Berlin"]
    datasources = ["mobile_app", "cheap_mobile", "partner_feed"]
    start = datetime(2024, 1, 1)

    data = {
        "region": [],
        "origin_coord": [],
        "destination_coord": [],
        "datetime": [],
        "datasource": [],
    }

    for i in range(rows):
        region = random.choice(regions)
        o_lat = 50.0 + random.random() * 0.5
        o_lon = 14.0 + random.random() * 0.5
        d_lat = 50.0 + random.random() * 0.5
        d_lon = 14.0 + random.random() * 0.5
        ts = start + timedelta(minutes=i % 100000)
        ds = random.choice(datasources)

        data["region"].append(region)
        data["origin_coord"].append(f"{o_lat:.6f},{o_lon:.6f}")
        data["destination_coord"].append(f"{d_lat:.6f},{d_lon:.6f}")
        data["datetime"].append(ts.isoformat())
        data["datasource"].append(ds)

    df = pd.DataFrame(data)
    buf = io.StringIO()
    df.to_csv(buf, index=False)
    return buf.getvalue().encode()


def run_bench(api_url: str, api_key: str, rows: int, chunk_size: int) -> None:
    csv_bytes = generate_csv(rows)
    files = {"file": ("bench.csv", csv_bytes, "text/csv")}
    params = {"chunk_size": str(chunk_size)}
    headers = {"Authorization": f"Bearer {api_key}"} if api_key else {}

    with httpx.Client(timeout=60.0) as client:
        t0 = time.time()
        r = client.post(f"{api_url}/ingest", files=files, params=params, headers=headers)
        r.raise_for_status()
        job_id = r.json()["job_id"]

        # Stream SSE until completion
        with client.stream("GET", f"{api_url}/ingest/{job_id}/stream", headers=headers) as resp:
            last_status = None
            for line in resp.iter_lines():
                if not line or not line.startswith("data:"):
                    continue
                payload = line[len("data:") :].strip()
                last_status = payload
                if '"status": "completed"' in payload or '"status": "failed"' in payload:
                    break

        t1 = time.time()
        elapsed = t1 - t0
        rps = rows / elapsed if elapsed > 0 else 0
        print(f"rows={rows} chunk_size={chunk_size} elapsed_sec={elapsed:.2f} rows_per_sec={rps:.0f}")


def main() -> None:
    p = argparse.ArgumentParser()
    p.add_argument("--api", default="http://localhost:8000")
    p.add_argument("--key", default="")
    p.add_argument("--rows", type=int, default=100000)
    p.add_argument("--chunk", type=int, default=10000)
    args = p.parse_args()
    run_bench(args.api, args.key, args.rows, args.chunk)


if __name__ == "__main__":
    main()

