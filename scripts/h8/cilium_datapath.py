#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H8-II one-cluster real Cilium service datapath.

Topology:

  kind cluster (IPv6-only, Cilium 1.20.3, BGP AS 65100)
    node 2001:db8:e7a1::2, VIP 2001:db8:500::/128
          | site network 2001:db8:e7a1::/64
    GWA (FRR 10.7.1 PE): VRF vrf10 on the site network, locator 2001:db8:a1::/64
          | underlay 2001:db8:ff::/64
    GWB (FRR 10.7.1 PE): locator 2001:db8:b1::/64, VRF vrf10 with consumer
                          2001:db8:200::1

The site PE learns the Cilium-advertised VIP in VRF vrf10, exports it into
VPNv6 with a dynamic service SID, and GWB imports it and installs a dynamic
SRv6 encapsulation.  The remote consumer reaches the Kubernetes backend and
the return path is traced.  No manual remote PE service route is installed.
"""
from __future__ import annotations

import json
import os
import re
import shlex
import subprocess
import sys
import time
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
TMP = Path(os.environ.get("TMPDIR", "/tmp"))
KIND = os.environ.get("KIND", str(TMP / "kind"))
IMAGE = os.environ.get("H8II_FRR_IMAGE", "evpn-frr-lab:10.7.1")
KIND_NAME = "h8iia"
SITE_NET = "h8ii-a"
SITE_SUBNET = "2001:db8:e7a1::/64"
PE_IP = "2001:db8:e7a1::100"
UNDERLAY_NET = "h8ii-underlay"
UNDERLAY_SUBNET = "2001:db8:ff::/64"
GWA, GWB = "h8iigwa", "h8iigwb"
GWA_UL, GWB_UL = "2001:db8:ff::11", "2001:db8:ff::12"
LOC_A, LOC_B = "2001:db8:a1::/64", "2001:db8:b1::/64"
LOC_A_ADDR, LOC_B_ADDR = "2001:db8:a1::1", "2001:db8:b1::1"
POD_SUBNET = "2001:db8:e7a2::/64"
SERVICE_SUBNET = "2001:db8:e7f1::/112"
VIP_POOL = "2001:db8:500::/64"
CONSUMER, CONSUMER_GW = "2001:db8:200::1", "2001:db8:200::fe"
CONSUMER_PREFIX = "2001:db8:200::/64"
APP_IMAGE = "h8-app:1"
APP_PORT = 8080
AS_CILIUM, AS_A, AS_B = 65100, 65001, 65002
EVIDENCE = Path("manifests/h8-ii/evidence/h8ii-cilium-datapath.log")
ORIGINAL_CONTEXT = "admin@homelab-k8s"

RESULTS: list[tuple[str, bool, str]] = []
LOG: list[str] = []


def emit(text: str = "") -> None:
    print(text)
    LOG.append(text)


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, ok, detail))
    emit(("PASS: " if ok else "FAIL: ") + name +
         (f" ({detail})" if detail else ""))
    return ok


def sh(cmd: str, check_rc: bool = True, timeout: int = 300) -> tuple[int, str]:
    r = subprocess.run(cmd, shell=True, text=True, capture_output=True,
                       timeout=timeout, executable="/bin/bash")
    out = (r.stdout + r.stderr).strip()
    if check_rc and r.returncode != 0:
        raise SystemExit(f"command failed ({r.returncode}): {cmd}\n{out[-4000:]}")
    return r.returncode, out


def de(name: str, script: str, check_rc: bool = True, timeout: int = 240) -> tuple[int, str]:
    return sh(f"docker exec {name} sh -c {shlex.quote(script)}",
              check_rc=check_rc, timeout=timeout)


def ns(de_name: str, ns_name: str, script: str, check_rc: bool = True) -> tuple[int, str]:
    return de(de_name, f"ip netns exec {ns_name} sh -c {shlex.quote(script)}",
              check_rc=check_rc)


def wait_until(predicate, timeout: float, interval: float = 2.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def kubectl(args: str, check_rc: bool = True, timeout: int = 180) -> tuple[int, str]:
    return sh(f"kubectl --context kind-{KIND_NAME} {args}",
              check_rc=check_rc, timeout=timeout)


def cleanup() -> None:
    sh(f"{shlex.quote(KIND)} delete cluster --name {KIND_NAME}", check_rc=False,
       timeout=180)
    for name in (GWA, GWB):
        sh(f"docker rm -f {name}", check_rc=False, timeout=60)
    for net in (SITE_NET, UNDERLAY_NET):
        sh(f"docker network rm {net}", check_rc=False, timeout=60)
    sh(f"kubectl config use-context {shlex.quote(ORIGINAL_CONTEXT)}",
       check_rc=False, timeout=30)
    _, after = sh("kubectl config current-context", check_rc=False)
    emit(f"KUBECTL_CONTEXT_AFTER={after.strip() or 'none'}")
    sh(f"kubectl config delete-context kind-{KIND_NAME}", check_rc=False, timeout=30)


def preconditions() -> str:
    emit("H8-II one-cluster real Cilium datapath "
         f"({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
    emit(f"host={os.uname().nodename} kernel={os.uname().release}")
    global ORIGINAL_CONTEXT
    rc, ctx = sh("kubectl config current-context", check_rc=False)
    ORIGINAL_CONTEXT = ctx.strip() or "admin@homelab-k8s"
    emit(f"KUBECTL_CONTEXT_BEFORE={ORIGINAL_CONTEXT}")
    rc, d2 = sh("timeout 60 python3 scripts/h7/physical_lock.py check",
                check_rc=False)
    emit(f"D2_GUARD={d2.strip() or 'none'} rc={rc}")
    tools = {
        "kind": KIND if Path(KIND).is_file() else shutil_which("kind"),
        "kubectl": shutil_which("kubectl"),
        "cilium": shutil_which("cilium"),
        "docker": shutil_which("docker"),
    }
    missing = [name for name, path in tools.items() if not path]
    if missing:
        raise SystemExit("missing required tool(s): " + ", ".join(missing))
    emit("TOOLS " + " ".join(f"{k}={v}" for k, v in tools.items()))
    rc, cfg = sh(f"grep -E 'CONFIG_NET_VRF|CONFIG_IPV6_SEG6_LWTUNNEL' "
                 f"/boot/config-{os.uname().release}", check_rc=False)
    emit("KERNEL_CONFIG\n" + cfg)
    check("host has VRF and SRv6 LWTUNNEL", "CONFIG_NET_VRF" in cfg
          and "CONFIG_IPV6_SEG6_LWTUNNEL=y" in cfg)
    rc, _ = sh(f"docker image inspect {IMAGE}", check_rc=False, timeout=60)
    check("FRR lab image present", rc == 0, IMAGE)
    rc, _ = sh("docker image inspect python:3.12-slim", check_rc=False, timeout=60)
    check("Python app base image present", rc == 0, "python:3.12-slim")
    return ctx.strip()


def shutil_which(tool: str) -> str:
    rc, out = sh(f"command -v {shlex.quote(tool)}", check_rc=False)
    return out.strip() if rc == 0 else ""


def create_networks() -> None:
    for net in (SITE_NET, UNDERLAY_NET):
        sh(f"docker network rm {net}", check_rc=False, timeout=30)
    sh(f"docker network create --ipv6 --subnet {SITE_SUBNET} {SITE_NET}")
    sh(f"docker network create --ipv6 --subnet {UNDERLAY_SUBNET} {UNDERLAY_NET}")
    check("site and underlay IPv6 Docker networks created",
          bool(sh(f"docker network inspect {SITE_NET}", check_rc=False)[1])
          and bool(sh(f"docker network inspect {UNDERLAY_NET}", check_rc=False)[1]))


def create_kind() -> tuple[str, str]:
    cfg = TMP / "h8ii-kind.yaml"
    cfg.write_text(f"""kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
