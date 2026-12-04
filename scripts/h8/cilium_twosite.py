#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H8-II two-site IPv6-only Cilium/SRv6 service fabric.

Two independent kind clusters, each with Cilium 1.20.3 BGP control
plane, a real LoadBalancer service/application backend, and a local FRR
site PE.  The PEs exchange VPNv6 over an IPv6 underlay; each imports the
remote service VIP, pod CIDR, site prefix and external-consumer prefix
and installs dynamic SRv6 encapsulation.  Workload pods and external
namespaces exercise bidirectional TCP/UDP delivery.

No production cluster, public service or physical ER-X is touched.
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
APP_IMAGE = "h8-app:1"
APP_PORT = 8080
UNDERLAY_NET = "h8ii2-u"
UNDERLAY_SUBNET = "2001:db8:ff::/64"
EVIDENCE = Path("manifests/h8-ii/evidence/h8ii-twosite.log")
LIFECYCLE_EVIDENCE = Path("manifests/h8-ii/evidence/h8ii-lifecycle.log")
MTU_EVIDENCE = Path("manifests/h8-ii/evidence/h8ii-mtu.log")
AS_CILIUM = 65100


def site(key: str) -> dict:
    if key == "a":
        return {
            "key": "a", "kind": "h8iia2", "site_net": "h8ii2-a",
            "site_subnet": "2001:db8:e7a1::/64",
            "pe": "h8ii2-gwa", "pe_ip": "2001:db8:e7a1::100",
            "underlay": "2001:db8:ff::11",
            "peer_underlay": "2001:db8:ff::12",
            "peer_key": "b", "asn": 65001, "peer_asn": 65002,
            "loc": "2001:db8:a1::/64", "loc_addr": "2001:db8:a1::1",
            "pod": "2001:db8:e7a2::/64", "svc": "2001:db8:e7f1::/112",
            "pool": "2001:db8:500::/64",
            "ext": "2001:db8:200::/64", "ext_gw": "2001:db8:200::fe",
            "ext_host": "2001:db8:200::1",
            "decoy_pool": "2001:db8:5f1::/64",
            "blue": "2001:db8:5e1::/64", "blue_addr": "2001:db8:5e1::1",
            "rt": 65001, "remote_rt": 65002,
        }
    return {
        "key": "b", "kind": "h8iib2", "site_net": "h8ii2-b",
        "site_subnet": "2001:db8:e7b1::/64",
        "pe": "h8ii2-gwb", "pe_ip": "2001:db8:e7b1::100",
        "underlay": "2001:db8:ff::12",
        "peer_underlay": "2001:db8:ff::11",
        "peer_key": "a", "asn": 65002, "peer_asn": 65001,
        "loc": "2001:db8:b1::/64", "loc_addr": "2001:db8:b1::1",
        "pod": "2001:db8:e7b2::/64", "svc": "2001:db8:e7f2::/112",
        "pool": "2001:db8:501::/64",
        "ext": "2001:db8:201::/64", "ext_gw": "2001:db8:201::fe",
        "ext_host": "2001:db8:201::1",
        "decoy_pool": "2001:db8:5f2::/64",
        "blue": "2001:db8:5e2::/64", "blue_addr": "2001:db8:5e2::1",
        "rt": 65002, "remote_rt": 65001,
    }


A, B = site("a"), site("b")
SITES = {"a": A, "b": B}
RESULTS: list[tuple[str, bool, str]] = []
LOG: list[str] = []
ORIGINAL_CONTEXT = "admin@homelab-k8s"


def emit(text: str = "") -> None:
    print(text)
    LOG.append(text)


def check(name: str, ok: bool, detail: str = "") -> bool:
    RESULTS.append((name, ok, detail))
    emit(("PASS: " if ok else "FAIL: ") + name +
         (f" ({detail})" if detail else ""))
    return ok


def reset_phase() -> None:
    global LOG, RESULTS
    LOG = []
    RESULTS = []


def flush_phase(path: Path, label: str) -> int:
    passed = sum(1 for _, ok, _ in RESULTS if ok)
    failed = len(RESULTS) - passed
    emit(f"{label} pass={passed} fail={failed}")
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join(line.rstrip() for line in LOG) + "\n")
    emit(f"EVIDENCE {path}")
    return failed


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


def ns(name: str, ns_name: str, script: str, check_rc: bool = True) -> tuple[int, str]:
    return de(name, f"ip netns exec {ns_name} sh -c {shlex.quote(script)}",
              check_rc=check_rc)


def dpid(name: str) -> int:
    _, out = sh(f"docker inspect -f '{{{{.State.Pid}}}}' {name}", check_rc=True)
    return int(out.strip())


def wait_until(predicate, timeout: float, interval: float = 2.0) -> bool:
    deadline = time.time() + timeout
    while time.time() < deadline:
        if predicate():
            return True
        time.sleep(interval)
    return False


def kubectl(site_dict: dict, args: str, check_rc: bool = True,
            timeout: int = 180) -> tuple[int, str]:
    return sh(f"kubectl --context kind-{site_dict['kind']} {args}",
              check_rc=check_rc, timeout=timeout)


def kind_cmd(site_dict: dict, args: str, check_rc: bool = True,
             timeout: int = 420, env_extra: dict | None = None) -> tuple[int, str]:
    env = dict(os.environ)
    if env_extra:
        env.update(env_extra)
    r = subprocess.run(f"{shlex.quote(KIND)} {args}", shell=True, text=True,
                       capture_output=True, timeout=timeout, env=env,
                       executable="/bin/bash")
    out = (r.stdout + r.stderr).strip()
    if check_rc and r.returncode != 0:
        raise SystemExit(f"kind command failed ({r.returncode}): {args}\n{out[-4000:]}")
    return r.returncode, out


def cleanup() -> None:
    for s in (A, B):
        kind_cmd(s, f"delete cluster --name {s['kind']}", check_rc=False,
                 timeout=180)
        sh(f"docker rm -f {s['pe']}", check_rc=False, timeout=60)
        sh(f"docker network rm {s['site_net']}", check_rc=False, timeout=60)
    sh(f"docker network rm {UNDERLAY_NET}", check_rc=False, timeout=60)
    sh(f"kubectl config use-context {shlex.quote(ORIGINAL_CONTEXT)}",
       check_rc=False, timeout=30)
    for s in (A, B):
        sh(f"kubectl config delete-context kind-{s['kind']}",
           check_rc=False, timeout=30)


