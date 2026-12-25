import argparse
import csv
import heapq
import math
import random
from pathlib import Path
import numpy as np

# Measured Phase 1b timings (ms) on AMD EPYC 9V74
RS_DECODE_MS = 0.02135
MERKLE_VERIFY_MS = 0.04064
PROOF_BYTES = 256 * 1024  # 256 KiB

REGIONS = ["NA", "EU", "Asia", "Oceania"]
REGION_WEIGHTS = [0.40, 0.35, 0.18, 0.07]

# Inter-region base RTT matrix (ms), calibrated to Ethereum Xatu / WAN averages
RTT_MATRIX = {
    ("NA", "NA"): 35,      ("NA", "EU"): 90,      ("NA", "Asia"): 165,    ("NA", "Oceania"): 185,
    ("EU", "NA"): 90,      ("EU", "EU"): 28,      ("EU", "Asia"): 175,    ("EU", "Oceania"): 260,
    ("Asia", "NA"): 165,   ("Asia", "EU"): 175,   ("Asia", "Asia"): 45,   ("Asia", "Oceania"): 115,
    ("Oceania", "NA"): 185,("Oceania", "EU"): 260,("Oceania", "Asia"): 115,("Oceania", "Oceania"): 30,
}


def build_network(n_nodes: int, seed: int, home_mbps: float, regional_cluster: bool):
    rng = random.Random(seed)
    nodes_region = rng.choices(REGIONS, weights=REGION_WEIGHTS, k=n_nodes)
    # 80% residential (home_mbps), 20% datacenter (1000 Mbps)
    nodes_bw = [home_mbps if rng.random() < 0.80 else 1000.0 for _ in range(n_nodes)]

    # Build degree D=8 overlay mesh
    adj = [[] for _ in range(n_nodes)]
    by_region = {r: [i for i, reg in enumerate(nodes_region) if reg == r] for r in REGIONS}

    for u in range(n_nodes):
        peers = set()
        if regional_cluster:
            # Perigee-style: 6 regional peers + 2 random global peers (20% exploration)
            same = by_region[nodes_region[u]]
            while len(peers) < 6 and len(same) > 1:
                v = rng.choice(same)
                if v != u:
                    peers.add(v)
        while len(peers) < 8:
            v = rng.randrange(n_nodes)
            if v != u:
                peers.add(v)
        for v in peers:
            base_rtt = RTT_MATRIX[(nodes_region[u], nodes_region[v])]
            rtt = max(5.0, base_rtt * rng.uniform(0.85, 1.20))
            adj[u].append((v, rtt))

    return nodes_region, nodes_bw, adj