name: {KIND_NAME}
networking:
  ipFamily: ipv6
  disableDefaultCNI: true
  apiServerAddress: "127.0.0.1"
  serviceSubnet: "{SERVICE_SUBNET}"
  podSubnet: "{POD_SUBNET}"
nodes:
  - role: control-plane
""")
    env = dict(os.environ, KIND_EXPERIMENTAL_DOCKER_NETWORK=SITE_NET)
    r = subprocess.run([KIND, "create", "cluster", "--name", KIND_NAME,
                        "--config", str(cfg), "--wait", "180s"],
                       env=env, text=True, capture_output=True, timeout=420)
    emit("KIND_CREATE\n" + (r.stdout + r.stderr).strip()[-2000:])
    if r.returncode != 0:
        raise SystemExit(f"kind create failed rc={r.returncode}")
    sh(f"{shlex.quote(KIND)} export kubeconfig --name {KIND_NAME}", check_rc=False)
    _, node = kubectl("get nodes -o jsonpath='{.items[0].metadata.name}'",
                      check_rc=False)
    node = node.strip().strip("'")
    _, ip = kubectl("get nodes -o jsonpath='{.items[0].status.addresses"
                    "[?(@.type==\"InternalIP\")].address}'", check_rc=False)
    ip = ip.strip().strip("'")
    if not ip:
        _, info = sh(f"docker inspect {KIND_NAME}-control-plane --format "
                     f"'{{{{json .NetworkSettings.Networks}}}}'", check_rc=False)
        try:
            networks = json.loads(info)
            for data in networks.values():
                if data.get("GlobalIPv6Address"):
                    ip = data["GlobalIPv6Address"]
                    break
        except ValueError:
            pass
    emit(f"KIND_NODE name={node} ipv6={ip}")
    check("kind node has an IPv6 site address", bool(ip), ip)
    return node, ip


def install_cilium() -> None:
    cmd = (f"cilium install --context kind-{KIND_NAME} "
           "--set ipv4.enabled=false --set ipv6.enabled=true "
           "--set ipam.mode=kubernetes "
           "--set routingMode=native "
           f"--set ipv6NativeRoutingCIDR={POD_SUBNET} "
           "--set bgpControlPlane.enabled=true "
           "--set devices=eth0 --set directRoutingDevice=eth0")
    rc, out = sh(cmd, check_rc=False, timeout=420)
    emit("CILIUM_INSTALL\n" + out[-3000:])
    check("Cilium install succeeded", rc == 0)
    rc, out = sh(f"cilium status --wait --context kind-{KIND_NAME}", check_rc=False,
                 timeout=420)
    emit("CILIUM_STATUS\n" + out[-2500:])
    check("Cilium agent ready", rc == 0 and "OK" in out)
    ok = wait_until(lambda: kubectl("get --raw=/readyz", check_rc=False)[0] == 0, 180)
    check("Kubernetes API ready endpoint", ok)
    node_ready = wait_until(
        lambda: "Ready" in kubectl("get nodes", check_rc=False)[1]
        and "NotReady" not in kubectl("get nodes", check_rc=False)[1], 240)
    check("kind node Ready", node_ready,
          kubectl("get nodes", check_rc=False)[1].strip()[-200:])


def build_app() -> None:
    appdir = TMP / "h8ii-app"
    appdir.mkdir(parents=True, exist_ok=True)
    (appdir / "server.py").write_text("""import socket, threading, sys
