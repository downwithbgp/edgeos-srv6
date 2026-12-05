# SPDX-License-Identifier: GPL-2.0
import sys, time
sys.path.insert(0, 'scripts/h7')
import lab
lab.cleanup(); lab.prepare_segment(lab.BRIDGE_A)
r2 = lab.Container("h7r2").start(); r2.attach("eth0", lab.BRIDGE_A, "2001:db8:1::2/64")
r1 = lab.Container("h7r1c").start(); r1.attach("eth0", lab.BRIDGE_A, "2001:db8:1::1/64")
for r in (r1, r2):
    r.start_frr(bgpd=True)
r2.sh("sysctl -w net.ipv6.conf.all.forwarding=1 >/dev/null 2>&1")
r2.sh("ip -6 route replace 2001:db8:300::/48 dev lo")
r2.vtysh("configure terminal", "router bgp 65002", "bgp router-id 10.0.0.2",
         "no bgp ebgp-requires-policy", "no bgp default ipv4-unicast",
         "neighbor 2001:db8:1::1 remote-as 65001",
         "neighbor 2001:db8:1::1 timers 3 9",
         "address-family ipv6 unicast", "neighbor 2001:db8:1::1 activate",
         "network 2001:db8:300::/48", "exit-address-family", "end")
r1.vtysh("configure terminal", "router bgp 65001", "bgp router-id 10.0.0.1",
         "no bgp ebgp-requires-policy", "no bgp default ipv4-unicast",
         "neighbor 2001:db8:1::2 remote-as 65002",
         "neighbor 2001:db8:1::2 timers 3 9",
         "address-family ipv6 unicast", "neighbor 2001:db8:1::2 activate",
         "exit-address-family", "end")
for i in range(40):
    out = r1.sh("ip -6 route show 2001:db8:300::/48 2>/dev/null")
    if out.strip(): break
    time.sleep(1)
print("BEFORE:", out.strip() or "<none>")
# Persist the running configuration to a file, then restart bgpd from it.
r1.sh("vtysh -c 'write memory' >/dev/null 2>&1 || true")
r1.sh("ls -l /etc/frr/frr.conf 2>/dev/null; grep -c 'router bgp' /etc/frr/frr.conf 2>/dev/null")
r1.sh("kill $(cat /run/frr/bgpd.pid) 2>/dev/null; sleep 2; "
      "/usr/lib/frr/bgpd -d -i /run/frr/bgpd.pid -z /run/frr/zserv.api "
      "-u root -g root -f /etc/frr/frr.conf")
t0 = time.time(); out2 = ""
for i in range(90):
    out2 = r1.sh("ip -6 route show 2001:db8:300::/48 2>/dev/null")
    if out2.strip(): break
    time.sleep(1)
print(f"AFTER {time.time()-t0:.0f}s:", out2.strip() or "<none>")
print("SUMMARY:", r2.vtysh("show bgp ipv6 unicast summary"))
lab.cleanup()
