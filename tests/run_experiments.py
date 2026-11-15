#!/usr/bin/env python3
"""Performance experiments for the UDP service discovery system.

Runs the same experiments against two controllers and logs discovery latency:
  --mode sdn       our controller (controller/sdn_ctrl.py)
  --mode baseline  plain learning switch (ryu.app.simple_switch_13),
                   registry started with --no-controller

Experiments (one switch, 10 Mbit/s host links):
  normal       no load
  congestion   a legitimate host floods the registry's link (UDP port 7000)
  rogue_flood  an unauthorised host floods the registry's discovery port
  crash        a server is killed; time until the registry stops returning it

Run from the repository root, with the matching controller already running:
  sudo python3 tests/run_experiments.py --mode sdn
"""
import argparse
import os
import subprocess
import time

from mininet.net import Mininet
from mininet.node import RemoteController, OVSSwitch, Node
from mininet.link import TCLink, Link
from mininet.log import setLogLevel

HOSTS = [("h1", "10.0.0.1"), ("h2", "10.0.0.2"), ("h3", "10.0.0.3"),
         ("h4", "10.0.0.4"), ("h5", "10.0.0.5")]
DEAD = "10.0.0.3:8002"


def build(mode, bw):
    net = Mininet(controller=RemoteController, switch=OVSSwitch,
                  link=TCLink, autoSetMacs=True)
    net.addController("c0", ip="127.0.0.1", port=6653)
    s1 = net.addSwitch("s1", protocols="OpenFlow13")
    for name, ip in HOSTS:
        net.addLink(net.addHost(name, ip=ip + "/24"), s1, bw=bw)
    if mode == "sdn":       # lets the registry send events to the controller
        root = Node("root", inNamespace=False)
        intf = net.addLink(root, s1, cls=Link).intf1
        root.setIP("10.0.0.254/24", intf=intf)
    return net


def run_client(net, mode, label, count, delay):
    out = net.get("h4").cmd(
        f"python3 src/client.py --service web --count {count} --delay {delay} "
        f"--csv results/data/{mode}.csv --label {label}")
    lines = [l for l in out.strip().splitlines() if l.strip()]
    print("   ", lines[-1] if lines else "(no output)")


def flood(net, host, port, mbps):
    net.get(host).cmd(f"iperf -u -c 10.0.0.1 -p {port} -b {mbps}M -l 1400 "
                      f"-t 300 > /dev/null 2>&1 &")


def stop_flood(net):
    for h in net.hosts:
        h.cmd("pkill iperf")
    time.sleep(2)


def crash_test(net, mode):
    h3, h4 = net.get("h3"), net.get("h4")
    h3.cmd('pkill -9 -f "port 8002"')
    t0 = time.time()
    detected = None
    while time.time() - t0 < 20:
        out = h4.cmd("python3 src/client.py --service web --timeout 0.5 --retries 1")
        if "server(s)" in out and DEAD not in out:
            detected = time.time() - t0
            break
        time.sleep(0.2)
    rule = "n/a"
    if mode == "sdn":
        flows = subprocess.run(["ovs-ofctl", "-O", "OpenFlow13", "dump-flows", "s1"],
                               capture_output=True, text=True).stdout
        rule = "yes" if "priority=96" in flows else "no"
    shown = f"{detected:.1f}" if detected is not None else "not detected"
    print(f"    crash detected after {shown} s, drop rule installed: {rule}")
    with open("results/data/failover.csv", "a") as f:
        if f.tell() == 0:
            f.write("mode,detect_s,drop_rule\n")
        f.write(f"{mode},{shown},{rule}\n")


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--mode", choices=["sdn", "baseline"], required=True)
    ap.add_argument("--bw", type=float, default=10, help="host link bandwidth, Mbit/s")
    ap.add_argument("--count", type=int, default=30, help="queries per condition")
    ap.add_argument("--delay", type=float, default=0.2, help="seconds between queries")
    args = ap.parse_args()

    if os.geteuid() != 0:
        raise SystemExit("run with sudo")
    if not os.path.exists("src/registry.py"):
        raise SystemExit("run from the repository root")
    os.makedirs("results/data", exist_ok=True)
    csv_path = f"results/data/{args.mode}.csv"
    if os.path.exists(csv_path):
        os.remove(csv_path)

    setLogLevel("warning")
    net = build(args.mode, args.bw)
    net.start()
    print(f"[{args.mode}] waiting for the switch to connect to the controller...")
    time.sleep(3)
    net.pingAll()

    flag = "--no-controller" if args.mode == "baseline" else ""
    net.get("h1").cmd(f"python3 src/registry.py {flag} > /dev/null 2>&1 &")
    time.sleep(1)
    net.get("h2").cmd("python3 src/server.py --name web --port 8001 > /dev/null 2>&1 &")
    net.get("h3").cmd("python3 src/server.py --name web --port 8002 > /dev/null 2>&1 &")
    time.sleep(3)

    print("1/4 normal (no load)")
    run_client(net, args.mode, "normal", args.count, args.delay)

    print("2/4 congestion (h3 floods h1 at 30 Mbit/s on a 10 Mbit/s link)")
    flood(net, "h3", 7000, 30)
    time.sleep(3)
    run_client(net, args.mode, "congestion", args.count, args.delay)
    stop_flood(net)

    print("3/4 rogue flood (unauthorised h5 floods the registry port 5000)")
    flood(net, "h5", 5000, 20)
    time.sleep(3)
    run_client(net, args.mode, "rogue_flood", args.count, args.delay)
    stop_flood(net)

    print("4/4 server crash")
    time.sleep(2)
    crash_test(net, args.mode)

    for h in net.hosts:
        h.cmd('pkill -f "src/registry.py"; pkill -f "src/server.py"; pkill iperf')
    net.stop()
    print(f"[{args.mode}] done. Results in {csv_path}")


if __name__ == "__main__":
    main()