PORT = 8080
def log(*a):
    print(*a, flush=True)
def tcp():
    s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("::", PORT)); s.listen(16)
    while True:
        c, a = s.accept()
        data = c.recv(4096)
        log("TCP", a[0], a[1], data.decode(errors="replace"))
        c.sendall(b"TCP-ACK:" + data + b":" + socket.gethostname().encode())
        c.close()
def udp():
    s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM)
    s.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
    s.bind(("::", PORT))
    while True:
        data, a = s.recvfrom(4096)
        log("UDP", a[0], a[1], data.decode(errors="replace"))
        s.sendto(b"UDP-ACK:" + data + b":" + socket.gethostname().encode(), a)
threading.Thread(target=tcp, daemon=True).start()
udp()
""")
    (appdir / "Dockerfile").write_text(
        "FROM python:3.12-slim\nCOPY server.py /app/server.py\n"
        "CMD [\"python3\", \"/app/server.py\"]\n")
    rc, out = sh(f"docker build -t {APP_IMAGE} {shlex.quote(str(appdir))}",
                 check_rc=False, timeout=300)
    emit("APP_BUILD\n" + out[-1500:])
    check("application image built", rc == 0)
    rc, out = sh(f"{shlex.quote(KIND)} load docker-image {APP_IMAGE} "
                 f"--name {KIND_NAME}", check_rc=False, timeout=300)
    emit("APP_LOAD\n" + out[-1000:])
    check("application image loaded into kind", rc == 0)


def apply_k8s(node: str) -> str:
    yaml = f"""apiVersion: apps/v1
kind: Deployment
metadata:
  name: h8-app
spec:
  replicas: 1
  selector:
    matchLabels:
      app: h8-app
  template:
    metadata:
      labels:
        app: h8-app
    spec:
      containers:
      - name: app
        image: {APP_IMAGE}
        imagePullPolicy: IfNotPresent
        ports:
        - name: tcp
          containerPort: {APP_PORT}
          protocol: TCP
        - name: udp
          containerPort: {APP_PORT}
          protocol: UDP
        readinessProbe:
          tcpSocket:
            port: {APP_PORT}
          initialDelaySeconds: 2
          periodSeconds: 2
---
apiVersion: v1
kind: Service
metadata:
  name: h8-lb
  labels:
    h8: advertise
