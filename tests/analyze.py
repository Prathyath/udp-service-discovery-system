#!/usr/bin/env python3
"""Summarise experiment CSVs (results/data/sdn.csv, baseline.csv) into a table
and graphs.

Effective latency = reported latency + (attempts - 1) * client timeout, because
client.py resets its timer on every retry and each failed attempt waits one
full timeout (default 1.0 s).
"""
import csv
import os
import statistics

DATA = "results/data"
TIMEOUT_MS = 1000.0
ORDER = ["normal", "congestion", "rogue_flood"]
MODES = ["baseline", "sdn"]
NAMES = {"baseline": "Baseline (learning switch)", "sdn": "SDN (our controller)"}


def load(mode):
    path = os.path.join(DATA, f"{mode}.csv")
    if not os.path.exists(path):
        return {}
    out = {}
    with open(path) as f:
        for r in csv.DictReader(f):
            out.setdefault(r["label"], []).append(r)
    return out


def summarise(rows):
    ok = [r for r in rows if r["status"] == "ok"]
    eff = [float(r["latency_ms"]) + (int(r["attempts"]) - 1) * TIMEOUT_MS for r in ok]
    return {
        "queries": len(rows),
        "success": 100.0 * len(ok) / len(rows) if rows else 0.0,
        "avg": statistics.mean(eff) if eff else float("nan"),
        "min": min(eff) if eff else float("nan"),
        "max": max(eff) if eff else float("nan"),
        "retried": sum(1 for r in ok if int(r["attempts"]) > 1),
    }


def main():
    data = {m: load(m) for m in MODES}
    labels = [l for l in ORDER if any(l in data[m] for m in MODES)]
    table = []
    print(f"{'condition':<13}{'system':<28}{'queries':>8}{'success%':>10}"
          f"{'avg ms':>10}{'min ms':>10}{'max ms':>10}{'retried':>9}")
    for l in labels:
        for m in MODES:
            if l not in data[m]:
                continue
            s = summarise(data[m][l])
            table.append((l, m, s))
            print(f"{l:<13}{NAMES[m]:<28}{s['queries']:>8}{s['success']:>10.1f}"
                  f"{s['avg']:>10.2f}{s['min']:>10.2f}{s['max']:>10.2f}{s['retried']:>9}")

    os.makedirs("results", exist_ok=True)
    with open("results/summary.csv", "w", newline="") as f:
        w = csv.writer(f)
        w.writerow(["condition", "system", "queries", "success_pct", "avg_ms", "min_ms", "max_ms", "retried"])
        for l, m, s in table:
            w.writerow([l, m, s["queries"], f"{s['success']:.1f}", f"{s['avg']:.2f}",
                        f"{s['min']:.2f}", f"{s['max']:.2f}", s["retried"]])
    print("\nWrote results/summary.csv")

    fpath = os.path.join(DATA, "failover.csv")
    if os.path.exists(fpath):
        print("\nServer crash detection time:")
        with open(fpath) as f:
            for r in csv.DictReader(f):
                print(f"  {NAMES.get(r['mode'], r['mode']):<28} detected after {r['detect_s']} s"
                      f"   drop rule installed: {r['drop_rule']}")

    try:
        import matplotlib
        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
    except ImportError:
        print("matplotlib not installed: skipping graphs")
        return
    os.makedirs("results/graphs", exist_ok=True)
    for key, ylabel, fname, title in [
            ("avg", "Average discovery latency (ms)", "latency.png", "Discovery latency by condition"),
            ("success", "Successful queries (%)", "success.png", "Discovery success rate by condition")]:
        fig, ax = plt.subplots(figsize=(7, 4))
        width = 0.35
        for i, m in enumerate(MODES):
            vals = []
            for l in labels:
                s = next((s for (ll, mm, s) in table if ll == l and mm == m), None)
                vals.append(s[key] if s else 0)
            xs = [j + (i - 0.5) * width for j in range(len(labels))]
            bars = ax.bar(xs, vals, width, label=NAMES[m])
            for b, v in zip(bars, vals):
                ax.text(b.get_x() + b.get_width() / 2, b.get_height(), f"{v:.1f}",
                        ha="center", va="bottom", fontsize=8)
        ax.set_xticks(range(len(labels)))
        ax.set_xticklabels(labels)
        ax.set_ylabel(ylabel)
        ax.set_title(title)
        ax.legend()
        fig.tight_layout()
        fig.savefig(f"results/graphs/{fname}", dpi=150)
        plt.close(fig)
        print(f"Wrote results/graphs/{fname}")


if __name__ == "__main__":
    main()