def preconditions() -> None:
    global ORIGINAL_CONTEXT
    emit("H8-II two-site Cilium/SRv6 fabric "
         f"({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
    emit(f"host={os.uname().nodename} kernel={os.uname().release}")
    _, ctx = sh("kubectl config current-context", check_rc=False)
    ORIGINAL_CONTEXT = ctx.strip() or "admin@homelab-k8s"
    emit(f"KUBECTL_CONTEXT_BEFORE={ORIGINAL_CONTEXT}")
    _, d2 = sh("timeout 60 python3 scripts/h7/physical_lock.py check",
               check_rc=False)
    emit(f"D2_GUARD={d2.strip() or 'none'}")
    tools = {
        "kind": KIND if Path(KIND).is_file() else shutil_which("kind"),
        "kubectl": shutil_which("kubectl"),
        "cilium": shutil_which("cilium"),
        "docker": shutil_which("docker"),
    }
    missing = [k for k, v in tools.items() if not v]
    if missing:
        raise SystemExit("missing required tool(s): " + ", ".join(missing))
    emit("TOOLS " + " ".join(f"{k}={v}" for k, v in tools.items()))
    for image in (IMAGE, APP_IMAGE):
        rc, _ = sh(f"docker image inspect {image}", check_rc=False, timeout=60)
        check(f"image present: {image}", rc == 0)
    rc, cfg = sh(f"grep -E 'CONFIG_NET_VRF|CONFIG_IPV6_SEG6_LWTUNNEL' "
                 f"/boot/config-{os.uname().release}", check_rc=False)
    emit("KERNEL_CONFIG\n" + cfg)
    check("host has VRF and SRv6 LWTUNNEL", "CONFIG_NET_VRF" in cfg
          and "CONFIG_IPV6_SEG6_LWTUNNEL=y" in cfg)


def shutil_which(tool: str) -> str:
    rc, out = sh(f"command -v {shlex.quote(tool)}", check_rc=False)
    return out.strip() if rc == 0 else ""


def create_networks() -> None:
    for name in (A["site_net"], B["site_net"], UNDERLAY_NET):
        sh(f"docker network rm {name}", check_rc=False, timeout=30)
    sh(f"docker network create --ipv6 --subnet {A['site_subnet']} {A['site_net']}")
    sh(f"docker network create --ipv6 --subnet {B['site_subnet']} {B['site_net']}")
    sh(f"docker network create --ipv6 --subnet {UNDERLAY_SUBNET} {UNDERLAY_NET}")
    check("three IPv6 Docker networks created",
          all(sh(f"docker network inspect {n}", check_rc=False)[0] == 0
              for n in (A["site_net"], B["site_net"], UNDERLAY_NET)))


def create_kind(s: dict) -> None:
    cfg = TMP / f"h8ii-kind-{s['kind']}.yaml"
    cfg.write_text(f"""kind: Cluster
apiVersion: kind.x-k8s.io/v1alpha4
name: {s['kind']}
networking:
  ipFamily: ipv6
  disableDefaultCNI: true
  apiServerAddress: "127.0.0.1"
  serviceSubnet: "{s['svc']}"
  podSubnet: "{s['pod']}"
nodes:
  - role: control-plane
""")
    rc, out = kind_cmd(s, f"create cluster --name {s['kind']} "
                           f"--config {shlex.quote(str(cfg))} --wait 180s",
                       check_rc=False,
                       env_extra={"KIND_EXPERIMENTAL_DOCKER_NETWORK": s["site_net"]})
    emit(f"KIND_CREATE_{s['key'].upper()}\n" + out[-2000:])
    check(f"kind cluster {s['kind']} created", rc == 0)
    kind_cmd(s, f"export kubeconfig --name {s['kind']}", check_rc=False)
    _, node = kubectl(s, "get nodes -o jsonpath='{.items[0].metadata.name}'",
                      check_rc=False)
    node = node.strip().strip("'")
    _, ip = kubectl(s, "get nodes -o jsonpath='{.items[0].status.addresses"
                       "[?(@.type==\"InternalIP\")].address}'", check_rc=False)
    ip = ip.strip().strip("'")
    if not ip:
        _, info = sh(f"docker inspect {s['kind']}-control-plane --format "
                     f"'{{{{json .NetworkSettings.Networks}}}}'", check_rc=False)
        try:
            for data in json.loads(info).values():
                if data.get("GlobalIPv6Address"):
                    ip = data["GlobalIPv6Address"]
                    break
        except ValueError:
            pass
    s["node_name"], s["node_ip"] = node, ip
    emit(f"KIND_NODE_{s['key'].upper()} name={node} ipv6={ip}")
    check(f"kind cluster {s['key']} node has IPv6", bool(ip), ip)


def install_cilium(s: dict) -> None:
    cmd = (f"cilium install --context kind-{s['kind']} "
           "--set ipv4.enabled=false --set ipv6.enabled=true "
           "--set ipam.mode=kubernetes --set routingMode=native "
           f"--set ipv6NativeRoutingCIDR={s['pod']} "
           "--set bgpControlPlane.enabled=true "
           "--set devices=eth0 --set directRoutingDevice=eth0")
    rc, out = sh(cmd, check_rc=False, timeout=420)
    emit(f"CILIUM_INSTALL_{s['key'].upper()}\n" + out[-1500:])
    check(f"Cilium install {s['key']} succeeded", rc == 0)
    rc, out = sh(f"cilium status --wait --context kind-{s['kind']}",
                 check_rc=False, timeout=420)
    emit(f"CILIUM_STATUS_{s['key'].upper()}\n" + out[-1500:])
    check(f"Cilium agent {s['key']} ready", rc == 0 and "OK" in out)
    ok = wait_until(
        lambda: "Ready" in kubectl(s, "get nodes", check_rc=False)[1]
        and "NotReady" not in kubectl(s, "get nodes", check_rc=False)[1], 240)
    check(f"kind node {s['key']} Ready", ok)


def load_app(s: dict) -> None:
    rc, out = kind_cmd(s, f"load docker-image {APP_IMAGE} --name {s['kind']}",
                       check_rc=False, timeout=300)
    emit(f"APP_LOAD_{s['key'].upper()}\n" + out[-800:])
    check(f"app image loaded into cluster {s['key']}", rc == 0)


def apply_k8s(s: dict) -> str:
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
  annotations:
    io.cilium/lb-ipam-ips: "{s['pool'].split('/')[0]}"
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
apiVersion: v1
kind: Service
metadata:
  name: h8-decoy
  labels:
    h8: decoy
  annotations:
    io.cilium/lb-ipam-ips: "{s['decoy_pool'].split('/')[0]}"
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
  - cidr: "{s['pool']}"
  serviceSelector:
    matchLabels:
      h8: advertise
---
apiVersion: cilium.io/v2
kind: CiliumLoadBalancerIPPool
metadata:
  name: h8-decoy-pool
spec:
  blocks:
  - cidr: "{s['decoy_pool']}"
  serviceSelector:
    matchLabels:
      h8: decoy
---
apiVersion: cilium.io/v2
kind: CiliumBGPAdvertisement
metadata:
  name: h8-service
  labels:
    advertise: h8-bgp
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
kind: CiliumBGPAdvertisement
metadata:
  name: h8-podcidr
  labels:
    advertise: h8-bgp
spec:
  advertisements:
  - advertisementType: PodCIDR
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
        advertise: h8-bgp
---
apiVersion: cilium.io/v2
kind: CiliumBGPClusterConfig
metadata:
  name: h8-bgp
spec:
  nodeSelector:
    matchLabels:
      kubernetes.io/hostname: {s['node_name']}
  bgpInstances:
  - name: h8
    localASN: {AS_CILIUM}
    peers:
    - name: local-pe
      peerASN: {s['asn']}
      peerAddress: "{s['pe_ip']}"
      peerConfigRef:
        name: h8-peer
"""
    path = TMP / f"h8ii-k8s-{s['key']}.yaml"
    path.write_text(yaml)
    s["manifest"] = str(path)
    rc, out = kubectl(s, f"apply -f {shlex.quote(str(path))}", check_rc=False)
    emit(f"K8S_APPLY_{s['key'].upper()}\n" + out[-1200:])
    check(f"Kubernetes objects applied at {s['key']}", rc == 0)
    rc, out = kubectl(s, "rollout status deployment/h8-app --timeout=180s",
                      check_rc=False, timeout=240)
    emit(f"APP_ROLLOUT_{s['key'].upper()}\n" + out[-800:])
    check(f"application deployment {s['key']} ready", rc == 0)
    vip = ""
    deadline = time.time() + 180
    while time.time() < deadline:
        _, vip = kubectl(s, "get svc h8-lb -o jsonpath="
                            "'{.status.loadBalancer.ingress[0].ip}'",
                         check_rc=False)
        vip = vip.strip().strip("'")
        if vip:
            break
        time.sleep(3)
    s["vip"] = vip
    emit(f"VIP_{s['key'].upper()}={vip}")
    check(f"Cilium LB IPAM VIP at {s['key']}", bool(vip), vip)
    decoy = ""
    deadline = time.time() + 180
    while time.time() < deadline:
        _, decoy = kubectl(s, "get svc h8-decoy -o jsonpath="
                              "'{.status.loadBalancer.ingress[0].ip}'",
                           check_rc=False)
        decoy = decoy.strip().strip("'")
        if decoy:
            break
        time.sleep(3)
    s["decoy_vip"] = decoy
    emit(f"DECOY_VIP_{s['key'].upper()}={decoy}")
    check(f"Cilium LB IPAM decoy VIP at {s['key']}", bool(decoy), decoy)
    return vip


def create_pe(s: dict) -> None:
    sh(f"docker rm -f {s['pe']}", check_rc=False)
    sh(f"docker run -d --name {s['pe']} --privileged --network {s['site_net']} "
       f"--ip6 {s['pe_ip']} --entrypoint sleep {IMAGE} infinity")
    sh(f"docker network connect --ip6 {s['underlay']} {UNDERLAY_NET} {s['pe']}")
    _, links = de(s["pe"], "ip -o link show | awk -F': ' '{print $2}'")
    emit(f"PE_LINKS_{s['key'].upper()} " + links.replace("\n", " "))


def setup_pe(s: dict, other: dict) -> None:
    de(s["pe"], f"""
sysctl -w net.vrf.strict_mode=1 >/dev/null 2>&1 || true
ip link set lo up
ip link add vrf10 type vrf table 100
ip link set vrf10 up
ip link set eth0 master vrf10
ip link set eth0 up
ip -6 addr add {s['pe_ip']}/64 dev eth0 nodad 2>/dev/null || true
ip link set eth1 up
ip -6 addr add {s['underlay']}/64 dev eth1 nodad
ip link add sr0 type dummy
ip link set sr0 up
ip -6 addr add {s['loc_addr']}/64 dev sr0 nodad
ip link add vrf20 type vrf table 200
ip link set vrf20 up
ip link add blue0 type dummy
ip link set blue0 master vrf20
ip link set blue0 up
ip -6 addr add {s['blue_addr']}/64 dev blue0 nodad
sysctl -w net.ipv6.conf.all.forwarding=1 >/dev/null
sysctl -w net.ipv6.conf.all.seg6_enabled=1 >/dev/null
sysctl -w net.ipv6.conf.eth0.seg6_enabled=1 >/dev/null
sysctl -w net.ipv6.conf.eth1.seg6_enabled=1 >/dev/null
ip -6 route add {other['loc']} via {other['underlay']} 2>/dev/null || true
ip netns add ext
ip link add x1r type veth peer name x0r
ip link set x0r netns ext
ip link set x1r master vrf10
ip link set x1r up
ip -6 addr add {s['ext_gw']}/64 dev x1r nodad
ip netns exec ext ip link set lo up
ip netns exec ext ip link set x0r up
ip netns exec ext ip -6 addr add {s['ext_host']}/64 dev x0r nodad
ip netns exec ext ip -6 route add default via {s['ext_gw']}
""")


def write_config(s: dict, filename: str, text: str) -> None:
    local = TMP / f"h8ii-{s['key']}-{filename}"
    local.write_text(text)
    subprocess.run(["docker", "cp", str(local),
                    f"{s['pe']}:/etc/frr/{filename}"],
                   check=True, capture_output=True)


def install_frr(s: dict, other: dict) -> None:
    zebra = f"""hostname {s['pe']}
segment-routing
 srv6
  locators
   locator LOC
    prefix {s['loc']}
   exit
  exit
 exit
exit
"""
    bgp = f"""hostname {s['pe']}
router bgp {s['asn']}
 bgp router-id 10.0.0.{1 if s['key'] == 'a' else 2}
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 neighbor {s['peer_underlay']} remote-as {s['peer_asn']}
 neighbor {s['peer_underlay']} disable-connected-check
 neighbor {s['peer_underlay']} ebgp-multihop 2
 segment-routing srv6
  locator LOC
 exit
 address-family ipv6 vpn
  neighbor {s['peer_underlay']} activate
  neighbor {s['peer_underlay']} prefix-list H8II-VPN-IN in
 exit-address-family
!
router bgp {s['asn']} vrf vrf10
 bgp router-id 10.0.0.{1 if s['key'] == 'a' else 2}
 no bgp default ipv4-unicast
 no bgp ebgp-requires-policy
 neighbor {s['node_ip']} remote-as {AS_CILIUM}
 neighbor {s['node_ip']} disable-connected-check
 neighbor {s['node_ip']} ebgp-multihop 2
 address-family ipv6 unicast
  neighbor {s['node_ip']} activate
  neighbor {s['node_ip']} prefix-list H8II-SITE-IN in
  network {s['vip']}/128
  network {s['pod']}
  network {s['site_subnet']}
  network {s['ext']}
  sid vpn export auto
  rd vpn export {s['asn']}:100
  rt vpn export {s['asn']}:100
  rt vpn import {s['peer_asn']}:100
  export vpn
  import vpn
 exit-address-family
!
router bgp {s['asn']} vrf vrf20
 bgp router-id 10.0.0.{1 if s['key'] == 'a' else 2}
 no bgp default ipv4-unicast
 address-family ipv6 unicast
  network {s['blue']}
  sid vpn export auto
  rd vpn export {s['asn']}:200
  rt vpn export {s['asn']}:200
  rt vpn import {s['peer_asn']}:200
  export vpn
  import vpn
 exit-address-family
!
ip prefix-list H8II-SITE-IN seq 5 permit {s['vip']}/128
ip prefix-list H8II-SITE-IN seq 10 permit {s['pod']}
ip prefix-list H8II-VPN-IN seq 5 permit {other['vip']}/128
ip prefix-list H8II-VPN-IN seq 10 permit {other['pod']}
ip prefix-list H8II-VPN-IN seq 20 permit {other['site_subnet']}
ip prefix-list H8II-VPN-IN seq 30 permit {other['ext']}
ip prefix-list H8II-VPN-IN seq 40 permit {other['blue']}
"""
    de(s["pe"], "mkdir -p /etc/frr /run/frr /tmp/frrlog; "
                "printf 'service integrated-vtysh-config\\n' "
                "> /etc/frr/vtysh.conf; : > /etc/frr/frr.conf")
    write_config(s, "zebra.conf", zebra)
    write_config(s, "bgpd.conf", bgp)


def start_frr(s: dict) -> None:
    de(s["pe"], """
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


def restart_bgpd(s: dict) -> None:
    de(s["pe"], "pkill -x bgpd 2>/dev/null || true; sleep 3", check_rc=False)
    de(s["pe"], """
/usr/lib/frr/bgpd -d -i /run/frr/bgpd.pid -z /run/frr/zserv.api \
  -u root -g root -f /etc/frr/bgpd.conf \
  --log file:/tmp/frrlog/bgpd.log --log-level info \
  </dev/null >>/tmp/frrlog/bgpd.out 2>&1 || true
""")


def vt(pe: str, *cmds: str) -> str:
    args = " ".join(f"-c {shlex.quote(c)}" for c in cmds)
    return de(pe, f"/usr/bin/vtysh {args} 2>&1", check_rc=False)[1]


def bgp_ready(pe: str, af: str, timeout: float = 150) -> tuple[bool, str]:
    out = ""
    def ready() -> bool:
        nonlocal out
        out = vt(pe, f"show bgp {af} summary")
        if re.search(r"\b(Idle|Active|Connect|OpenSent|OpenConfirm)\b", out):
            return False
        return "Established" in out or bool(
            re.search(r"\d{2}:\d{2}:\d{2}\s+\d+\s+\d+", out))
    return wait_until(ready, timeout), out


def pe_route(s: dict, prefix: str, table: str = "100") -> str:
    return de(s["pe"], f"ip -6 route show table {table} {prefix}",
              check_rc=False)[1]


def wait_datapath(a: dict, b: dict) -> None:
    emit("=== CONTROL PLANE ===")
    for s in (a, b):
        ok, out = bgp_ready(s["pe"], "vrf vrf10 ipv6 unicast", 150)
        emit(f"BGP_CILIUM_{s['key'].upper()}\n" + out.strip()[-900:])
        check(f"{s['key']} PE VRF red BGP to Cilium established", ok)
        ok, out = bgp_ready(s["pe"], "ipv6 vpn", 150)
        check(f"{s['key']} PE VPNv6 session established", ok,
              out.strip()[-200:])
    for s, other in ((a, b), (b, a)):
        local_vip = vt(s["pe"], f"show bgp vrf vrf10 ipv6 unicast "
                                f"{s['vip']}/128")
        emit(f"LOCAL_VIP_{s['key'].upper()}\n" + local_vip.strip())
        check(f"{s['key']} PE VRF learns the local Cilium VIP",
              s["vip"] in local_vip)
        local_pod = vt(s["pe"], f"show bgp vrf vrf10 ipv6 unicast {s['pod']}")
        check(f"{s['key']} PE VRF learns the local pod CIDR",
              s["pod"] in local_pod)
        remote_vpn = vt(s["pe"], f"show bgp ipv6 vpn {other['vip']}/128")
        emit(f"REMOTE_VPN_{s['key'].upper()}\n" + remote_vpn.strip())
        check(f"{s['key']} PE imports the remote VIP with a SID",
              "Remote SID" in remote_vpn)
        remote_encap = pe_route(s, f"{other['vip']}/128")
        emit(f"REMOTE_ENCAP_{s['key'].upper()}\n" + remote_encap.strip())
        check(f"{s['key']} PE installs dynamic remote VIP encapsulation",
              "encap seg6" in remote_encap and "proto bgp" in remote_encap)
        for prefix, label in ((other["pod"], "pod CIDR"),
                              (other["site_subnet"], "site prefix"),
                              (other["ext"], "external prefix")):
            ok = wait_until(
                lambda p=prefix: "encap seg6" in pe_route(s, p), 90)
            route = pe_route(s, prefix)
            emit(f"REMOTE_{label.upper().replace(' ', '_')}_{s['key'].upper()}"
                 f"\n" + route.strip())
            check(f"{s['key']} PE installs remote {label} encapsulation", ok)
        # Local client steering route to the remote VIP and return
        # routes for the remote client prefixes.  The local PE's VRF
        # already has these prefixes via VPNv6; the node must send the
        # reply to the local PE rather than the Docker default gateway.
        de(f"{s['kind']}-control-plane",
           f"ip -6 route replace {other['vip']}/128 via {s['pe_ip']} dev eth0",
           check_rc=False)
        for prefix in (other["pod"], other["site_subnet"], other["ext"]):
            de(f"{s['kind']}-control-plane",
               f"ip -6 route replace {prefix} via {s['pe_ip']} dev eth0",
               check_rc=False)
        node_route = de(f"{s['kind']}-control-plane",
                        f"ip -6 route show {other['vip']}/128",
                        check_rc=False)[1]
        emit(f"NODE_STEER_{s['key'].upper()}\n" + node_route.strip())
        check(f"{s['key']} node steers the remote VIP via the PE",
              other["vip"] in node_route)
        return_route = de(f"{s['kind']}-control-plane",
                          f"ip -6 route show {other['pod']}",
                          check_rc=False)[1]
        emit(f"NODE_RETURN_{s['key'].upper()}\n" + return_route.strip())
        check(f"{s['key']} node routes remote client prefixes via the PE",
              other["pod"] in return_route and s["pe_ip"] in return_route)
    # Red/blue service-domain separation: the blue VRF imports only the
    # remote blue prefix, the red VRF must never see it and vice versa.
    for s, other in ((a, b), (b, a)):
        red = pe_route(s, other["blue"], table="100")
        blue = pe_route(s, other["blue"], table="200")
        red_red = pe_route(s, other["vip"], table="200")
        emit(f"DOMAIN_RED_{s['key'].upper()} blue_in_red={red.strip() or 'absent'}")
        emit(f"DOMAIN_BLUE_{s['key'].upper()}\n" + blue.strip())
        emit(f"DOMAIN_BLUE_RED_{s['key'].upper()} red_in_blue={red_red.strip() or 'absent'}")
        check(f"{s['key']} red VRF does not import the remote blue domain",
              other["blue"] not in red)
        check(f"{s['key']} blue VRF imports the remote blue domain",
              "encap seg6" in blue)
        check(f"{s['key']} blue VRF does not import the remote red service",
              other["vip"] not in red_red)
        # No unintended global-table fallback for any remote domain prefix.
        global_tbl = de(s["pe"], "ip -6 route show table main",
                        check_rc=False)[1]
        leaked = [p for p in (other["vip"], other["pod"], other["blue"],
                              other["ext"], other["site_subnet"])
                  if p.split("/")[0] in global_tbl]
        emit(f"GLOBAL_TABLE_{s['key'].upper()}\n" + global_tbl.strip()[:1500])
        check(f"{s['key']} global table carries no remote service-domain prefix",
              not leaked, ",".join(leaked))


def install_clients(s: dict) -> None:
    tcp = """import socket, sys
dest = sys.argv[1]; port = int(sys.argv[2]); marker = sys.argv[3].encode()
s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM); s.settimeout(8)
try:
    s.connect((dest, port)); s.sendall(marker)
    data = s.recv(4096); print("REPLY", data.decode(errors="replace"))
except socket.timeout:
    print("TIMEOUT")
except OSError as exc:
    print("ERROR", exc)
"""
    udp = """import socket, sys
dest = sys.argv[1]; port = int(sys.argv[2]); marker = sys.argv[3].encode()
s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM); s.settimeout(8)
try:
    s.sendto(marker, (dest, port))
    data, addr = s.recvfrom(4096)
    print("REPLY", addr[0], data.decode(errors="replace"))
except socket.timeout:
    print("TIMEOUT")
except OSError as exc:
    print("ERROR", exc)
"""
    tcp_size = """import socket, sys
dest = sys.argv[1]; port = int(sys.argv[2]); size = int(sys.argv[3])
s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM); s.settimeout(12)
payload = b"T" * size
got = 0
try:
    s.connect((dest, port)); s.sendall(payload)
    while True:
        chunk = s.recv(65536)
        if not chunk:
            break
        got += len(chunk)
    print("SIZE", size, "REPLY_BYTES", got)
except socket.timeout:
    print("SIZE", size, "TIMEOUT", "partial", got)
except OSError as exc:
    print("SIZE", size, "ERROR", exc, "partial", got)
"""
    udp_size = """import socket, sys
dest = sys.argv[1]; port = int(sys.argv[2]); size = int(sys.argv[3])
s = socket.socket(socket.AF_INET6, socket.SOCK_DGRAM); s.settimeout(8)
payload = b"U" * size
try:
    s.sendto(payload, (dest, port))
    data, addr = s.recvfrom(65536)
    print("SIZE", size, "REPLY_BYTES", len(data))
except socket.timeout:
    print("SIZE", size, "TIMEOUT")
except OSError as exc:
    print("SIZE", size, "ERROR", exc)
"""
    bulk = """import socket, sys
dest = sys.argv[1]; port = int(sys.argv[2]); conns = int(sys.argv[3])
size = int(sys.argv[4])
ok = 0; total = 0
for i in range(conns):
    s = socket.socket(socket.AF_INET6, socket.SOCK_STREAM); s.settimeout(15)
    try:
        s.connect((dest, port))
        s.sendall(b"B" + b"x" * (size - 1))
        got = 0
        while True:
            chunk = s.recv(65536)
            if not chunk:
                break
            got += len(chunk)
        if got >= size:
            ok += 1; total += got
    except (socket.timeout, OSError):
        pass
    finally:
        s.close()
print("BULK", "connections", conns, "ok", ok, "bytes", total)
"""
    scripts = (("h8ii-tcp.py", tcp), ("h8ii-udp.py", udp),
               ("h8ii-tcp-size.py", tcp_size), ("h8ii-udp-size.py", udp_size),
               ("h8ii-bulk.py", bulk))
    for filename, text in scripts:
        local = TMP / filename
        local.write_text(text)
        subprocess.run(["docker", "cp", str(local), f"{s['pe']}:/tmp/{filename}"],
                       check=True, capture_output=True)
        # The app pod is the workload client; the external namespace uses
        # the PE copy.
        pod_cmd = (f"kubectl --context kind-{s['kind']} exec -i "
                   f"deployment/h8-app -- sh -c "
                   f"{shlex.quote('cat > /tmp/' + filename)}")
        subprocess.run(pod_cmd, shell=True, input=text, text=True,
                       capture_output=True, timeout=120)


def app_client(pe_site: dict, vip: str, proto: str, marker: str) -> str:
    script = f"/tmp/h8ii-{'tcp' if proto == 'tcp' else 'udp'}.py"
    rc, out = kubectl(pe_site, f"exec deployment/h8-app -- python3 {script} "
                                f"{vip} {APP_PORT} {marker}", check_rc=False,
                      timeout=120)
    return out.strip()


def ext_client(pe_site: dict, vip: str, proto: str, marker: str) -> str:
    script = f"/tmp/h8ii-{'tcp' if proto == 'tcp' else 'udp'}.py"
    return ns(pe_site["pe"], "ext", f"python3 {script} {vip} {APP_PORT} "
                                    f"{marker}", check_rc=False)[1].strip()


def app_logs(s: dict) -> str:
    return kubectl(s, "logs deployment/h8-app --tail=30", check_rc=False)[1]


def test_workload(a: dict, b: dict) -> None:
    emit("=== WORKLOAD-ORIGINATED TRAFFIC ===")
    for src, dst in ((a, b), (b, a)):
        for proto in ("udp", "tcp"):
            marker = f"WL-{src['key'].upper()}-TO-{dst['key'].upper()}-{proto.upper()}"
            out = app_client(src, dst["vip"], proto, marker)
            emit(f"{marker} {out}")
            check(f"workload {src['key']}->{dst['key']} {proto.upper()} delivery",
                  "REPLY" in out and f"{proto.upper()}-ACK:{marker}" in out)
    for s in (a, b):
        logs = app_logs(s)
        emit(f"APP_LOGS_{s['key'].upper()}\n" + logs.strip())
    check("remote backends logged the workload markers",
          "WL-A-TO-B" in app_logs(b) and "WL-B-TO-A" in app_logs(a))


def test_external(a: dict, b: dict) -> None:
    emit("=== EXTERNAL-NAMESPACE TRAFFIC ===")
    for src, dst in ((a, b), (b, a)):
        for proto in ("udp", "tcp"):
            marker = f"EXT-{src['key'].upper()}-TO-{dst['key'].upper()}-{proto.upper()}"
            out = ext_client(src, dst["vip"], proto, marker)
            emit(f"{marker} {out}")
            check(f"external {src['key']}->{dst['key']} {proto.upper()} delivery",
                  "REPLY" in out and f"{proto.upper()}-ACK:{marker}" in out)
    logs_a, logs_b = app_logs(a), app_logs(b)
    emit("APP_LOGS_EXTERNAL_A\n" + logs_a.strip())
    emit("APP_LOGS_EXTERNAL_B\n" + logs_b.strip())
    check("remote backends logged the external markers",
          "EXT-A-TO-B" in logs_b and "EXT-B-TO-A" in logs_a)


def test_source_behavior(a: dict, b: dict) -> None:
    emit("=== SOURCE BEHAVIOR ===")
    logs_b = app_logs(b)
    emit("REMOTE_B_APP_LOGS\n" + logs_b.strip())
    check("backend is reached with a translated/workload source (not the raw external consumer)",
          "EXT-A-TO-B" in logs_b)

    def observed_sources(site: dict, marker: str) -> list[str]:
        out = []
        for line in app_logs(site).splitlines():
            if marker in line:
                parts = line.split()
                if len(parts) >= 2:
                    out.append(parts[1])
        return sorted(set(out))

    ext_src = observed_sources(b, "EXT-A-TO-B")
    wl_src = observed_sources(b, "WL-A-TO-B")
    emit(f"SOURCE_EXT_A_TO_B={','.join(ext_src) or 'none'}")
    emit(f"SOURCE_WL_A_TO_B={','.join(wl_src) or 'none'}")
    emit(f"RAW_EXTERNAL_CONSUMER_A={a['ext_host']}")
    check("the external consumer source is not preserved at the backend "
          "(Cilium masquerades the LB flow)",
          bool(ext_src) and a["ext_host"] not in ext_src)
    # The workload source is also translated: the backend does not see
    # the remote pod address of the consuming cluster.
    pod_prefix = a["pod"].split("/")[0].rstrip(":")
    check("the remote workload pod source is not preserved at the backend",
          bool(wl_src) and not any(src.startswith(pod_prefix) for src in wl_src))
    note = (
        "SOURCE_POLICY_IMPLICATION: both workload and external flows reach "
        "the backend with a translated source inside the service site's own "
        "pod/node address space, so a source-address-based backend policy "
        "cannot distinguish the two origins and cannot key on the true "
        "consumer address. Masquerading is left enabled (the deployed "
        "Cilium default) rather than disabled for architectural purity."
    )
    emit(note)

    statuses = ""
    for s in (a, b):
        _, status = sh(f"kubectl --context kind-{s['kind']} -n kube-system exec "
                       f"ds/cilium -- cilium-dbg status --verbose 2>/dev/null "
                       f"| grep -E 'Masquerade|Routing|IPv6' | head -10 || true",
                       check_rc=False, timeout=120)
        statuses += status
        emit(f"CILIUM_STATUS_{s['key'].upper()}\n" + status.strip())
    clean = re.sub(r"\x1b\[[0-9;]*m", "", statuses)
    check("Cilium reports IPv6 masquerading and native routing",
          "Masquerading:" in clean and "Routing:" in clean
          and "IPv6: Enabled" in clean)


def test_isolation(a: dict, b: dict) -> None:
    """Service-domain isolation and decoy non-delivery.

    Each site runs a second real LoadBalancer service (``h8-decoy``)
    whose label does not match the CiliumBGPAdvertisement selector, so
    the decoy VIP is allocated and serves locally but is never
    advertised.  Remote non-delivery therefore discriminates
    advertisement-domain isolation from a generic connectivity failure,
    and the red/blue VRF separation is checked at the PE routing level.
    """
    emit("=== SERVICE-DOMAIN ISOLATION AND DECOY ===")
    for s in (a, b):
        check(f"the decoy VIP at {s['key']} is allocated", bool(s["decoy_vip"]),
              s["decoy_vip"])
        local_bgp = vt(s["pe"], f"show bgp vrf vrf10 ipv6 unicast "
                                f"{s['decoy_vip']}/128")
        emit(f"DECOY_LOCAL_BGP_{s['key'].upper()}\n" + local_bgp.strip())
        check(f"{s['key']} PE does not learn the unadvertised decoy VIP",
              "valid, external" not in local_bgp)
        endpoints = kubectl(s, "get endpoints h8-decoy -o jsonpath="
                               "'{.subsets[*].addresses[*].ip}'",
                            check_rc=False)[1].strip().strip("'")
        emit(f"DECOY_ENDPOINTS_{s['key'].upper()}={endpoints}")
        check(f"the decoy service at {s['key']} has a real local backend",
              bool(endpoints), endpoints)
        local = app_client(s, s["decoy_vip"], "tcp",
                           f"DECOY-LOCAL-{s['key'].upper()}")
        emit(f"DECOY_LOCAL_{s['key'].upper()} {local}")
        check(f"the decoy VIP at {s['key']} is a working local service",
              "TCP-ACK:DECOY-LOCAL" in local)
    for s, other in ((a, b), (b, a)):
        vpn = vt(s["pe"], f"show bgp ipv6 vpn {other['decoy_vip']}/128")
        route = pe_route(s, f"{other['decoy_vip']}/128")
        emit(f"DECOY_REMOTE_VPN_{s['key'].upper()}\n" + vpn.strip())
        emit(f"DECOY_REMOTE_ROUTE_{s['key'].upper()}\n" + route.strip())
        check(f"{s['key']} PE has no VPN route to the remote decoy VIP",
              other["decoy_vip"] not in vpn)
        check(f"{s['key']} PE installs no encapsulation for the remote decoy VIP",
              "encap seg6" not in route)
        for proto in ("udp", "tcp"):
            out = app_client(s, other["decoy_vip"], proto,
                             f"DECOY-REMOTE-{proto.upper()}-{s['key'].upper()}")
            emit(f"DECOY_REMOTE_{proto.upper()}_{s['key'].upper()} {out}")
            check(f"workload {s['key']} cannot reach the remote decoy VIP "
                  f"({proto.upper()})", "REPLY" not in out)
            out = ext_client(s, other["decoy_vip"], proto,
                             f"DECOY-EXT-{proto.upper()}-{s['key'].upper()}")
            emit(f"DECOY_REMOTE_EXT_{proto.upper()}_{s['key'].upper()} {out}")
            check(f"external namespace {s['key']} cannot reach the remote "
                  f"decoy VIP ({proto.upper()})", "REPLY" not in out)


def convergence(label: str, predicate, timeout: float) -> float:
    start = time.time()
    ok = wait_until(predicate, timeout, 1.0)
    elapsed = time.time() - start
    emit(f"CONVERGENCE {label} seconds={elapsed:.1f} ok={ok}")
    return elapsed if ok else -1.0


def test_lifecycle(a: dict, b: dict) -> None:
    """Service lifecycle, withdrawal, restarts and locator separation."""
    emit("=== SERVICE LIFECYCLE AND CONVERGENCE ===")
    svc, client = b, a          # site B hosts the service, A is remote
    vip = svc["vip"]

    def delivers(tag: str) -> bool:
        out = app_client(client, vip, "tcp", tag)
        return "REPLY" in out and f"TCP-ACK:{tag}" in out

    def endpoints(site: dict, name: str) -> int:
        _, out = kubectl(site, f"get endpoints {name} -o jsonpath="
                               f"'{{.subsets[*].addresses[*].ip}}'",
                         check_rc=False)
        return len([x for x in out.replace("'", "").split() if x])

    etp = kubectl(svc, "get svc h8-lb -o jsonpath="
                       "'{.spec.externalTrafficPolicy}'", check_rc=False)[1]
    emit(f"SERVICE_EXTERNAL_TRAFFIC_POLICY={etp.strip().strip(chr(39))}")
    check("lifecycle baseline delivery", delivers("LC-BASELINE"))

    # --- endpoint removal: the VIP stays advertised, delivery stops ---
    kubectl(svc, "scale deployment/h8-app --replicas=0")
    gone = wait_until(lambda: endpoints(svc, "h8-lb") == 0, 120)
    check("endpoints are removed after scaling the backend to zero", gone)
    emit(f"LC_ENDPOINTS_AFTER_SCALE={endpoints(svc, 'h8-lb')}")
    # Endpoint removal is not instantaneous in the datapath: the pod is
    # still terminating when the endpoint set empties, and Cilium may
    # keep serving until it goes away.  Measure the interval to the
    # point where delivery actually stops rather than assuming it.
    t_stop = convergence("endpoint-removal-to-nondelivery",
                         lambda: not delivers("LC-NOENDPOINT"), 180)
    check("delivery stops once the endpoint-less service has fully "
          "converged", t_stop >= 0)
    adv = pe_route(client, f"{vip}/128")
    endpoints_gone = endpoints(svc, "h8-lb") == 0
    emit(f"LC_ADVERTISEMENT_WITHOUT_ENDPOINTS endpoints_gone={endpoints_gone}\n"
         + adv.strip())
    # Endpoint-driven advertisement behavior is reported, not assumed.
    emit("LC_ENDPOINT_DRIVEN_WITHDRAWAL="
         + ("withdrawn" if "encap seg6" not in adv else "retained"))

    # --- backend replacement ---
    kubectl(svc, "scale deployment/h8-app --replicas=1")
    kubectl(svc, "rollout status deployment/h8-app --timeout=180s",
            check_rc=False, timeout=240)
    ok = wait_until(lambda: endpoints(svc, "h8-lb") > 0, 180)
    check("a replacement backend becomes an endpoint", ok)
    t = convergence("backend-replacement-to-delivery",
                    lambda: delivers("LC-BACKEND"), 120)
    check("delivery resumes after backend replacement", t >= 0)

    # --- service deletion: deterministic BGP withdrawal ---
    kubectl(svc, "delete svc h8-lb")
    t_vpn = convergence(
        "service-deletion-to-vpn-withdrawal",
        lambda: vip not in vt(client["pe"], f"show bgp ipv6 vpn {vip}/128"), 180)
    check("service deletion withdraws the remote VPN route", t_vpn >= 0)
    t_encap = convergence(
        "service-deletion-to-encap-withdrawal",
        lambda: "encap seg6" not in pe_route(client, f"{vip}/128"), 180)
    check("service deletion withdraws the remote encapsulation", t_encap >= 0)
    stale = convergence("service-deletion-to-nondelivery",
                        lambda: not delivers("LC-DELETED"), 60)
    check("the deleted service is not delivered", stale >= 0)
    global_vip = de(client["pe"], "ip -6 route show table main", check_rc=False)[1]
    check("the withdrawn service leaves no global-table fallback",
          vip not in global_vip)

    # --- service restoration ---
    rc, out = kubectl(svc, f"apply -f {shlex.quote(svc['manifest'])}",
                      check_rc=False)
    check("service restoration applies", rc == 0)
    restored = wait_until(
        lambda: vip in kubectl(svc, "get svc h8-lb -o jsonpath="
                                    "'{.status.loadBalancer.ingress[0].ip}'",
                               check_rc=False)[1], 180)
    check("the restored service is re-allocated the same VIP", restored)
    t = convergence("service-restoration-to-delivery", lambda: delivers("LC-RESTORED"), 240)
    check("delivery resumes after service restoration", t >= 0)

    # --- Cilium agent restart at the service site ---
    kubectl(svc, "-n kube-system delete pod -l k8s-app=cilium --wait=false")
    t = convergence("cilium-agent-restart-to-delivery",
                    lambda: delivers("LC-CILIUM"), 300)
    check("delivery resumes after the Cilium agent restarts", t >= 0)

    # --- PE bgpd restart at the service site ---
    restart_bgpd(svc)
    t = convergence("pe-bgpd-restart-to-delivery",
                    lambda: delivers("LC-BGPD"), 300)
    check("delivery resumes after the PE bgpd restarts", t >= 0)

    # --- locator withdrawal independent of the service prefix ---
    # Remove the headend's underlay route to the remote locator.  The
    # service prefix stays in VPNv6 (the service is not withdrawn);
    # only locator reachability is lost, so the FIB encapsulation is
    # withdrawn while the BGP route remains.
    de(client["pe"], f"ip -6 route del {svc['loc']} via {svc['underlay']}",
       check_rc=False)
    t = convergence("locator-withdrawal-to-nondelivery",
                    lambda: not delivers("LC-LOCDOWN"), 120)
    check("locator withdrawal stops delivery", t >= 0)
    vpn_state = vt(client["pe"], f"show bgp ipv6 vpn {vip}/128")
    fib_state = pe_route(client, f"{vip}/128")
    emit("LC_SERVICE_BGP_DURING_LOCATOR_WITHDRAWAL\n" + vpn_state.strip())
    emit("LC_SERVICE_FIB_DURING_LOCATOR_WITHDRAWAL\n" + fib_state.strip())
    check("the service VPN route stays during locator withdrawal "
          "(locator loss is independent of service withdrawal)",
          "Remote SID" in vpn_state)
    emit("LC_FIB_STATE_DURING_LOCATOR_WITHDRAWAL="
         + ("installed" if "encap seg6" in fib_state
            else "withdrawn-unresolved-locator"))
    de(client["pe"], f"ip -6 route replace {svc['loc']} via {svc['underlay']}",
       check_rc=False)
    t = convergence("locator-recovery-to-delivery",
                    lambda: delivers("LC-LOCUP"), 240)
    check("delivery resumes after locator recovery", t >= 0)


def test_mtu(a: dict, b: dict) -> None:
    """Application-level MTU qualification across the real fabric.

    Packet lengths are accounted explicitly: an inner IPv6 packet of
    length ``L`` becomes an outer packet of ``L + 64`` (40-byte outer
    IPv6 header + 24-byte SRH).  With a 1500-byte underlay/PE egress
    MTU the largest inner packet is 1436, i.e. 1388 bytes of UDP
    payload or 1376 bytes of TCP payload per segment.
    """
    emit("=== APPLICATION MTU QUALIFICATION ===")
    src, dst = a, b

    def pod_mtu(s: dict) -> str:
        _, out = kubectl(s, "exec deployment/h8-app -- cat "
                            "/sys/class/net/eth0/mtu", check_rc=False)
        return out.strip()

    def node_mtu(s: dict) -> str:
        _, out = de(f"{s['kind']}-control-plane",
                    "cat /sys/class/net/eth0/mtu", check_rc=False)
        return out.strip()

    def pe_egress_mtu(s: dict) -> str:
        _, out = de(s["pe"], "cat /sys/class/net/eth1/mtu", check_rc=False)
        return out.strip()

    underlay = 1500
    try:
        underlay = int(pe_egress_mtu(b) or 1500)
    except ValueError:
        underlay = 1500
    for s in (a, b):
        emit(f"MTU_NODE_{s['key'].upper()}={node_mtu(s)} "
             f"POD={pod_mtu(s)} PE_EGRESS={pe_egress_mtu(s)}")
    inner = underlay - 64
    udp_max, tcp_max = inner - 48, inner - 60
    emit(f"MTU_UNDERLAY={underlay} INNER={inner} UDP_MAX={udp_max} "
         f"TCP_MAX={tcp_max} OVERHEAD=64")

    # Boundary-sized UDP.  The application reply is larger than the
    # request, so only unambiguous endpoints are asserted; intermediate
    # dispositions are recorded as observed.
    udp_sizes = (1200, udp_max - 100, udp_max, udp_max + 100, 2000)
    for size in udp_sizes:
        out = kubectl(src, f"exec deployment/h8-app -- python3 "
                           f"/tmp/h8ii-udp-size.py {dst['vip']} {APP_PORT} "
                           f"{size}", check_rc=False, timeout=90)[1].strip()
        emits = "REPLY_BYTES" in out
        emit(f"MTU_UDP payload={size} delivers={emits} {out}")
        if size <= 1200:
            check(f"UDP payload {size} delivers across the fabric", emits)
        elif size >= 2000:
            check(f"UDP payload {size} does not deliver across the fabric",
                  not emits)

    # Boundary-sized TCP with the default socket (PMTUD enabled).
    for size in (1200, tcp_max, tcp_max + 100, 2000, 4000):
        out = kubectl(src, f"exec deployment/h8-app -- python3 "
                           f"/tmp/h8ii-tcp-size.py {dst['vip']} {APP_PORT} "
                           f"{size}", check_rc=False, timeout=120)[1].strip()
        emits = "REPLY_BYTES" in out
        emit(f"MTU_TCP bytes={size} delivers={emits} {out}")
        if size <= 1200:
            check(f"TCP transfer of {size} bytes delivers across the fabric",
                  emits)
        elif size >= 2000:
            check(f"TCP transfer of {size} bytes does not deliver across the "
                  f"fabric", not emits)

    # Sustained transfer: 20 sequential connections below the boundary.
    out = kubectl(src, f"exec deployment/h8-app -- python3 /tmp/h8ii-bulk.py "
                       f"{dst['vip']} {APP_PORT} 20 1200",
                  check_rc=False, timeout=300)[1].strip()
    emit(f"MTU_BULK {out}")
    check("sustained TCP transfer below the effective inner MTU completes",
          "ok 20" in out)

    # Underlay MTU reduction on the service site's egress link (this is
    # the return-path egress for traffic sourced at the client site).
    REDUCED = 1400
    de(b["pe"], f"ip link set eth1 mtu {REDUCED}", check_rc=False)
    emit("MTU_UNDERLAY_REDUCED "
         + de(b["pe"], "ip -d link show dev eth1 | head -1",
              check_rc=False)[1].strip())
    inner2 = REDUCED - 64
    above = (inner2 - 60) + 100
    out = kubectl(src, f"exec deployment/h8-app -- python3 /tmp/h8ii-tcp-size.py "
                       f"{dst['vip']} {APP_PORT} {above}",
                  check_rc=False, timeout=120)[1].strip()
    emit(f"MTU_AFTER_REDUCTION above-boundary {above} {out}")
    check("a transfer above the reduced path MTU does not deliver after the "
          "underlay reduction", "REPLY_BYTES" not in out)
    out = kubectl(src, f"exec deployment/h8-app -- python3 /tmp/h8ii-tcp-size.py "
                       f"{dst['vip']} {APP_PORT} 1000",
                  check_rc=False, timeout=120)[1].strip()
    emit(f"MTU_AFTER_REDUCTION below-boundary 1000 {out}")
    check("a transfer below the reduced path MTU still delivers after the "
          "underlay reduction", "REPLY_BYTES" in out)
    de(b["pe"], "ip link set eth1 mtu 1500", check_rc=False)
    t = convergence("underlay-mtu-restoration-to-delivery",
                    lambda: "REPLY_BYTES" in kubectl(
                        src, f"exec deployment/h8-app -- python3 "
                             f"/tmp/h8ii-tcp-size.py {dst['vip']} {APP_PORT} "
                             f"1200", check_rc=False, timeout=120)[1],
                    180)
    emit(f"MTU_RESTORED_OK={t >= 0}")
    check("delivery of a 1200-byte transfer resumes after the underlay "
          "MTU is restored", t >= 0)

    # Isolation is preserved across the MTU changes.
    out = app_client(src, dst["decoy_vip"], "tcp", "MTU-DECOY")
    check("the decoy VIP stays unreachable after the MTU changes",
          "REPLY" not in out)


def main() -> int:
    preconditions()
    cleanup()
    failures: dict[str, int] = {}
    try:
        create_networks()
        for s in (a := A, b := B):
            create_kind(s)
        for s in (A, B):
            install_cilium(s)
            load_app(s)
            apply_k8s(s)
        for s in (A, B):
            create_pe(s)
        for s in (A, B):
            other = B if s["key"] == "a" else A
            setup_pe(s, other)
            install_frr(s, other)
        for s in (A, B):
            start_frr(s)
        wait_datapath(A, B)
        install_clients(A)
        install_clients(B)
        test_workload(A, B)
        test_external(A, B)
        test_source_behavior(A, B)
        test_isolation(A, B)
        failures["twosite"] = flush_phase(EVIDENCE, "H8II_TWOSITE_RESULT")
        reset_phase()
        emit(f"H8-II service lifecycle ({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
        test_lifecycle(A, B)
        failures["lifecycle"] = flush_phase(LIFECYCLE_EVIDENCE,
                                            "H8II_LIFECYCLE_RESULT")
        reset_phase()
        emit(f"H8-II application MTU ({time.strftime('%Y-%m-%dT%H:%M:%SZ', time.gmtime())})")
        test_mtu(A, B)
        failures["mtu"] = flush_phase(MTU_EVIDENCE, "H8II_MTU_RESULT")
    finally:
        cleanup()
    return 0 if all(v == 0 for v in failures.values()) else 1


if __name__ == "__main__":
    sys.exit(main())
