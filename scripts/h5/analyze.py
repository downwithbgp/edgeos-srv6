#!/usr/bin/env python3
# SPDX-License-Identifier: GPL-2.0
"""H5 measurement analyzer and publication-safe record generator.

Reads the private campaign summary produced by ``run-campaign.py`` and writes
the public measurement JSON/CSV and SVG performance curves.  No private
addresses or raw captures are copied into the public outputs.
"""
from __future__ import annotations

import argparse
import csv
import json
import math
import os
import statistics
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
REPO = HERE.parents[1]
H5_WORK = Path(os.environ.get(
    "H5_WORK", Path.home() / "edgeos-srv6-private" / "h5" / "run"))
PUBLIC_DIR = REPO / "manifests" / "h5"
PLOT_DIR = REPO / "docs" / "phase-h5" / "plots"


def _number(value):
    if isinstance(value, (int, float)) and math.isfinite(value):
        return value
    return None


def case_row(case: dict) -> dict:
    client = case.get("client") or {}
    server = case.get("server") or {}
    stats = case.get("stats") or {}
    resource = case.get("resource") or {}
    cpu = stats.get("cpu") or {}
    softirq = stats.get("softirq") or {}
    vxlan = stats.get("vxlan") or {}
    duration = case.get("duration") or server.get("seconds") or 0
    payload = _number(case.get("size"))
    proto = case.get("proto")
    path = case.get("path") or ""
    # `-l 64` is the UDP payload, not the IPv6 packet.  IPv6 + UDP is 48 bytes.
    ip_packet_bytes = (int(payload) + 48
                       if proto == "udp" and payload else None)
    sent_bps = _number(client.get("sent_mbps"))
    received_bps = _number(server.get("received_mbps"))
    sent_packets = _number(client.get("sent_packets"))
    received_packets = _number(server.get("received_packets"))
    offered_pps = _pps(sent_packets, client.get("sent_seconds"))
    delivered_pps = _pps(received_packets, server.get("seconds"))
    # CPU is sampled across the whole traffic window, including warm-up.
    cpu_window = duration + (case.get("warmup") or 0)
    cpu_seconds = None
    if cpu:
        cores = [v for k, v in cpu.items() if k != "all"]
        if cores:
            cpu_seconds = sum(
                (v.get("util_pct") or 0) / 100.0 * cpu_window
                for v in cores)
    cpu_received = (
        round(cpu_seconds * 1e6 / received_packets, 3)
        if cpu_seconds is not None and received_packets else None)
    cpu_offered = (
        round(cpu_seconds * 1e6 / sent_packets, 3)
        if cpu_seconds is not None and sent_packets else None)
    ip_throughput = None
    if received_bps is not None and payload and ip_packet_bytes:
        ip_throughput = round(
            received_bps / 1e6 * ip_packet_bytes / payload, 3)
    # Outer IPv6 40 + SRH 8 + 16 bytes per SID; excludes VXLAN/Ethernet.
    outer_encap_bytes = 0
    if path.startswith("srv6"):
        outer_encap_bytes = 80 if path == "srv6-end-x-multiseg" else 64
    encap_throughput = None
    if received_bps is not None and payload and ip_packet_bytes:
        encap_throughput = round(
            received_bps / 1e6 * (ip_packet_bytes + outer_encap_bytes)
            / payload, 3)
    return {
        "id": case.get("id"),
        "path": case.get("path"),
        "proto": proto,
        "payload_bytes": payload,
        "ip_packet_bytes": ip_packet_bytes,
        "outer_encap_bytes": outer_encap_bytes,
        "offered_mbps": case.get("rate_mbps"),
        "rep": case.get("rep"),
        "direction": case.get("direction"),
        "valid": case.get("valid"),
        "external_generator": case.get("external_generator"),
        # Legacy field names: the values are raw bit/s, not Mbit/s.
        "sent_mbps": sent_bps,
        "received_mbps": received_bps,
        "sent_bps": sent_bps,
        "received_bps": received_bps,
        "sent_goodput_mbps": (
            round(sent_bps / 1e6, 3) if sent_bps is not None else None),
        "received_goodput_mbps": (
            round(received_bps / 1e6, 3)
            if received_bps is not None else None),
        "ip_throughput_mbps": ip_throughput,
        "estimated_encap_throughput_mbps": encap_throughput,
        "sent_pps": offered_pps,
        "received_pps": delivered_pps,
        "offered_pps": offered_pps,
        "delivered_pps": delivered_pps,
        "lost_packets": _number(server.get("lost_packets")),
        "lost_pct": _number(server.get("lost_pct")),
        "jitter_ms": _number(server.get("jitter_ms")),
        "rtt_min_ms": _number(client.get("rtt_min_ms")),
        "rtt_avg_ms": _number(client.get("rtt_avg_ms")),
        "rtt_max_ms": _number(client.get("rtt_max_ms")),
        "rtt_mdev_ms": _number(client.get("rtt_mdev_ms")),
        "cpu_window_s": cpu_window if cpu_seconds is not None else None,
        "cpu_seconds": (round(cpu_seconds, 3)
                        if cpu_seconds is not None else None),
        "cpu_all_util_pct": _number((cpu.get("all") or {}).get("util_pct")),
        "cpu_softirq_pct": _number((cpu.get("all") or {}).get("softirq_pct")),
        "softirq_net_rx": _number(softirq.get("NET_RX_total")),
        "softirq_net_tx": _number(softirq.get("NET_TX_total")),
        "vxlan_rx_packets": _number(vxlan.get("rx_packets")),
        "vxlan_tx_packets": _number(vxlan.get("tx_packets")),
        "mem_available_kb": _number(
            (resource.get("after") or {}).get("mem_available_kb")),
        "shmem_kb": _number(
            (resource.get("after") or {}).get("shmem_kb")),
        "oom_kill_delta": _number(resource.get("oom_kill_delta")),
        "dmesg_fail_delta": _number(resource.get("dmesg_fail_delta")),
        "module_refs": _number(stats.get("module_refs")),
        "thermal": stats.get("thermal"),
        "cpu_us_per_received_packet": cpu_received,
        "cpu_us_per_offered_packet": cpu_offered,
        # Legacy alias: receive-normalized and inflated by loss.
        "cpu_us_per_packet": cpu_received,
        "notes": case.get("notes", ""),
    }