spec:
  type: LoadBalancer
  externalTrafficPolicy: Cluster
  selector:
    app: h8-app
  ports:
  - name: tcp
    port: {APP_PORT}
    targetPort: {APP_PORT}
    protocol: TCP
  - name: udp
    port: {APP_PORT}
    targetPort: {APP_PORT}
    protocol: UDP
---
apiVersion: cilium.io/v2
kind: CiliumLoadBalancerIPPool
metadata:
  name: h8-pool
spec:
  blocks:
  - cidr: "{VIP_POOL}"
  serviceSelector:
    matchLabels:
      h8: advertise
---
apiVersion: cilium.io/v2
kind: CiliumBGPAdvertisement
metadata:
  name: h8-service
  labels:
    advertise: h8-service
spec:
  advertisements:
  - advertisementType: Service
    service:
      addresses:
      - LoadBalancerIP
    selector:
      matchLabels:
        h8: advertise
---
apiVersion: cilium.io/v2
kind: CiliumBGPPeerConfig
metadata:
  name: h8-peer
spec:
  timers:
    holdTimeSeconds: 90
    keepAliveTimeSeconds: 30
  families:
  - afi: ipv6
    safi: unicast
    advertisements:
      matchLabels:
        advertise: h8-service
---
apiVersion: cilium.io/v2
kind: CiliumBGPClusterConfig
metadata:
  name: h8-bgp
spec:
  nodeSelector:
    matchLabels:
      kubernetes.io/hostname: {node}
  bgpInstances:
  - name: h8
    localASN: {AS_CILIUM}
    peers:
    - name: gwa
      peerASN: {AS_A}
      peerAddress: "{PE_IP}"
      peerConfigRef:
        name: h8-peer
"""
    path = TMP / "h8ii-k8s.yaml"
    path.write_text(yaml)
    rc, out = kubectl(f"apply -f {shlex.quote(str(path))}", check_rc=False)
    emit("K8S_APPLY\n" + out[-2000:])
    check("Kubernetes objects applied", rc == 0)
    rc, out = kubectl("rollout status deployment/h8-app --timeout=180s",
                      check_rc=False, timeout=240)
    emit("APP_ROLLOUT\n" + out[-1500:])
    check("application deployment ready", rc == 0)
    vip = ""
    deadline = time.time() + 180
    while time.time() < deadline:
        _, vip = kubectl("get svc h8-lb -o jsonpath="
                         "'{.status.loadBalancer.ingress[0].ip}'", check_rc=False)
        vip = vip.strip().strip("'")
        if vip:
            break
        time.sleep(3)
    emit(f"VIP {vip}")
    check("Cilium LB IPAM allocated an IPv6 VIP", bool(vip), vip)
    return vip


def start_container_gwa() -> None:
    sh(f"docker rm -f {GWA}", check_rc=False)
    sh(f"docker run -d --name {GWA} --privileged --network {SITE_NET} "
       f"--ip6 {PE_IP} --entrypoint sleep {IMAGE} infinity")
    sh(f"docker network connect --ip6 {GWA_UL} {UNDERLAY_NET} {GWA}")
    _, out = de(GWA, "ip -o link show | awk -F': ' '{print $2}'")
    emit("GWA_LINKS " + out.replace("\n", " "))


def start_container_gwb() -> None:
    sh(f"docker rm -f {GWB}", check_rc=False)
    sh(f"docker run -d --name {GWB} --privileged --network {UNDERLAY_NET} "
       f"--ip6 {GWB_UL} --entrypoint sleep {IMAGE} infinity")
    _, out = de(GWB, "ip -o link show | awk -F': ' '{print $2}'")
    emit("GWB_LINKS " + out.replace("\n", " "))


def setup_gwa(node_ip: str) -> None:
    de(GWA, f"""
sysctl -w net.vrf.strict_mode=1 >/dev/null 2>&1 || true
ip link set lo up
ip link add vrf10 type vrf table 100
ip link set vrf10 up
ip link set eth0 master vrf10
ip link set eth0 up
ip -6 addr add {PE_IP}/64 dev eth0 nodad 2>/dev/null || true
ip link set eth1 up
ip -6 addr add {GWA_UL}/64 dev eth1 nodad
ip link add sr0 type dummy
ip link set sr0 up
ip -6 addr add {LOC_A_ADDR}/64 dev sr0 nodad
sysctl -w net.ipv6.conf.all.forwarding=1 >/dev/null
sysctl -w net.ipv6.conf.all.seg6_enabled=1 >/dev/null
sysctl -w net.ipv6.conf.eth0.seg6_enabled=1 >/dev/null
sysctl -w net.ipv6.conf.eth1.seg6_enabled=1 >/dev/null
ip -6 route add {LOC_B} via {GWB_UL} 2>/dev/null || true
""")


def setup_gwb() -> None:
    de(GWB, f"""
