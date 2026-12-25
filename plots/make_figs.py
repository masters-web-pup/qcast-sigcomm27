import argparse
from pathlib import Path
import numpy as np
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

    # Fig 6a: Phase 1a PQ-QUIC netem (p95 shows loss-amplification clearly)
    p1 = res / "phase1_quic_netem.csv"
    if p1.exists():
        df = pd.read_csv(p1)
        fig, ax = plt.subplots(figsize=(6.2, 3.5))
        styles = ["-o", "--s", "-.^", ":D", "-v", "--P"]
        for (prof, grp), st in zip(df.groupby("profile"), styles):
            ax.plot(grp["loss_pct"], grp["p95_ms"], st, label=prof)
        ax.set_xlabel("Packet Loss (%)")
        ax.set_ylabel("p95 Handshake Latency (ms)")
        ax.grid(True, linestyle="--", alpha=0.4)
        ax.legend(fontsize=7)
        fig.tight_layout()
        fig.savefig(out / "fig6a_pq_quic_netem.pdf")
        plt.close(fig)

    # Fig 4: Phase 3 1,000-node WAN p99 latency (NA/EU vs Asia/Oceania)
    p3_lat = res / "phase3_wan_latency.csv"
    if p3_lat.exists():
        df = pd.read_csv(p3_lat)
        piv = df.pivot(index="protocol", columns="region_group", values="p99_ms")
        ax = piv.plot(kind="bar", figsize=(6.5, 3.6))
        ax.axhline(1500, color="red", linestyle="--", linewidth=1.2, label="T_cut = 1500 ms")
        ax.set_ylabel("p99 Delivery Latency (ms)")
        ax.set_xlabel("")
        ax.grid(axis="y", linestyle="--", alpha=0.4)
        ax.legend(fontsize=8)
        plt.xticks(rotation=20, ha="right", fontsize=8)
        plt.tight_layout()
        plt.savefig(out / "fig4_wan_latency_p99.pdf")
        plt.close()

    # Fig 5: Phase 3 Per-validator egress (4s vs 12s slots)
    p3_eg = res / "phase3_egress_cdf.csv"
    if p3_eg.exists():
        df = pd.read_csv(p3_eg)
        piv = df.pivot(index="config", columns="slot_s", values="egress_mbps")
        ax = piv.plot(kind="bar", logy=True, figsize=(6.5, 3.6))
        ax.axhline(12.5, color="red", linestyle="--", linewidth=1.2, label="25 Mbps 50% Budget")
        ax.set_ylabel("Sustained Egress (Mbps, log scale)")
        ax.set_xlabel("")
        ax.grid(axis="y", linestyle="--", alpha=0.4)
        ax.legend(title="Slot (s)", fontsize=8)
        plt.xticks(rotation=20, ha="right", fontsize=8)
        plt.tight_layout()
        plt.savefig(out / "fig5_egress_comparison.pdf")
        plt.close()

    # Fig 6c: Phase 4 Component Ablation
    p4_abl = res / "phase4_ablation.csv"
    if p4_abl.exists():
        df = pd.read_csv(p4_abl)
        fig, ax1 = plt.subplots(figsize=(6.4, 3.5))
        x = np.arange(len(df))
        ax1.bar(x - 0.18, df["p99_ms"], width=0.36, label="p99 Latency (ms)")
        ax1.set_ylabel("p99 Latency (ms)")
        ax1.set_xticks(x)
        ax1.set_xticklabels(df["variant"], rotation=20, ha="right", fontsize=8)
        ax2 = ax1.twinx()
        ax2.bar(x + 0.18, df["missed_pct"], width=0.36, color="tab:orange", label="Missed (%)")
        ax2.set_ylabel("Missed Attestations (%)")
        ax1.grid(axis="y", linestyle="--", alpha=0.4)
        fig.tight_layout()
        fig.savefig(out / "fig6c_ablation.pdf")
        plt.close(fig)

    # Fig 7a: Phase 4 Byzantine & DoS Stress
    p4_dos = res / "phase4_dos_stress.csv"
    if p4_dos.exists():
        df = pd.read_csv(p4_dos)
        fig, ax = plt.subplots(figsize=(6.8, 3.7))
        x = np.arange(len(df))
        ax.bar(x - 0.18, df["honest_delivery_pct"], width=0.36, label="Honest Delivery (%)")
        ax.bar(x + 0.18, df["dc_4core_cpu_pct"], width=0.36, label="4-Core DC CPU (%)")
        ax.set_xticks(x)
        ax.set_xticklabels(df["scenario"], rotation=28, ha="right", fontsize=7.5)
        ax.set_ylabel("Percentage (%)")
        ax.set_ylim(0, 110)
        ax.grid(axis="y", linestyle="--", alpha=0.4)
        ax.legend(fontsize=8)
        fig.tight_layout()
        fig.savefig(out / "fig7a_dos_stress.pdf")
        plt.close(fig)

    # Fig 7b: Phase 5 Bitcoin 4 MWU sweep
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