def _pps(packets, seconds):
    packets = _number(packets)
    seconds = _number(seconds)
    if packets is None or not seconds:
        return None
    return round(packets / seconds, 2)


def _median(values):
    values = [v for v in values if v is not None]
    return round(statistics.median(values), 3) if values else None


def aggregate(rows: list[dict]) -> dict:
    groups: dict[tuple, list[dict]] = {}
    for row in rows:
        if row["proto"] != "udp" or not row["valid"]:
            continue
        key = (row["path"], row["payload_bytes"], row["offered_mbps"])
        groups.setdefault(key, []).append(row)

    def values(items, key):
        return [r[key] for r in items if r.get(key) is not None]

    points = []
    for (path, size, rate), items in sorted(groups.items()):
        received = values(items, "received_mbps")
        goodput = values(items, "received_goodput_mbps")
        ip_tput = values(items, "ip_throughput_mbps")
        encap_tput = values(items, "estimated_encap_throughput_mbps")
        losses = values(items, "lost_pct")
        offered_pps = values(items, "offered_pps")
        delivered_pps = values(items, "delivered_pps")
        cpu_offered = values(items, "cpu_us_per_offered_packet")
        cpu_received = values(items, "cpu_us_per_received_packet")
        points.append({
            "path": path, "payload_bytes": size, "offered_mbps": rate,
            "reps": len(items),
            "received_mbps_median": _median(received),
            "received_mbps_min": min(received) if received else None,
            "received_mbps_max": max(received) if received else None,
            "received_goodput_mbps_median": _median(goodput),
            "ip_throughput_mbps_median": _median(ip_tput),
            "estimated_encap_throughput_mbps_median": _median(encap_tput),
            "offered_pps_median": _median(offered_pps),
            "delivered_pps_median": _median(delivered_pps),
            "loss_pct_median": _median(losses),
            "loss_pct_min": min(losses) if losses else None,
            "loss_pct_max": max(losses) if losses else None,
            "cpu_us_per_offered_packet_median": _median(cpu_offered),
            "cpu_us_per_received_packet_median": _median(cpu_received),
            "cpu_us_per_packet_median": _median(cpu_received),
        })
    sustainable = {}
    onset = {}
    for point in points:
        key = (point["path"], point["payload_bytes"])
        loss = point["loss_pct_median"]
        if loss is not None and loss > 1.0:
            onset.setdefault(key, point["offered_mbps"])
        elif loss is not None:
            sustainable[key] = point["offered_mbps"]
    return {
        "basis": "two 10 s repetitions per point; application payload "
                 "goodput; not a production guarantee",
        "production_guarantee": False,
        "points": points,
        "max_sustainable_mbps": [
            {"path": k[0], "payload_bytes": k[1], "offered_mbps": v}
            for k, v in sorted(sustainable.items())],
        "loss_onset_mbps": [
            {"path": k[0], "payload_bytes": k[1], "offered_mbps": v}
            for k, v in sorted(onset.items())],
    }


