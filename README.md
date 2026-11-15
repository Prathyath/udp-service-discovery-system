# UDP Service Discovery System with SDN

Computer Networks (UE25CS243A) Jackfruit Mini Project, Project 21.

A UDP-based service discovery system running in Mininet and controlled by a
Ryu OpenFlow 1.3 controller. Servers advertise services, a registry tracks
them, and clients discover them. The controller prioritises discovery traffic,
blocks unauthorised hosts, and reacts to server failures reported by the
registry.

Team: Prathyath / PES1UG25CS673 |
      M.VAISHNAVI / PES1UG25CS662 |
      NIHAL J GOWDA / PES1UG25CS668 |

## Features
| Requirement | Implementation |
|---|---|
| UDP service advertisements | `src/server.py` sends `ADVERTISE` every 2 s |
| Service registry | `src/registry.py`, thread-safe table with timestamps |
| Discover available services | `src/client.py` sends `DISCOVER`, registry replies `RESPONSE` |
| Handle service timeouts | Registry TTL of 6 s; client timeout 1 s with 3 retries |
| Detect unavailable servers | Missed advertisements -> `TIMEOUT`, server removed from replies |
| Use SDN to control service traffic | `controller/sdn_ctrl.py`: priority flows, allow-list, blocking, monitoring |
| Dynamic service registration | Servers join and leave at runtime; no restarts or static lists |
| Measure discovery latency | Client measures round trip; optional CSV output (`--csv`) |

SDN features:
- Priority-100 flows for discovery traffic (UDP 5000) from allowed hosts only
- Unauthorised hosts are detected and blocked (priority 90 -> 95 drop rule)
- The registry sends server up/down events to the controller; on `SERVER_DOWN`
  the controller drops traffic to that server (priority 96), and removes the
  rule on `SERVER_UP`
- Flow statistics are polled every 5 s and logged

See `docs/architecture.md` for the architecture diagram, message formats and
flow-table design.

## Repository layout
```
controller/sdn_ctrl.py   Ryu controller
topology/topo.py         Mininet topology (registry, 2 servers, client, rogue host)
src/registry.py          UDP service registry
src/server.py            UDP service provider
src/client.py            UDP discovery client + latency measurement
docs/architecture.md     Architecture, protocol, flow table
docs/screenshots/        Test evidence
tests/                   Performance experiments and analysis scripts
results/                 Logs and measurements (logs are git-ignored)
```

## Setup (Ubuntu 20.04 / 22.04 VM)
```bash
sudo apt update && sudo apt upgrade -y
sudo apt install mininet openvswitch-switch git python3-pip -y
```

Ryu 4.34 does not build on new Python versions, so use Python 3.9 in a venv:
```bash
curl -LsSf https://astral.sh/uv/install.sh | sh
source ~/.local/bin/env
git clone https://github.com/Prathyath/udp-service-discovery-system.git
cd udp-service-discovery-system
uv venv --python 3.9 venv
source venv/bin/activate
uv pip install "setuptools==58.0.4" wheel "eventlet==0.30.2"
uv pip install --no-build-isolation "ryu==4.34"
ryu-manager --version        # ryu-manager 4.34
```
The registry, server and client use only the Python standard library.

## How to run
Always run from the repository root. Start the controller first.

**Step 1: Start the controller (Terminal 1)**
```bash
source venv/bin/activate
ryu-manager controller/sdn_ctrl.py
```

**Step 2: Start the network (Terminal 2)**
```bash
sudo mn -c
sudo python3 topology/topo.py
```

Roles: `h1` registry (10.0.0.1), `h2` / `h3` servers, `h4` client, `h5` rogue
host, and the VM itself at 10.0.0.254 receives registry events (UDP 6000).

At the `mininet>` prompt, check connectivity (expect `0% dropped`):
```bash
pingall
```

**Step 3: Start the registry and servers (dynamic registration)**

The controller prints two `EVENT server UP` lines.
```bash
h1 python3 src/registry.py > results/registry.log 2>&1 &
h2 python3 src/server.py --name web --port 8001 > results/s1.log 2>&1 &
h3 python3 src/server.py --name web --port 8002 > results/s2.log 2>&1 &
```

**Step 4: Run the client (discovery and latency)**

The client lists both servers, prints the latency, and calls one of them.
```bash
h4 python3 src/client.py --service web --count 5 --use
```

Inspect the switch from a third terminal:
```bash
sudo ovs-ofctl -O OpenFlow13 dump-flows s1
```

Only the discovery rules (priority 100):
```bash
sudo ovs-ofctl -O OpenFlow13 dump-flows s1 | grep "priority=100"
```

**Step 5: Server crash**

Kill a server abruptly. After about 6 s the registry logs `TIMEOUT` and the
controller prints `EVENT server DOWN`:
```bash
h3 pkill -9 -f "port 8002"
```

The priority-96 drop rule for the dead server (third terminal):
```bash
sudo ovs-ofctl -O OpenFlow13 dump-flows s1 | grep "priority=96"
```

The client now lists only the surviving server:
```bash
h4 python3 src/client.py --service web
```

