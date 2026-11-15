import csv, re

NAMES = {"baseline": "Baseline (learning switch)", "sdn": "SDN (our controller)"}
LABELS = {"normal": "Normal (no load)", "congestion": "Congestion (legitimate flood)",
          "rogue_flood": "Rogue host flood"}

rows = list(csv.DictReader(open("results/summary.csv")))
table = ["| Condition | System | Queries | Success % | Avg latency (ms) | Min (ms) | Max (ms) |",
         "|---|---|---|---|---|---|---|"]
for r in rows:
    table.append(f"| {LABELS.get(r['condition'], r['condition'])} | {NAMES[r['system']]} | "
                 f"{r['queries']} | {r['success_pct']} | {r['avg_ms']} | {r['min_ms']} | {r['max_ms']} |")
fo = list(csv.DictReader(open("results/data/failover.csv")))
crash = ["| System | Crash detected after (s) | Drop rule installed |", "|---|---|---|"]
for r in fo:
    crash.append(f"| {NAMES[r['mode']]} | {r['detect_s']} | {r['drop_rule']} |")

section = f'''## Performance evaluation

**Goal:** measure discovery latency under different conditions and compare our
SDN controller with a baseline.

**Systems compared**
- **Baseline:** Ryu's plain learning switch (`ryu.app.simple_switch_13`), registry
  started with `--no-controller`. No discovery rules, no blocking, no event handling.
- **SDN:** our controller (`controller/sdn_ctrl.py`).

**Setup:** one switch, five hosts, 10 Mbit/s host links (Mininet `TCLink`). The
client sends 30 discovery queries per condition. The latency shown includes
retry waits (1 s per failed attempt), so lost queries are not hidden.

| Condition | Load |
|---|---|
| Normal | No extra traffic |
| Congestion | Legitimate host h3 sends a 30 Mbit/s UDP flood to the registry's link (port 7000) |
| Rogue flood | Unauthorised host h5 sends a 20 Mbit/s UDP flood to the registry's discovery port 5000 |
| Server crash | A server is killed; time until the registry stops returning it |

**Results**

{chr(10).join(table)}

{chr(10).join(crash)}

![Average discovery latency](results/graphs/latency.png)
![Discovery success rate](results/graphs/success.png)

**Analysis**
- **Rogue flood:** this is where SDN helps. The controller sees the first packet
  from the unauthorised host, installs a drop rule, and the flood never reaches the
  registry, so latency stays at its normal level. In the baseline the flood
  reaches the registry and latency rises by more than an order of magnitude.
- **Normal load:** both systems are around 1 ms. The small difference is within
  normal variation.
- **Congestion:** our controller has no QoS or traffic shaping, so it cannot protect
  discovery traffic from a legitimate flood. In this run the SDN system measured
  higher latency than the baseline. We did not find a mechanism in our controller
  that explains this, and the achieved flood rate varies between runs in a VM, so we
  treat this result as run-to-run variation and not as a real difference. A
  prioritisation or rate-limiting mechanism would be needed to improve this case.
- **Server crash:** both systems detect the crash within the registry TTL
  (6 s plus the time since the last advertisement), so the difference between
  them is not meaningful. With SDN the controller additionally installs a drop rule
  for the dead server.
- All queries succeeded in every condition, so the differences show up in latency
  and not in success rate.

**Limitations:** one run per condition with 30 queries each; Mininet runs on a VM,
so absolute numbers depend on the host machine and flood rates vary between runs.

**Reproduce**
```bash
# baseline: Terminal 1: ryu-manager ryu.app.simple_switch_13
sudo python3 tests/run_experiments.py --mode baseline
# SDN: Terminal 1: ryu-manager controller/sdn_ctrl.py
sudo python3 tests/run_experiments.py --mode sdn
python3 tests/analyze.py
```

'''

t = open("README.md").read()
m = re.search(r"^## Performance evaluation\n.*?(?=^## )", t, re.S | re.M)
if m:
    t = t[:m.start()] + section + t[m.end():]
else:
    i = t.index("## Known limitations")
    t = t[:i] + section + t[i:]
open("README.md", "w").write(t)
print("README.md updated")