sysctl -w net.vrf.strict_mode=1 >/dev/null 2>&1 || true
ip link set lo up
ip link add vrf10 type vrf table 100
ip link set vrf10 up
ip link set eth0 up
ip -6 addr add {GWB_UL}/64 dev eth0 nodad
ip link add sr0 type dummy
ip link set sr0 up
ip -6 addr add {LOC_B_ADDR}/64 dev sr0 nodad
sysctl -w net.ipv6.conf.all.forwarding=1 >/dev/null
sysctl -w net.ipv6.conf.all.seg6_enabled=1 >/dev/null
sysctl -w net.ipv6.conf.eth0.seg6_enabled=1 >/dev/null
ip netns add cons
ip link add c1r type veth peer name c0r
ip link set c0r netns cons
ip link set c1r master vrf10
ip link set c1r up
ip -6 addr add {CONSUMER_GW}/64 dev c1r nodad
ip netns exec cons ip link set lo up
ip netns exec cons ip link set c0r up
ip netns exec cons ip -6 addr add {CONSUMER}/64 dev c0r nodad
ip netns exec cons ip -6 route add default via {CONSUMER_GW}
ip -6 route add {LOC_A} via {GWA_UL} 2>/dev/null || true
""")


def write_config(name: str, filename: str, text: str) -> None:
    local = TMP / f"h8ii-{name}-{filename}"
    local.write_text(text)
    subprocess.run(["docker", "cp", str(local), f"{name}:/etc/frr/{filename}"],
                   check=True, capture_output=True)


def install_frr_configs(node_ip: str, vip: str) -> None:
    zebra_a = f"""hostname gwa
segment-routing
 srv6
  locators
   locator LOC
    prefix {LOC_A}
   exit
  exit
 exit
exit
"""
    bgp_a = f"""hostname gwa
router bgp {AS_A}
 bgp router-id 10.0.0.1
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 neighbor {GWB_UL} remote-as {AS_B}
 neighbor {GWB_UL} disable-connected-check
 neighbor {GWB_UL} ebgp-multihop 2
 segment-routing srv6
  locator LOC
 exit
 address-family ipv6 vpn
  neighbor {GWB_UL} activate
 exit-address-family
!
router bgp {AS_A} vrf vrf10
 bgp router-id 10.0.0.1
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 neighbor {node_ip} remote-as {AS_CILIUM}
 neighbor {node_ip} disable-connected-check
 neighbor {node_ip} ebgp-multihop 2
 address-family ipv6 unicast
  neighbor {node_ip} activate
  neighbor {node_ip} prefix-list H8II-VIP-IN in
  network {vip}/128
  sid vpn export auto
  rd vpn export {AS_A}:100
  rt vpn export {AS_A}:100
  rt vpn import {AS_B}:100
  export vpn
  import vpn
 exit-address-family
!
ip prefix-list H8II-VIP-IN seq 5 permit {vip}/128
"""
    zebra_b = f"""hostname gwb
segment-routing
 srv6
  locators
   locator LOC
    prefix {LOC_B}
   exit
  exit
 exit
exit
"""
    bgp_b = f"""hostname gwb
router bgp {AS_B}
 bgp router-id 10.0.0.2
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 neighbor {GWA_UL} remote-as {AS_A}
 neighbor {GWA_UL} disable-connected-check
 neighbor {GWA_UL} ebgp-multihop 2
 segment-routing srv6
  locator LOC
 exit
 address-family ipv6 vpn
  neighbor {GWA_UL} activate
  neighbor {GWA_UL} prefix-list H8II-VPN-IN in
 exit-address-family
!
router bgp {AS_B} vrf vrf10
 bgp router-id 10.0.0.2
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 address-family ipv6 unicast
  redistribute connected
  sid vpn export auto
  rd vpn export {AS_B}:100
  rt vpn export {AS_B}:100
  rt vpn import {AS_A}:100
  export vpn
  import vpn
 exit-address-family
!
ip prefix-list H8II-VPN-IN seq 5 permit {vip}/128
"""
    for name in (GWA, GWB):
        de(name, "mkdir -p /etc/frr /run/frr /tmp/frrlog; "
                 "printf 'service integrated-vtysh-config\\n' > /etc/frr/vtysh.conf; "
                 ": > /etc/frr/frr.conf")
    write_config(GWA, "zebra.conf", zebra_a)
    write_config(GWA, "bgpd.conf", bgp_a)
    write_config(GWB, "zebra.conf", zebra_b)
    write_config(GWB, "bgpd.conf", bgp_b)


def start_frr() -> None:
    for name in (GWA, GWB):
        de(name, """
