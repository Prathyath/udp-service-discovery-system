import re

def sub_section(text, heading, new, stop_pattern):
    m = re.search(rf"^{heading}.*\n.*?(?={stop_pattern})", text, re.S | re.M)
    assert m, f"section not found: {heading}"
    return text[:m.start()] + new + text[m.end():]

# ---------- README ----------
t = open("README.md").read()

t = sub_section(t, r"## Known limitations", '''## Known limitations
- Registry-to-controller events are best-effort UDP; a lost event is not retried.
- The controller accepts events only from the registry's IP, which could be spoofed.
- The rogue-host rule blocks all discovery traffic from that host, since
  `ADVERTISE` and `DISCOVER` share UDP port 5000.
- The topology has a single switch. Link-failure rerouting was not part of the
  assigned requirements and is not implemented.
- The controller has no QoS or rate limiting, so it cannot protect discovery
  traffic from a flood by a legitimate host (see the congestion result above).
- Performance results come from one run per condition (30 queries) on a VM, so
  absolute numbers vary between runs.

''', r"^## ")

m = re.search(r"^## Status\n.*\Z", t, re.S | re.M)
assert m, "Status section not found"
t = t[:m.start()] + '''## Status
Complete.
- D1: UDP sockets, Mininet topology, Ryu controller, socket-SDN integration, initial tests
- D2: dynamic SDN behaviour (rogue-host blocking, dead-server drop rules, flow monitoring),
  challenging scenarios (rogue host, flood, server crash), performance evaluation
  against a baseline, documentation
''' + t[m.end():]

if "tests/" not in t.split("## Test cases")[0]:
    line = "results/                 Logs and measurements (logs are git-ignored)"
    if line in t:
        t = t.replace(line, "tests/                   Performance experiments and analysis scripts\n" + line, 1)
    else:
        print("note: layout line for results/ not found, tests/ not added to the layout")

open("README.md", "w").write(t)
print("README.md updated")

# ---------- architecture.md ----------
a = open("docs/architecture.md").read()
a = sub_section(a, r"## 7\.", '''## 7. Extensions and scope
- Implemented: the registry notifies the controller of server up/down events, and
  the controller drops traffic to dead servers and restores it on recovery.
- Implemented: performance experiments against a plain learning-switch baseline
  (`tests/run_experiments.py`, `tests/analyze.py`); results are in the README.
- Out of scope: redundant topology and link-failure rerouting (not part of the
  assigned requirements). The topology has a single switch.

''', r"^## ")
row = "| Topology | `topology/topo.py`"
if "| Experiments |" not in a:
    m = re.search(rf"^{re.escape(row)}.*\n", a, re.M)
    if m:
        a = a[:m.end()] + "| Experiments | `tests/run_experiments.py`, `tests/analyze.py` | Run the baseline and SDN experiments, summarise results and draw graphs |\n" + a[m.end():]
    else:
        print("note: topology row not found in architecture.md, experiments row not added")
open("docs/architecture.md", "w").write(a)
print("docs/architecture.md updated")