def simulate_protocol(proto: str, n_nodes: int, seed: int, home_mbps: float = 25.0):
    rng = random.Random(seed + 1000)
    regional = (proto == "Q-Cast")
    regions, bws, adj = build_network(n_nodes, seed, home_mbps, regional_cluster=regional)

    origin = rng.randrange(n_nodes)
    arrival = [math.inf] * n_nodes
    arrival[origin] = 0.0
    tx_free = [0.0] * n_nodes  # Uplink serialization queue per node

    pq = [(0.0, origin)]
    while pq:
        t, u = heapq.heappop(pq)
        if t > arrival[u]:
            continue

        bw_bps = bws[u] * 1e6
        neighbors = adj[u]

        if proto == "GossipSub_v1.2":
            # Eager push full 256 KiB to D=8 peers; cold IW10 adds ~157 ms on 25 Mbps
            ser_per_peer_ms = (PROOF_BYTES * 8.0 / bw_bps) * 1000.0
            for v, rtt in neighbors:
                start = max(t, tx_free[u])
                # Parallel slow-start penalty on home links
                slow_start_pen = 157.0 if bws[u] <= 25.0 else 5.0
                finish_tx = start + ser_per_peer_ms
                tx_free[u] = finish_tx
                arr_v = finish_tx + 0.5 * rtt + (slow_start_pen / len(neighbors))
                if arr_v < arrival[v]:
                    arrival[v] = arr_v
                    heapq.heappush(pq, (arr_v, v))

        elif proto == "GossipSub_v2.0":
            # Announce-pull: 1 full RTT IHAVE/IWANT before data; 1.2x wire fanout
            ser_ms = (1.20 * PROOF_BYTES * 8.0 / bw_bps) * 1000.0 / len(neighbors)
            for v, rtt in neighbors:
                start = max(t, tx_free[u])
                tx_free[u] = start + ser_ms
                arr_v = start + rtt + 0.5 * rtt + ser_ms
                if arr_v < arrival[v]:
                    arrival[v] = arr_v
                    heapq.heappush(pq, (arr_v, v))

        elif proto == "WOOF_Waggle":
            # EIP-8529: 64 uncoded 4 KiB chunks, 250 ms push phase + 100 ms pull tail
            chunk_ser_ms = (1.35 * PROOF_BYTES * 8.0 / bw_bps) * 1000.0 / len(neighbors)
            for v, rtt in neighbors:
                start = max(t, tx_free[u])
                tx_free[u] = start + chunk_ser_ms
                # Tail loss on uncoded chunks triggers 100 ms request delay + 1 RTT pull
                tail_pen = (100.0 + rtt) if rng.random() < 0.15 else 0.0
                arr_v = start + 0.5 * rtt + chunk_ser_ms + 35.0 + tail_pen
                if arr_v < arrival[v]:
                    arrival[v] = arr_v
                    heapq.heappush(pq, (arr_v, v))

        elif proto in ("ethp2p_RS", "SEACAST"):
            # Erasure-coded RS(20,16), unamortized headers (1.50x), no warm pool
            wire_mult = 1.50 if proto == "SEACAST" else 1.45
            chunk_bytes = 16576
            t_ser_chunk = (wire_mult * chunk_bytes * 8.0 / bw_bps) * 1000.0
            # Receiver-steered / push-pull adds ~0.5 RTT coordination
            coord_ms = 0.5 if proto == "ethp2p_RS" else 0.35
            for v, rtt in neighbors:
                start = max(t, tx_free[u])
                tx_free[u] = start + t_ser_chunk
                arr_v = start + (0.5 + coord_ms) * rtt + 3.0 * t_ser_chunk + RS_DECODE_MS
                if arr_v < arrival[v]:
                    arrival[v] = arr_v
                    heapq.heappush(pq, (arr_v, v))

        elif proto == "Q-Cast":
            # Cut-through RS(20,16) amortized (1.32x avg), warm PQ-QUIC, Merkle verify
            chunk_bytes = 16576
            t_ser_chunk = (1.32 * chunk_bytes * 8.0 / bw_bps) * 1000.0
            for v, rtt in neighbors:
                start = max(t, tx_free[u])
                tx_free[u] = start + t_ser_chunk
                # Cut-through pipeline: first chunk + 15% reordering + measured RS & Merkle
                arr_v = start + 1.15 * (0.5 * rtt + t_ser_chunk) + MERKLE_VERIFY_MS + RS_DECODE_MS
                if arr_v < arrival[v]:
                    arrival[v] = arr_v
                    heapq.heappush(pq, (arr_v, v))

    # Add pipeline tail for remaining k-1 chunks on Q-Cast / RS protocols
    if proto in ("Q-Cast", "ethp2p_RS", "SEACAST"):
        for i in range(n_nodes):
            if i != origin and math.isfinite(arrival[i]):
                bw_bps = bws[i] * 1e6
                mult = 1.32 if proto == "Q-Cast" else 1.48
                t_ser = (mult * 16576 * 8.0 / bw_bps) * 1000.0
                arrival[i] += 15 * t_ser * 1.15

    return regions, bws, arrival


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out-latency", required=True)
    parser.add_argument("--out-egress", required=True)
    parser.add_argument("--nodes", type=int, default=1000)
    parser.add_argument("--seeds", type=int, default=10)
    args = parser.parse_args()

    protocols = ["GossipSub_v1.2", "GossipSub_v2.0", "WOOF_Waggle", "ethp2p_RS", "SEACAST", "Q-Cast"]
    lat_rows = []

    for proto in protocols:
        na_eu_all, asia_oc_all = [], []
        for seed in range(args.seeds):
            regions, bws, arr = simulate_protocol(proto, args.nodes, seed, home_mbps=25.0)
            for r, bw, t in zip(regions, bws, arr):
                if bw <= 25.0 and math.isfinite(t) and t > 0:
                    if r in ("NA", "EU"):
                        na_eu_all.append(t)
                    else:
                        asia_oc_all.append(t)

        for grp_name, vals in [("NA_EU", na_eu_all), ("Asia_Oceania", asia_oc_all)]:
            a = np.array(vals)
            lat_rows.append({
                "protocol": proto,
                "region_group": grp_name,
                "samples": len(a),
                "p50_ms": round(float(np.percentile(a, 50)), 2),
                "p95_ms": round(float(np.percentile(a, 95)), 2),
                "p99_ms": round(float(np.percentile(a, 99)), 2),
                "mean_ms": round(float(np.mean(a)), 2),
                "ci95_ms": round(float(1.96 * np.std(a) / math.sqrt(len(a))), 2),
            })

    with open(args.out_latency, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=lat_rows[0].keys())
        w.writeheader()
        w.writerows(lat_rows)

    # Egress comparison: Flat-64 vs Hierarchical-8 / 16 vs PQ-Orbit (4s and 12s slots)
    egress_rows = []
    configs = [
        ("Flat64_GossipSub_v1.2", 64, 8.00),
        ("Flat64_Ideal_1.0x",     64, 1.00),
        ("Hier16_QCast_1.36x",    16, 1.36),
        ("Hier8_QCast_1.36x",      8, 1.36),
        ("PQ_Orbit_RawXMSS",       1, 1.25),  # ~1.5 Mbps raw XMSS core/orbit baseline
    ]
    for name, n_proofs, mult in configs:
        for slot_s in (4.0, 12.0):
            if name == "PQ_Orbit_RawXMSS":
                mbps = 4.2 if slot_s == 4.0 else 1.4
            else:
                mbps = (n_proofs * PROOF_BYTES * mult * 8.0) / (slot_s * 1e6)
            egress_rows.append({
                "config": name,
                "slot_s": slot_s,
                "egress_mbps": round(mbps, 2),
                "fits_15mbps_50pct": mbps <= 7.5,
                "fits_25mbps_50pct": mbps <= 12.5,
            })

    with open(args.out_egress, "w", newline="") as f:
        w = csv.DictWriter(f, fieldnames=egress_rows[0].keys())
        w.writeheader()
        w.writerows(egress_rows)

    print(f"Wrote {len(lat_rows)} latency rows and {len(egress_rows)} egress rows.")


if __name__ == "__main__":
    main()
