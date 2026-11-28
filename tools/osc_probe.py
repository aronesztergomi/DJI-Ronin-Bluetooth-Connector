#!/usr/bin/env python3
"""Check what the app does with OSC input: which axis each address drives, and
how many BLE writes a burst of input costs.

Both questions need to be answered at the point commands cross into Rust, not
at the point they arrive, because the two have been out of step before: an
earlier revision mapped pan onto pitch, and another sent one write per input
event instead of resampling on the 10 Hz timer. Neither is visible from the
OSC log alone, which records only what was received.

So the app has to be built with one extra line in GimbalController.send():

    private func send(_ s: (yaw: Int16, roll: Int16, pitch: Int16), handle h: GimbalHandle,
                      reportErrors: Bool, source: String, diagnosticLogURL: URL) {
        let (yaw, roll, pitch) = s

+       log("AXISTEST send source=\\(source) yaw=\\(yaw) roll=\\(roll) pitch=\\(pitch)")
        queue.async {

It is deliberately not in the shipping build: it writes a line per command at
10 Hz for as long as the gimbal is moving.

Then, with the gimbal connected and OSC enabled on port 8000 with both limits
at 1.0:

    cd app && ./bundle.sh && open "Ronin Studio.app"
    python3 tools/osc_probe.py

Expected output:

    == axis mapping
      /pan   +1.0 -> 11 writes, source=osc, (700, 0, 0)     axis: yaw
      /pan   -1.0 -> 11 writes, source=osc, (-700, 0, 0)    axis: yaw
      /tilt  +1.0 -> 11 writes, source=osc, (0, 0, 700)     axis: pitch
      /tilt  -1.0 -> 10 writes, source=osc, (0, 0, -700)    axis: pitch

    == writes per burst
        4 datagrams in 0.41s ( 10 Hz) ->  10 writes   (10 Hz timer alone: ~10)
       40 datagrams in 0.49s (100 Hz) ->  11 writes   (10 Hz timer alone: ~11)
       50 datagrams in 0.49s (125 Hz) ->  11 writes   (10 Hz timer alone: ~11)

The second section is the one worth re-reading. The write count must stay flat
as the input rate rises: commands express a rate and are resent on a timer, so
a 125 Hz stream should cost no more than a 10 Hz one. A count that tracks the
input rate means something is sending per event, and because the serial queue
blocks on each write it will drain slower than it fills — which looks like lag
and overshoot rather than like a bug.

Each burst is short enough to lapse inside the 0.6s remote-motion watchdog, so
the gimbal moves for a fraction of a second at a time and stops on its own.

If an axis reports no writes at all, check whether the gimbal was connected
yet: `setRemotePanTilt` discards commands while there is no handle, which the
OSC log records as `gimbalConnected=false`.
"""

import argparse
import pathlib
import re
import socket
import struct
import time

LOG = pathlib.Path.home() / "Library/Logs/RoninStudio.log"
SEND = re.compile(r"AXISTEST send source=(\w+) yaw=(-?\d+) roll=(-?\d+) pitch=(-?\d+)")


def encode(address, *args):
    """One OSC message: address, type tags, then the arguments, each padded to
    a four-byte boundary."""
    pad = lambda b: b + b"\0" * (4 - len(b) % 4)
    out = pad(address.encode() + b"\0") + pad(("," + "f" * len(args)).encode() + b"\0")
    for a in args:
        out += struct.pack(">f", a)
    return out


def burst(sock, host, port, message, count, hz):
    start = time.monotonic()
    for _ in range(count):
        sock.sendto(message, (host, port))
        time.sleep(1 / hz)
    return time.monotonic() - start


def sends_since(mark):
    """The commands the app sent since `mark`, as (source, yaw, roll, pitch)."""
    text = LOG.read_text(errors="replace")[mark:]
    return [
        (m.group(1),) + tuple(int(g) for g in m.groups()[1:])
        for m in (SEND.search(line) for line in text.splitlines())
        if m
    ]


def mark():
    return len(LOG.read_text(errors="replace")) if LOG.exists() else 0


def axis_mapping(sock, host, port):
    print("== axis mapping")
    for address, value in (("/pan", 1.0), ("/pan", -1.0), ("/tilt", 1.0), ("/tilt", -1.0)):
        at = mark()
        burst(sock, host, port, encode(address, value), 8, 20)
        time.sleep(1.0)
        sent = sends_since(at)
        if not sent:
            print(f"  {address:6} {value:+.1f} -> no writes "
                  "(app not running, OSC off, or gimbal not connected)")
            continue
        speeds = sorted({s[1:] for s in sent})
        sources = sorted({s[0] for s in sent})
        driven = sorted({
            name for yaw, roll, pitch in speeds
            for name, v in (("yaw", yaw), ("roll", roll), ("pitch", pitch)) if v
        })
        print(f"  {address:6} {value:+.1f} -> {len(sent):2d} writes, "
              f"source={','.join(sources)}, {speeds}  axis: {', '.join(driven) or 'none'}")
        time.sleep(1.0)


def write_rate(sock, host, port):
    print("\n== writes per burst")
    message = encode("/pan", 0.25)
    for count, hz in ((4, 10), (40, 100), (50, 125)):
        at = mark()
        elapsed = burst(sock, host, port, message, count, hz)
        time.sleep(1.2)
        sent = len(sends_since(at))
        # The timer runs from the first datagram until the watchdog lapses 0.6s
        # after the last one.
        expected = round((elapsed + 0.6) * 10)
        print(f"  {count:3d} datagrams in {elapsed:.2f}s ({hz:3d} Hz) -> {sent:3d} writes"
              f"   (10 Hz timer alone: ~{expected})")
        time.sleep(1.5)


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--host", default="127.0.0.1")
    ap.add_argument("--port", type=int, default=8000)
    ap.add_argument("--section", choices=("axis", "rate", "both"), default="both")
    args = ap.parse_args()

    if not LOG.exists():
        raise SystemExit(f"no log at {LOG} — start the app first")

    sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    if args.section in ("axis", "both"):
        axis_mapping(sock, args.host, args.port)
    if args.section in ("rate", "both"):
        write_rate(sock, args.host, args.port)


if __name__ == "__main__":
    main()