def sid_cost(rows: list[dict]) -> list[dict]:
    by_key = {}
    for row in rows:
        if row["proto"] != "udp" or not row["valid"]:
            continue
        by_key[(row["path"], row["payload_bytes"], row["offered_mbps"],
                row["rep"])] = row
    groups = {}
    for (path, size, rate, rep), row in by_key.items():
        if path != "srv6-end-dt6-sid1":
            continue
        multi = by_key.get(("srv6-end-x-multiseg", size, rate, rep))
        if multi:
            groups.setdefault((size, rate), []).append((row, multi))
    out = []
    for (size, rate), pairs in sorted(groups.items()):
        def med(index, key):
            return _median([p[index].get(key) for p in pairs])

        def delta(key):
            return _median([
                p[1].get(key) - p[0].get(key) for p in pairs
                if p[0].get(key) is not None and p[1].get(key) is not None
            ])

        one_off = med(0, "cpu_us_per_offered_packet")
        two_off = med(1, "cpu_us_per_offered_packet")
        one_rec = med(0, "cpu_us_per_received_packet")
        two_rec = med(1, "cpu_us_per_received_packet")
        out.append({
            "payload_bytes": size, "offered_mbps": rate,
            "reps": len(pairs),
            "one_sid_cpu_us_per_offered_packet": one_off,
            "two_sid_cpu_us_per_offered_packet": two_off,
            "incremental_cpu_us_per_offered_packet": delta(
                "cpu_us_per_offered_packet"),
            "one_sid_cpu_us_per_received_packet": one_rec,
            "two_sid_cpu_us_per_received_packet": two_rec,
            "incremental_cpu_us_per_received_packet": delta(
                "cpu_us_per_received_packet"),
            # Legacy keys: receive-normalized and therefore loss-biased.
            "one_sid_cpu_us_per_packet": one_rec,
            "two_sid_cpu_us_per_packet": two_rec,
            "incremental_cpu_us_per_packet": delta(
                "cpu_us_per_received_packet"),
            "one_sid_received_mbps": med(0, "received_mbps"),
            "two_sid_received_mbps": med(1, "received_mbps"),
            "basis": "case-level CPU samples; derived, not instruction-level; "
                     "offered-normalized values are less loss-biased",
        })
    return out