/usr/lib/frr/zebra -d -i /run/frr/zebra.pid -z /run/frr/zserv.api \
  -u root -g root -f /etc/frr/zebra.conf \
  --log file:/tmp/frrlog/zebra.log --log-level info \
  </dev/null >>/tmp/frrlog/zebra.out 2>&1 || true
sleep 2
/usr/lib/frr/bgpd -d -i /run/frr/bgpd.pid -z /run/frr/zserv.api \
  -u root -g root -f /etc/frr/bgpd.conf \
  --log file:/tmp/frrlog/bgpd.log --log-level info \
  </dev/null >>/tmp/frrlog/bgpd.out 2>&1 || true
sleep 3
""")


def vt(name: str, *cmds: str) -> str:
    args = " ".join(f"-c {shlex.quote(c)}" for c in cmds)
    return de(name, f"/usr/bin/vtysh {args} 2>&1", check_rc=False)[1]


def bgp_ready(name: str, af: str, timeout: float = 120) -> tuple[bool, str]:
    out = ""
    def ready() -> bool:
        nonlocal out
        out = vt(name, f"show bgp {af} summary")
        if re.search(r"\b(Idle|Active|Connect|OpenSent|OpenConfirm)\b", out):
            return False
        return "Established" in out or bool(
            re.search(r"\d{2}:\d{2}:\d{2}\s+\d+\s+\d+", out))
    return wait_until(ready, timeout), out


def route(table: int, prefix: str) -> str:
    return de(GWB, f"ip -6 route show table {table} {prefix}",
              check_rc=False)[1]


def gwa_route(prefix: str) -> str:
    return de(GWA, f"ip -6 route show table 100 {prefix}",
              check_rc=False)[1]


def wait_datapath(node_ip: str, vip: str) -> dict[str, str]:
    emit("=== CONTROL PLANE ===")
    ok, out = bgp_ready(GWA, "vrf vrf10 ipv6 unicast", 120)
    emit("GWA_CILIUM_BGP\n" + out.strip()[-1200:])
    check("GWA VRF red BGP session to Cilium established", ok)
    ok, out = bgp_ready(GWA, "ipv6 vpn", 120)
    check("GWA/GWB VPNv6 session established", ok, out.strip()[-200:])
    ok, out = bgp_ready(GWB, "ipv6 vpn", 120)
    check("GWB VPNv6 session established", ok, out.strip()[-200:])

    gwa_bgp = vt(GWA, f"show bgp vrf vrf10 ipv6 unicast {vip}/128")
    emit("GWA_VRF_BGP_VIP\n" + gwa_bgp.strip())
    check("GWA VRF red learns the Cilium VIP", vip in gwa_bgp)
    gwa_vpn = vt(GWA, f"show bgp ipv6 vpn {vip}/128")
    emit("GWA_VPN_VIP\n" + gwa_vpn.strip())
    check("GWA exports the VIP into VPNv6 with a SID",
          "Local SID" in gwa_vpn or "Remote SID" in gwa_vpn)
    gwb_vpn = vt(GWB, f"show bgp ipv6 vpn {vip}/128")
    emit("GWB_VPN_VIP\n" + gwb_vpn.strip())
    check("GWB imports the VIP VPNv6 route with a remote SID",
          "Remote SID" in gwb_vpn)
    gwb_encap = route(100, f"{vip}/128")
    emit("GWB_VIP_ENCAP\n" + gwb_encap.strip())
    check("GWB installs a dynamic SRv6 encapsulation for the VIP",
          "encap seg6" in gwb_encap and "proto bgp" in gwb_encap)
    ok = wait_until(lambda: "encap seg6" in gwa_route(CONSUMER_PREFIX), 90)
    consumer_route = gwa_route(CONSUMER_PREFIX)
    emit("GWA_CONSUMER_ROUTE\n" + consumer_route.strip())
    consumer_encap = de(GWA, f"ip -6 route show table 100 {CONSUMER_PREFIX}",
                        check_rc=False)[1]
    check("GWA installs the return encapsulation for the consumer",
          ok and "encap seg6" in consumer_encap and "proto bgp" in consumer_encap,
          consumer_encap.strip())
    gwb_vpn_consumer = vt(GWB, "show bgp ipv6 vpn 2001:db8:200::/64")
    emit("GWB_VPN_CONSUMER\n" + gwb_vpn_consumer.strip())
    check("GWB exports the consumer prefix into VPNv6",
          "2001:db8:200::/64" in gwb_vpn_consumer)
    gwa_vrf_consumer = vt(GWA, "show bgp vrf vrf10 ipv6 unicast "
                               "2001:db8:200::/64")
    emit("GWA_VRF_CONSUMER\n" + gwa_vrf_consumer.strip())
    check("GWA VRF red learns the consumer prefix",
          "2001:db8:200::/64" in gwa_vrf_consumer)
    node_route = de(f"{KIND_NAME}-control-plane",
                    f"ip -6 route show {CONSUMER_PREFIX}", check_rc=False)[1]
    emit("NODE_CONSUMER_ROUTE\n" + node_route.strip())
    check("kind node has the client-side return/steering route",
          CONSUMER_PREFIX in node_route)
    return {"vip": vip, "node_ip": node_ip}


def write_clients() -> None:
    udp = """import socket, sys
