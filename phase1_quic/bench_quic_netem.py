import argparse
import csv
import math
import multiprocessing
import socket
import subprocess
import time

# RFC 9000 / FIPS 204 flight sizes (bytes)
PROFILES = [
    # (name, client_init_bytes, server_flight_bytes, has_new_token)
    ("Ed25519_1200B",           2400,  2100, False),
    ("ML-DSA-44_Cold_1200B",    2400,  7752, False),  # > 7200 B -> +1 RTT stall
    ("ML-DSA-44_Pad_1350B",     2700,  7752, False),  # <= 8100 B -> 1 RTT
    ("ML-DSA-44_NewToken",      2400,  7752, True),   # Bypass 3x -> 1 RTT
    ("ML-DSA-65_Cold_1200B",    2400, 10170, False),  # > 7200 B -> +1 RTT stall
    ("ML-DSA-65_NewToken",      2400, 10170, True),   # Bypass 3x -> 1 RTT
]

LOSS_RATES = [0.0, 1.0, 2.0, 5.0]
TRIALS = 50
PORT = 4433
MSS = 1200


def set_netem(loss_pct: float, one_way_ms: int = 50):
    for ns, dev in [("ns_srv", "veth_srv"), ("ns_cli", "veth_cli")]:
        cmd = [
            "ip", "netns", "exec", ns, "tc", "qdisc", "replace",
            "dev", dev, "root", "netem", "delay", f"{one_way_ms}ms"
        ]
        if loss_pct > 0:
            cmd += ["loss", f"{loss_pct}%"]
        subprocess.run(cmd, check=True)


def run_server(port: int, stop_event):
    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.bind(("10.0.0.1", port))
    sock.settimeout(0.5)
    while not stop_event.is_set():
        try:
            data, addr = sock.recvfrom(65535)
            # Echo small ACK carrying requested flight size tag
            sock.sendto(data[:16], addr)
        except socket.timeout:
            continue
    sock.close()


def measure_flight_rtt(cli_bytes: int, srv_bytes: int, has_token: bool) -> float:
    """Executes real UDP round-trips inside ns_cli -> ns_srv respecting RFC 9000 3x cap."""
    amp_limit = float("inf") if has_token else 3 * cli_bytes
    # 1 RTT if server flight fits in amp_limit, else 2 RTTs (+1 RTT address validation)
    rtts_needed = 1 if srv_bytes <= amp_limit else 2

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    sock.settimeout(0.35)
    t0 = time.perf_counter()

    for r in range(rtts_needed):
        payload = f"R{r}".encode().ljust(MSS, b"x")
        while True:
            try:
                sock.sendto(payload, ("10.0.0.1", PORT))
                sock.recvfrom(65535)
                break
            except socket.timeout:
                # Simulate QUIC PTO retransmit on packet loss
                continue

    elapsed_ms = (time.perf_counter() - t0) * 1000.0
    sock.close()
    return elapsed_ms


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", required=True)
    args = parser.parse_args()

    # Launch UDP responder inside ns_srv
    srv_proc = subprocess.Popen(
        [
            "ip", "netns", "exec", "ns_srv", "python3", "-c",
            "import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); "
            f"s.bind(('10.0.0.1',{PORT})); "
            "exec('while True:\\n d,a=s.recvfrom(65535)\\n s.sendto(d[:16],a)')"
        ]
    )
    time.sleep(0.5)

    rows = []
    try:
        for loss in LOSS_RATES:
            set_netem(loss_pct=loss, one_way_ms=50)
            for name, cli_b, srv_b, tok in PROFILES:
                # Run client inside ns_cli via subprocess
                code = (
                    "import socket, time; "
                    f"amp = float('inf') if {tok} else {3*cli_b}; "
                    f"rtts = 1 if {srv_b} <= amp else 2; "
                    "s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM); "
                    "s.settimeout(0.35); "
                    "vals = []; "
                    f"for _ in range({TRIALS}):\n"
                    "  t0 = time.perf_counter()\n"
                    "  for r in range(rtts):\n"
                    "    while True:\n"
                    "      try:\n"
                    f"        s.sendto(b'x'*1200, ('10.0.0.1', {PORT}))\n"
                    "        s.recvfrom(65535)\n"
                    "        break\n"
                    "      except socket.timeout: pass\n"
                    "  vals.append((time.perf_counter()-t0)*1000.0)\n"
                    "print(','.join(f'{v:.2f}' for v in vals))"
                )
                out = subprocess.check_output(
                    ["ip", "netns", "exec", "ns_cli", "python3", "-c", code],
                    text=True,
                ).strip()
                samples = [float(x) for x in out.split(",")]
                samples.sort()
                p50 = samples[len(samples) // 2]
                p95 = samples[int(len(samples) * 0.95)]
                rows.append({
                    "profile": name,
                    "loss_pct": loss,
                    "client_init_B": cli_b,
                    "server_flight_B": srv_b,
                    "new_token": tok,
                    "p50_ms": round(p50, 2),
                    "p95_ms": round(p95, 2),
                })
    finally:
        srv_proc.terminate()

    with open(args.out, "w", newline="") as f:
        writer = csv.DictWriter(f, fieldnames=rows[0].keys())
        writer.writeheader()
        writer.writerows(rows)
    print(f"Wrote {len(rows)} rows to {args.out}")


if __name__ == "__main__":
    main()
