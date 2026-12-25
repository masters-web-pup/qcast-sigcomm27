import argparse
import csv

# (scheme, non_witness_B, witness_B)
SCHEMES = [
    ("SegWit_Classical",    120,   97),
    ("SHRINCS_Compact_1",   120,  596),
    ("SHRINCS_SteadyState", 120, 2600),
    ("ML-DSA-44",           120, 3732),
    ("SHRINCS_Fallback",    120, 5825),
    ("SLH-DSA-128s",        120, 7888),
]

MAX_BLOCK_WU = 4_000_000
LINK_MBPS = 10.0
RTT_MS = 150.0
MEMPOOL_RAW_BYTES = 120 * 1024 * 1024  # ~120 MiB raw tx in 300 MiB RAM


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    rows = []
    for name, base_b, wit_b in SCHEMES:
        tx_bytes = base_b + wit_b
        tx_wu = 4 * base_b + wit_b
        max_txs_block = MAX_BLOCK_WU // tx_wu
        mempool_txs = MEMPOOL_RAW_BYTES // tx_bytes

        for miss_pct in range(1, 21):
            missed_txs = max_txs_block * (miss_pct / 100.0)
            miss_kib = (missed_txs * tx_bytes) / 1024.0
            ser_ms = (missed_txs * tx_bytes * 8.0) / (LINK_MBPS * 1e3)
            recovery_ms = RTT_MS + ser_ms
            rows.append({
                "scheme": name,
                "tx_bytes": tx_bytes,
                "tx_wu": tx_wu,
                "max_txs_4mwu": max_txs_block,
                "mempool_txs": mempool_txs,
                "miss_pct": miss_pct,
                "miss_kib": round(miss_kib, 2),
                "recovery_ms": round(recovery_ms, 2),
            })

    with open(args.out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} rows to {args.out}")


if __name__ == "__main__":
    main()