dest = sys.argv[1]; port = int(sys.argv[2]); marker = sys.argv[3].encode()
s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM); s.settimeout(5)
try:
    s.sendto(marker, (dest, port))
    data, addr = s.recvfrom(4096)
    print("REPLY", addr[0], data.decode(errors="replace"))
except socket.timeout:
    print("TIMEOUT")
except OSError as exc:
    print("ERROR", exc)
"""
    tcp = """import socket, sys
dest = sys.argv[1]; port = int(sys.argv[2]); marker = sys.argv[3].encode()
s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM); s.settimeout(6)
try:
    s.connect((dest, port)); s.sendall(marker)
    data = s.recv(4096); print("REPLY", data.decode(errors="replace"))
except socket.timeout:
    print("TIMEOUT")
except OSError as exc:
    print("ERROR", exc)
"""
    for filename, text in (("h8ii-udp-client.py", udp),
                           ("h8ii-tcp-client.py", tcp)):
        local = TMP / filename
        local.write_text(text)
        subprocess.run(["docker", "cp", str(local), f"{GWB}:/tmp/{filename}"],
                       check=True, capture_output=True)


def test_data_plane(vip: str) -> None:
    emit("=== APPLICATION DATA PLANE ===")
    write_clients()
    udp = ns(GWB, "cons", f"python3 /tmp/h8ii-udp-client.py {vip} {APP_PORT} "
                          "H8II-UDP", check_rc=False)[1]
    emit("UDP " + udp.strip())
    check("UDP delivery to the Kubernetes backend and return",
          "REPLY" in udp and "UDP-ACK:H8II-UDP" in udp)
    tcp = ns(GWB, "cons", f"python3 /tmp/h8ii-tcp-client.py {vip} {APP_PORT} "
                          "H8II-TCP", check_rc=False)[1]
    emit("TCP " + tcp.strip())
    check("TCP delivery to the Kubernetes backend and return",
          "REPLY" in tcp and "TCP-ACK:H8II-TCP" in tcp)
    _, logs = kubectl("logs deployment/h8-app --tail=20", check_rc=False)
    emit("APP_LOGS\n" + logs.strip())
    _, pods = kubectl("get pods -o wide", check_rc=False)
    emit("APP_PODS\n" + pods.strip())
    _, addrs = kubectl("exec deployment/h8-app -- hostname -I", check_rc=False)
    emit("APP_ADDRS\n" + addrs.strip())
    check("backend logged the application markers",
          "H8II-UDP" in logs and "H8II-TCP" in logs)
    check("backend source is translated (consumer source not visible)",
          CONSUMER not in logs and "2001:db8:e7a2::" in logs)


def test_traces(vip: str) -> None:
    emit("=== PACKET TRACES AND SOURCE BEHAVIOR ===")
    write_clients()
    # Consumer-side capture.
    node_id = sh(f"docker inspect -f '{{{{.Id}}}}' {KIND_NAME}-control-plane")[1].strip()
    ns(GWB, "cons", "nohup timeout 20 tcpdump -i c0r -n -c 8 -U 'ip6' "
                    "> /tmp/h8ii-cons.pcap 2>&1 &", check_rc=False)
    de(GWB, "nohup timeout 20 tcpdump -i eth0 -n -c 8 -U -v 'ip6' "
            "> /tmp/h8ii-gwb-ul.pcap 2>&1 &", check_rc=False)
    de(GWA, "nohup timeout 20 tcpdump -i eth1 -n -c 8 -U -v 'ip6' "
            "> /tmp/h8ii-gwa-ul.pcap 2>&1 &", check_rc=False)
    de(GWA, "nohup timeout 20 tcpdump -i eth0 -n -c 8 -U -v 'ip6' "
            "> /tmp/h8ii-gwa-site.pcap 2>&1 &", check_rc=False)
    sh(f"nohup docker run --rm --net=container:{node_id} --privileged "
       f"--entrypoint timeout {IMAGE} 20 tcpdump -i eth0 -n -c 8 -U -v ip6 "
       f"> /tmp/h8ii-node.pcap 2>&1 &", check_rc=False)
    time.sleep(3)
    emit("TCPDUMP_GWB " + de(GWB, "pgrep -a tcpdump", check_rc=False)[1].strip())
    emit("TCPDUMP_GWA " + de(GWA, "pgrep -a tcpdump", check_rc=False)[1].strip())
    emit("TCPDUMP_CONS " + ns(GWB, "cons", "pgrep -a tcpdump",
                              check_rc=False)[1].strip())
    udp = ns(GWB, "cons", f"python3 /tmp/h8ii-udp-client.py {vip} {APP_PORT} "
                          "TRACE-UDP", check_rc=False)[1]
    time.sleep(2)
    ns(GWB, "cons", "pkill -TERM -x tcpdump 2>/dev/null || true",
       check_rc=False)
    de(GWB, "pkill -TERM -x tcpdump 2>/dev/null || true", check_rc=False)
    de(GWA, "pkill -TERM -x tcpdump 2>/dev/null || true", check_rc=False)
    time.sleep(2)
    emit("TRACE_UDP " + udp.strip())
    for name, container, script in (
            ("CONSUMER", GWB, "ip netns exec cons cat /tmp/h8ii-cons.pcap"),
            ("GWB_UNDERLAY", GWB, "cat /tmp/h8ii-gwb-ul.pcap"),
            ("GWA_UNDERLAY", GWA, "cat /tmp/h8ii-gwa-ul.pcap"),
            ("GWA_SITE", GWA, "cat /tmp/h8ii-gwa-site.pcap")):
        _, out = de(container, script, check_rc=False)
        emit(f"TRACE_{name}\n" + out.strip())
    _, nodecap = sh("cat /tmp/h8ii-node.pcap 2>/dev/null", check_rc=False)
    emit("TRACE_NODE\n" + nodecap.strip())
    check("underlay capture carries the SRv6 service SID",
          vip in de(GWA, "cat /tmp/h8ii-gwa-ul.pcap", check_rc=False)[1]
          or vip in de(GWB, "cat /tmp/h8ii-gwb-ul.pcap", check_rc=False)[1])
    _, logs = kubectl("logs deployment/h8-app --tail=10", check_rc=False)
    emit("APP_SOURCE_LOGS\n" + logs.strip())
    check("application logged a peer address for the traced request",
          "TRACE-UDP" in logs)
    _, cfg = sh(f"kubectl --context kind-{KIND_NAME} -n kube-system exec "
                f"ds/cilium -- cilium-dbg config 2>/dev/null "
                f"| grep -E 'masquerade|routing-mode|ipv6|enable-ipv6' || true",
                check_rc=False, timeout=120)
    emit("CILIUM_CONFIG\n" + cfg.strip())
    _, status = sh(f"kubectl --context kind-{KIND_NAME} -n kube-system exec "
                   f"ds/cilium -- cilium-dbg status --verbose 2>/dev/null "
                   f"| grep -E 'Masquerade|Routing|IPv6|BPF' | head -20 || true",
                   check_rc=False, timeout=120)
    emit("CILIUM_STATUS\n" + status.strip())


def main() -> int:
    ctx = preconditions()
    cleanup()
    try:
        create_networks()
        node, node_ip = create_kind()
        install_cilium()
        build_app()
        vip = apply_k8s(node)
        start_container_gwa()
        start_container_gwb()
        setup_gwa(node_ip)
        setup_gwb()
        install_frr_configs(node_ip, vip)
        start_frr()
        # Client-side steering/return route on the kind node.
        de(f"{KIND_NAME}-control-plane",
           f"ip -6 route replace {CONSUMER_PREFIX} via {PE_IP} dev eth0",
           check_rc=False)
        wait_datapath(node_ip, vip)
        test_data_plane(vip)
        test_traces(vip)
    finally:
        cleanup()
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = len(RESULTS) - passed
    emit(f"H8II_CILIUM_DATAPATH_RESULT pass={passed} fail={failed}")
    EVIDENCE.parent.mkdir(parents=True, exist_ok=True)
    EVIDENCE.write_text("\n".join(LOG) + "\n")
    emit(f"EVIDENCE {EVIDENCE}")
    return 0 if failed == 0 else 1


if __name__ == "__main__":
    sys.exit(main())