def svg_plot(series: list[tuple[str, list[tuple[float, float]]]],
             title: str, xlabel: str, ylabel: str,
             path: Path, width: int = 900, height: int = 520) -> None:
    left, right, top, bottom = 80, 40, 50, 70
    plot_w = width - left - right
    plot_h = height - top - bottom
    xs = [x for _, points in series for x, _ in points]
    ys = [y for _, points in series for _, y in points]
    if not xs or not ys:
        path.write_text("<svg xmlns='http://www.w3.org/2000/svg'/>\n",
                        encoding="utf-8")
        return
    xmin, xmax = min(xs), max(xs)
    ymin, ymax = min(0.0, min(ys)), max(ys)
    if xmax == xmin:
        xmax = xmin + 1
    if ymax == ymin:
        ymax = ymin + 1

    def sx(value):
        return left + (value - xmin) / (xmax - xmin) * plot_w

    def sy(value):
        return top + plot_h - (value - ymin) / (ymax - ymin) * plot_h

    colors = ("#1f77b4", "#d62728", "#2ca02c", "#9467bd", "#ff7f0e",
              "#17becf", "#8c564b")
    parts = [
        f"<svg xmlns='http://www.w3.org/2000/svg' width='{width}' "
        f"height='{height}' viewBox='0 0 {width} {height}'>",
        "<rect width='100%' height='100%' fill='white'/>",
        f"<text x='{width//2}' y='28' text-anchor='middle' "
        f"font-family='sans-serif' font-size='18'>{title}</text>",
        f"<line x1='{left}' y1='{top+plot_h}' x2='{left+plot_w}' "
        f"y2='{top+plot_h}' stroke='black'/>",
        f"<line x1='{left}' y1='{top}' x2='{left}' "
        f"y2='{top+plot_h}' stroke='black'/>",
    ]
    for i in range(6):
        value = ymin + (ymax - ymin) * i / 5
        y = sy(value)
        parts.append(
            f"<line x1='{left}' y1='{y:.1f}' x2='{left+plot_w}' "
            f"y2='{y:.1f}' stroke='#dddddd'/>")
        parts.append(
            f"<text x='{left-10}' y='{y+4:.1f}' text-anchor='end' "
            f"font-family='sans-serif' font-size='12'>{value:.1f}</text>")
    for i, (label, points) in enumerate(series):
        color = colors[i % len(colors)]
        coords = " ".join(f"{sx(x):.1f},{sy(y):.1f}" for x, y in points)
        parts.append(
            f"<polyline points='{coords}' fill='none' stroke='{color}' "
            "stroke-width='2'/>")
        for x, y in points:
            parts.append(
                f"<circle cx='{sx(x):.1f}' cy='{sy(y):.1f}' r='3' "
                f"fill='{color}'/>")
        ly = top + 18 + i * 18
        parts.append(
            f"<line x1='{left+plot_w-210}' y1='{ly}' "
            f"x2='{left+plot_w-190}' y2='{ly}' stroke='{color}' "
            "stroke-width='3'/>")
        parts.append(
            f"<text x='{left+plot_w-185}' y='{ly+4}' "
            f"font-family='sans-serif' font-size='12'>{label}</text>")
    parts.append(
        f"<text x='{left+plot_w/2}' y='{height-18}' text-anchor='middle' "
        f"font-family='sans-serif' font-size='14'>{xlabel}</text>")
    parts.append(
        f"<text x='20' y='{top+plot_h/2}' text-anchor='middle' "
        f"transform='rotate(-90 20 {top+plot_h/2})' "
        f"font-family='sans-serif' font-size='14'>{ylabel}</text>")
    parts.append("</svg>")
    path.write_text("\n".join(parts) + "\n", encoding="utf-8")


