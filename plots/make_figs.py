import argparse
from pathlib import Path
import pandas as pd
import matplotlib.pyplot as plt


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--results-dir", required=True)
    parser.add_argument("--out-dir", required=True)
    args = parser.parse_args()

    res = Path(args.results_dir)
    out = Path(args.out_dir)
    out.mkdir(parents=True, exist_ok=True)

    # Plot 1: Phase 1a PQ-QUIC netem handshake latency
    p1 = res / "phase1_quic_netem.csv"
    if p1.exists():
        df = pd.read_csv(p1)
        fig, ax = plt.subplots(figsize=(6.0, 3.4))
        for prof, grp in df.groupby("profile"):
            ax.plot(grp["loss_pct"], grp["p50_ms"], marker="o", label=prof)
        ax.set_xlabel("Packet Loss (%)")
        ax.set_ylabel("Median Handshake Latency (ms)")
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend(fontsize=7)
        fig.tight_layout()
        fig.savefig(out / "fig6a_pq_quic_netem.pdf")
        plt.close(fig)

    # Plot 2: Phase 5 Bitcoin 4 MWU Compact Block sweep
    p5 = res / "phase5_btc_4mwu.csv"
    if p5.exists():
        df = pd.read_csv(p5)
        fig, ax = plt.subplots(figsize=(6.0, 3.4))
        for scheme, grp in df.groupby("scheme"):
            ax.plot(grp["miss_pct"], grp["recovery_ms"], marker=".", label=scheme)
        ax.set_xlabel("Compact Block Miss Rate (%)")
        ax.set_ylabel("Recovery Latency on 10 Mbps Link (ms)")
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend(fontsize=7)
        fig.tight_layout()
        fig.savefig(out / "fig7b_btc_4mwu.pdf")
        plt.close(fig)


if __name__ == "__main__":
    main()