Send 20 packets to the dead server. The switch drops them and the controller
shows `dead-server-drops=20`:
```bash
h4 python3 -c "import socket;s=socket.socket(2,2);[s.sendto(b'x',('10.0.0.3',8002)) for _ in range(20)]"
```

**Step 6: Server recovery**

Restart the server. The controller prints `EVENT server UP` and removes the drop rule:
```bash
h3 python3 src/server.py --name web --port 8002 > results/s2.log 2>&1 &
```

The same grep now prints nothing (third terminal):
```bash
sudo ovs-ofctl -O OpenFlow13 dump-flows s1 | grep "priority=96"
```

The client discovers both servers again:
```bash
h4 python3 src/client.py --service web
```

**Step 7: Rogue host**

`h5` is not on the controller's allow-list. The controller prints
`BLOCKED unauthorized host 10.0.0.5`, and the client never sees the rogue server:
```bash
h5 python3 src/server.py --name web --port 9000 > results/rogue.log 2>&1 &
h4 python3 src/client.py --service web
```

The priority-95 drop rule (third terminal):
```bash
sudo ovs-ofctl -O OpenFlow13 dump-flows s1 | grep "priority=95"
```


**Registry log**

Shows the `REGISTER`, `DEREGISTER`, `TIMEOUT` and `NOTIFY` events:
```bash
h1 cat results/registry.log
```

**Useful options**

`client.py --csv results/latency.csv --label normal` saves latency results,
`registry.py --no-controller` disables event notifications, and `--ttl` changes
the timeout.

**Cleanup**
```bash
exit
sudo mn -c
```
Then press Ctrl+C in the controller terminal.

## Test cases
| # | Test | Steps | Expected result | Evidence |
|---|---|---|---|---|
| T1 | Connectivity | `pingall` | 0% dropped | [01](docs/screenshots/01_mininet_pingall.png) |
| T2 | Controller starts | Start Ryu, then Mininet | Event listener on UDP 6000; discovery flows installed | [02](docs/screenshots/02_controller_startup.png) |
| T3 | Discovery and latency | Start registry and 2 servers; run client | Client lists both servers, reports latency, service replies | [03](docs/screenshots/03_discovery_client.png), [04](docs/screenshots/04_registry_log.png) |
| T4 | Discovery flows | `dump-flows s1 \| grep priority=100` | Allowed-host and registry-reply flows with packet counts | [05](docs/screenshots/05_flows_priority100.png) |
| T5 | Dynamic registration | Start servers | Controller logs `EVENT server UP` for each | [06](docs/screenshots/06_server_up_events.png) |
| T6 | Server crash | `h3 pkill -9 -f "port 8002"` | After about 6 s: registry `TIMEOUT`, controller `EVENT server DOWN`, priority-96 drop rule installed | [07](docs/screenshots/07_server_down_event.png), [08](docs/screenshots/08_flow_priority96.png) |
| T7 | Traffic to dead server | Send 20 UDP packets to 10.0.0.3:8002 | Switch drops them; `dead-server-drops=20` | [09](docs/screenshots/09_dead_server_drops.png) |
| T8 | Server recovery | Restart the server | `EVENT server UP`; drop rule removed | [10](docs/screenshots/10_server_recovery.png) |
| T9 | Rogue host | `h5` starts a server and advertises | Controller logs `BLOCKED unauthorized host 10.0.0.5`; priority-95 drop rule; client never sees the rogue | [11](docs/screenshots/11_rogue_blocked.png), [12](docs/screenshots/12_flow_priority95.png), [13](docs/screenshots/13_client_ignores_rogue.png) |

## Performance evaluation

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

| Condition | System | Queries | Success % | Avg latency (ms) | Min (ms) | Max (ms) |
|---|---|---|---|---|---|---|
| Normal (no load) | Baseline (learning switch) | 30 | 100.0 | 1.44 | 0.12 | 5.55 |
| Normal (no load) | SDN (our controller) | 30 | 100.0 | 2.27 | 0.19 | 38.09 |
| Congestion (legitimate flood) | Baseline (learning switch) | 30 | 100.0 | 4.18 | 1.52 | 13.10 |
| Congestion (legitimate flood) | SDN (our controller) | 30 | 100.0 | 25.05 | 12.23 | 53.99 |
| Rogue host flood | Baseline (learning switch) | 30 | 100.0 | 1.35 | 0.20 | 4.06 |
| Rogue host flood | SDN (our controller) | 30 | 100.0 | 0.89 | 0.16 | 2.07 |

| System | Crash detected after (s) | Drop rule installed |
|---|---|---|
| Baseline (learning switch) | 5.2 | n/a |
| SDN (our controller) | 6.1 | yes |
| Baseline (learning switch) | 6.2 | n/a |
| SDN (our controller) | 5.9 | yes |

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

## Known limitations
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

## Status
Complete.
- D1: UDP sockets, Mininet topology, Ryu controller, socket-SDN integration, initial tests
- D2: dynamic SDN behaviour (rogue-host blocking, dead-server drop rules, flow monitoring),
  challenging scenarios (rogue host, flood, server crash), performance evaluation
  against a baseline, documentation