def make_plots(points: list[dict], rows: list[dict]) -> None:
    PLOT_DIR.mkdir(parents=True, exist_ok=True)
    paths = ("ipv6-vxlan", "srv6-end-dt6-sid1", "srv6-end-x-multiseg")
    for size in (64, 512, 1280):
        series = []
        for path in paths:
            pts = [(p["offered_mbps"], p["received_goodput_mbps_median"])
                   for p in points
                   if p["path"] == path and p["payload_bytes"] == size
                   and p["received_goodput_mbps_median"] is not None]
            if pts:
                series.append((path, pts))
        if series:
            svg_plot(series, f"Received application goodput vs offered "
                     f"payload goodput ({size}-byte payload)",
                     "Offered payload goodput (Mbit/s)",
                     "Received payload goodput (Mbit/s)",
                     PLOT_DIR / f"throughput-vs-offered-{size}.svg")
    series = []
    for path in paths:
        pts = [(p["offered_mbps"], p["loss_pct_median"]) for p in points
               if p["path"] == path and p["payload_bytes"] == 512
               and p["loss_pct_median"] is not None]
        if pts:
            series.append((path, pts))
    if series:
        svg_plot(series, "UDP application loss vs offered payload goodput "
                 "(512-byte payload)", "Offered payload goodput (Mbit/s)",
                 "Loss (%)", PLOT_DIR / "loss-vs-offered-512.svg")
    series = []
    for path in paths:
        pts = [(p["received_goodput_mbps_median"],
                p["cpu_us_per_received_packet_median"])
               for p in points
               if p["path"] == path and p["payload_bytes"] == 512
               and p["received_goodput_mbps_median"] is not None
               and p["cpu_us_per_received_packet_median"] is not None]
        if pts:
            series.append((path, pts))
    if series:
        svg_plot(series, "CPU cost vs received goodput (512-byte payload; "
                 "receive-normalized, derived)",
                 "Received payload goodput (Mbit/s)",
                 "CPU us per delivered packet",
                 PLOT_DIR / "cpu-vs-throughput-512.svg")
    series = []
    for path in paths:
        pts = [(p["offered_mbps"], p["cpu_us_per_offered_packet_median"])
               for p in points
               if p["path"] == path and p["payload_bytes"] == 512
               and p["cpu_us_per_offered_packet_median"] is not None]
        if pts:
            series.append((path, pts))
    if series:
        svg_plot(series, "CPU cost vs offered load (512-byte payload; "
                 "offered-normalized, derived)",
                 "Offered payload goodput (Mbit/s)",
                 "CPU us per offered packet",
                 PLOT_DIR / "cpu-offered-vs-offered-512.svg")


def write_csv(rows: list[dict], path: Path) -> None:
    fields = list(rows[0].keys()) if rows else [
        "id", "path", "proto", "payload_bytes", "ip_packet_bytes",
        "outer_encap_bytes", "offered_mbps", "rep", "direction", "valid",
        "external_generator", "sent_mbps", "received_mbps", "sent_bps",
        "received_bps", "sent_goodput_mbps", "received_goodput_mbps",
        "ip_throughput_mbps", "estimated_encap_throughput_mbps",
        "sent_pps", "received_pps", "offered_pps", "delivered_pps",
        "lost_packets", "lost_pct", "jitter_ms", "rtt_min_ms", "rtt_avg_ms",
        "rtt_max_ms", "rtt_mdev_ms", "cpu_window_s", "cpu_seconds",
        "cpu_all_util_pct", "cpu_softirq_pct", "softirq_net_rx",
        "softirq_net_tx", "vxlan_rx_packets", "vxlan_tx_packets",
        "mem_available_kb", "shmem_kb", "oom_kill_delta",
        "dmesg_fail_delta", "module_refs", "thermal",
        "cpu_us_per_received_packet", "cpu_us_per_offered_packet",
        "cpu_us_per_packet", "notes",
    ]
    with path.open("w", encoding="utf-8", newline="") as fh:
        writer = csv.DictWriter(fh, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def write_results_md(public: dict, path: Path) -> None:
    agg = public["aggregates"]
    lines = [
        "# H5 — physical performance results",
        "",
        ("Status: **MEASURED — PARTIAL CAMPAIGN.** The baseline, SID1 and "
         "multi-segment SRv6 measurements were collected; the campaign "
         "stopped on the management-plane watchdog at the approved SRv6 "
         "multi-segment 50 Mbit/s exposure while the independent production "
         "observer stayed up. The remaining SRv6 paths and higher-rate SRv6 "
         "points are not executed under the safety envelope."
         if public.get("campaign_outcome", "").startswith("aborted")
         else "Status: **MEASURED — publication-safe summary generated "
              "from the private campaign evidence.**"),
        "",
        "## Campaign",
        "",
        f"- Baseline HEAD: `{public['baseline_head']}`",
        f"- Candidate: `{public['candidate']['sha256']}` "
        f"({public['candidate']['size']} bytes)",
        f"- Cases recorded: {len(public['cases'])} "
        f"({sum(1 for c in public['cases'] if c['valid'])} valid; "
        f"{len(public.get('skipped_cases', []))} skipped by the safety cap)",
        f"- Campaign: time-bounded, "
        f"{public['campaign']['duration_minutes']} min, "
        f"{public['campaign']['restoration_reserve_minutes']} min "
        "restoration reserve",
        f"- Attempt: {public.get('attempt')}; "
        f"{public['campaign']['physical_setup_cycles']} physical setup "
        f"cycles, {public['campaign']['module_insertion_cycles']} module "
        f"insertions, {public['campaign']['performance_exposure_s']} s "
        "measured exposure",
        f"- Outcome: {public.get('campaign_outcome', 'measured')}",
        "",
        "## Measurement definitions",
        "",
        "- `payload_bytes` is the iperf3 UDP block size (`-l`), not the IPv6 "
        "packet size. IPv6 + UDP adds 48 bytes; `ip_packet_bytes` is the "
        "inner IPv6 packet size.",
        "- `sent_mbps` and `received_mbps` in the JSON/CSV are raw bit/s "
        "despite the legacy name. `sent_bps`/`received_bps` are explicit "
        "aliases; `sent_goodput_mbps`/`received_goodput_mbps` are the same "
        "application payload goodput in Mbit/s. These are **not** IP-layer "
        "throughput or line rate.",
        "- `ip_throughput_mbps` = received payload goodput x inner IPv6 "
        "packet size / payload. `estimated_encap_throughput_mbps` adds the "
        "outer IPv6 + SRH bytes only (64 for one SID, 80 for two) and "
        "excludes VXLAN/Ethernet. Both are estimates, not packet captures.",
        "- `offered_pps` and `delivered_pps` are distinct. `sent_pps` and "
        "`received_pps` are compatibility aliases. Delivered PPS is not the "
        "offered load.",
        "- `cpu_us_per_received_packet` = CPU core-seconds / delivered "
        "packets; `cpu_us_per_offered_packet` = CPU core-seconds / offered "
        "packets. The CPU window includes warm-up and the sample covers all "
        "ER-X forwarding, firewall, VXLAN and endpoint work. Both are "
        "derived case-level statistics; the receive-normalized value "
        "inflates under loss and is **not** an intrinsic SID cost.",
        "- Only two 10 s repetitions exist per point. Medians/min/max are "
        "shown; no safe sustained production throughput is established.",
        "",
        "## Highest tested offered load with median loss <= 1%",
        "",
        "Two repetitions per point; this is not a production guarantee.",
        "",
        "| Path | Payload | Offered | Received goodput | IPv6 throughput | "
        "+SRv6 outer (est.) |",
        "|---|---:|---:|---:|---:|---:|",
    ]
    point_by_key = {(p["path"], p["payload_bytes"], p["offered_mbps"]): p
                    for p in agg["points"]}

    def fmt(value):
        return "n/a" if value is None else f"{value:.3f}"

    for item in agg["max_sustainable_mbps"]:
        p = point_by_key.get(
            (item["path"], item["payload_bytes"], item["offered_mbps"]), {})
        lines.append(
            f"| {item['path']} | {item['payload_bytes']} | "
            f"{item['offered_mbps']} | "
            f"{fmt(p.get('received_goodput_mbps_median'))} | "
            f"{fmt(p.get('ip_throughput_mbps_median'))} | "
            f"{fmt(p.get('estimated_encap_throughput_mbps_median'))} |")
    lines += [
        "",
        "## First tested point with median loss > 1%",
        "",
        "Two repetitions per point; loss variability is shown in the "
        "machine-readable records.",
        "",
        "| Path | Payload | Offered | Received goodput | IPv6 throughput | "
        "+SRv6 outer (est.) | Loss median | Loss max |",
        "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in agg["loss_onset_mbps"]:
        p = point_by_key.get(
            (item["path"], item["payload_bytes"], item["offered_mbps"]), {})
        lines.append(
            f"| {item['path']} | {item['payload_bytes']} | "
            f"{item['offered_mbps']} | "
            f"{fmt(p.get('received_goodput_mbps_median'))} | "
            f"{fmt(p.get('ip_throughput_mbps_median'))} | "
            f"{fmt(p.get('estimated_encap_throughput_mbps_median'))} | "
            f"{fmt(p.get('loss_pct_median'))} | "
            f"{fmt(p.get('loss_pct_max'))} |")
    lines += [
        "",
        "## Two-segment SID cost (derived, not intrinsic)",
        "",
        "The offered-normalized columns divide the case-level CPU sample by "
        "the offered packets and are less loss-biased. The receive-normalized "
        "legacy columns divide by delivered packets and inflate under loss. "
        "Both include the endpoint, firewall and VXLAN work; neither is an "
        "instruction-level SID measurement.",
        "",
        "| Payload | Offered | One-SID offered-norm | Two-SID offered-norm | "
        "Delta | One-SID recv-norm | Two-SID recv-norm | Delta |",
        "|---:|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for item in public["sid_cost"]:
        lines.append(
            f"| {item['payload_bytes']} | {item['offered_mbps']} | "
            f"{fmt(item.get('one_sid_cpu_us_per_offered_packet'))} | "
            f"{fmt(item.get('two_sid_cpu_us_per_offered_packet'))} | "
            f"{fmt(item.get('incremental_cpu_us_per_offered_packet'))} | "
            f"{fmt(item.get('one_sid_cpu_us_per_received_packet'))} | "
            f"{fmt(item.get('two_sid_cpu_us_per_received_packet'))} | "
            f"{fmt(item.get('incremental_cpu_us_per_received_packet'))} |")
    lines += [
        "",
        "## Operational findings",
        "",
        "- **Attempt 7 production impact.** The independent observer recorded "
        "`router=up internet=down` for about 10 s at 64 B/100 Mbit/s. This is "
        "a production-impact finding, not a throughput result. The owner then "
        "approved the reduced safety matrix.",
        "- **Attempt 10 management-plane stop.** Three management SSH probes "
        "failed at SRv6 multi-segment 512 B/50 Mbit/s; the independent "
        "production observer stayed up. This is a management-plane "
        "responsiveness finding, not a data-plane outage. The watchdog was "
        "not weakened.",
        "- **Generator limits.** The client is not a calibrated traffic "
        "appliance. The attempt-7 64 B/50 and 64 B/100 cases offered only "
        "about 22 and 20 Mbit/s; those points are generator-limited and are "
        "preserved as campaign records, not valid 50/100 Mbit/s offered "
        "points. The reduced matrix skipped 64 B above 10 Mbit/s.",
        "",
        "## Not measured",
        "",
        "- HWNAT coexistence: **NOT_TESTED**; no diagnostic interface and no "
        "authorized global mutation. No hardware-offload claim.",
        "- SRv6 End.DT6 SID3, ER-X-local encapsulation, reverse, optional End "
        "and SRv6 TCP/latency: **NOT EXECUTED** under the safety envelope.",
        "- Thermal sensors: **UNAVAILABLE**.",
        "- No VRF, compressed SID, End.DT46 or general standards-compliance "
        "claim. The stock-core validator residual remains unwaived.",
        "",
        "## Hardware offload",
        "",
        f"- `{public['hwnat']['status']}`: {public['hwnat']['reason']}",
        "",
        "## Limitations",
        "",
    ]
    for limitation in public["limitations"]:
        lines.append(f"- {limitation}")
    lines += [
        "",
        "See [`analysis-closure.md`](analysis-closure.md) for the detailed "
        "H5 closure: packet-size model, offered/received PPS, goodput and "
        "IP/encapsulation throughput, loss repeatability, SID-cost "
        "derivation, generator limits and operational findings.",
        "",
        "Plots: [`plots/`](plots/). Machine-readable records: "
        "[`../../manifests/h5/measurements.json`]"
        "(../../manifests/h5/measurements.json) and "
        "[`../../manifests/h5/measurements.csv`]"
        "(../../manifests/h5/measurements.csv).",
        "",
    ]
    path.write_text("\n".join(lines), encoding="utf-8")


def analyze(work: Path) -> dict:
    summary_path = work / "campaign.json"
    if not summary_path.is_file():
        raise SystemExit(f"missing private campaign summary: {summary_path}")
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    rows = [case_row(c) for c in summary.get("cases", [])]
    points = aggregate(rows)
    public = {
        "schema_version": "1.0",
        "phase": "H5",
        "baseline_head": "91452a76fe1d6201bc7d88b9455417bc40d8097c",
        "candidate": {
            "sha256": "25488f456a27291ac247c9666daa0cecb92936fc1c3f4f18d16320294434da32",
            "size": 19452,
        },
        "campaign": {
            key: value for key, value in summary.get("plan", {}).items()
            if key != "lock"
        },
        "attempt": summary.get("attempt"),
        "campaign_outcome": (
            f"aborted: {summary.get('stop_reason')}"
            if summary.get("aborted") else "completed"),
        "skipped_cases": summary.get("skipped", []),
        "cases": rows,
        "aggregates": points,
        "sid_cost": sid_cost(rows),
        "hwnat": {
            "status": "NOT_TESTED",
            "reason": "read-only discovery found no HWNAT/hw_nat/mtk module "
                      "or diagnostic /proc interface, and no ethtool; "
                      "isolating software vs hardware forwarding would "
                      "require an unauthorized global mutation",
        },
        "limitations": [
            "All measurements traverse the existing VXLAN/macvlan transport; "
            "absolute values are transport-constrained, not native SRv6 "
            "forwarding capacity.",
            "The ER-X-local encapsulation case includes traffic-generator "
            "overhead; external-generator cases are identified in the data.",
            "iperf3 server/client overhead is included; latency percentiles "
            "are not supported by the available echo service.",
            "HWNAT coexistence is NOT_TESTED; no acceleration is assumed.",
            "Thermal sensors are unavailable on this EdgeOS image.",
            "The optional End-action case is recorded as NOT_QUALIFIED if "
            "the current topology cannot establish it.",
            "The campaign stopped when the ER-X management SSH probe was "
            "starved by SRv6 multi-segment 512-byte/50 Mbit/s traffic; the "
            "independent production observer remained up (no router or "
            "internet outage). The remaining SRv6 paths and higher-rate "
            "SRv6 points were not executed under the safety envelope.",
            "The reduced matrix caps 64 B at 10, 512 B at 50 and 1280 B at "
            "100 Mbit/s with a 20k pps backstop and a 50 Mbit/s TCP limit.",
            "Values are application payload goodput. IPv6-packet and "
            "estimated encapsulation throughput are derived, not captured "
            "wire rates; VXLAN/Ethernet overhead is excluded.",
            "CPU per packet is a derived case-level statistic. Receive-"
            "normalized values inflate under loss; offered-normalized values "
            "are less loss-biased but still include endpoint, firewall and "
            "VXLAN work, so neither is an intrinsic SID instruction cost.",
            "Only two 10 s repetitions exist per point; the medians and "
            "ranges are not a safe sustained production throughput claim.",
            "The unexecuted SRv6 paths are End.DT6 SID3, ER-X-local "
            "encapsulation, reverse, optional End and SRv6 TCP/latency.",
        ],
    }
    PUBLIC_DIR.mkdir(parents=True, exist_ok=True)
    (PUBLIC_DIR / "measurements.json").write_text(
        json.dumps(public, indent=2) + "\n", encoding="utf-8")
    write_csv(rows, PUBLIC_DIR / "measurements.csv")
    make_plots(points["points"], rows)
    (REPO / "docs" / "phase-h5").mkdir(parents=True, exist_ok=True)
    write_results_md(public, REPO / "docs" / "phase-h5" / "results.md")
    return public


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--work", default=str(H5_WORK))
    args = parser.parse_args()
    public = analyze(Path(args.work))
    print(f"H5_ANALYZE_PASS cases={len(public['cases'])} "
          f"points={len(public['aggregates']['points'])}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
