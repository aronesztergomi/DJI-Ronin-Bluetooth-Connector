# OSC control bridge

## Setup

Enable the OSC listener in Preferences. It is an independent UDP service, disabled by default with a port of `8000`. Configure its port and diagnostics logging. The listener binds to loopback by default; enable **Allow connections from remote hosts** only when remote control is needed, preferably with a VPN or tunnel. OSC has no authentication, so do not expose it directly to untrusted networks.

OSC diagnostics are written to `~/Library/Logs/RoninStudio-OSC.log`. The general application session log remains `~/Library/Logs/RoninStudio.log`.

## Message format

Send OSC messages with these exact addresses and arguments:

| Address | Arguments | Effect |
|---|---|---|
| `/pan` | one float32, float64, or int32 | Set pan; tilt is zero for this command |
| `/tilt` | one float32, float64, or int32 | Set tilt; pan is zero for this command |
| `/panTilt` | two float32, float64, or int32 arguments | Set pan and tilt together |

Each input is clamped to `[-1.00, 1.00]` and rounded to two decimal places. Positive pan is right and positive tilt is up. To continuously move, resend at roughly 10 Hz. Remote motion stops automatically after 600 ms without an update. A message received while no gimbal is connected is ignored and recorded in the OSC diagnostic log if logging is enabled.

The global maximum pan and tilt command strengths in Preferences apply to OSC. They limit speed command magnitude, not physical gimbal angle or travel. OSC does not authenticate messages; remote OSC should be carried over a trusted VPN or tunnel.

## Example

Send `/panTilt` with two float32 arguments `0.50` and `-0.25` to move right and down. To stop explicitly, send `/panTilt` with `0.00, 0.00`. Sending a single-axis message also sets the other axis to zero.

OSC datagrams are parsed as single OSC messages; OSC bundles and wildcard address patterns are not supported. The bridge tracks at most 32 active UDP endpoint connections and closes an idle connection after 2 seconds.

## Verifying

`util/osc_probe.py` drives the bridge from loopback and reports, for each address, which gimbal axis it ended up driving and how many BLE writes the burst cost. Both readings are taken at the point commands cross into Rust, which the OSC diagnostic log cannot show: that log records what arrived, not what was sent.

The write count is the reading to re-check after changing the resend timer. Speed commands express a rate and are resent, so the count must stay flat as the input rate rises — a 125 Hz stream should cost no more than a 10 Hz one. A count that follows the input rate means something is sending per event, and because writes go out on one serial queue that blocks on each of them, the queue then drains slower than it fills. That presents as lag and overshoot rather than as an obvious fault, so it is worth a number.

The probe needs one extra log line in `GimbalController.send()`, given as a diff in its docstring. It is not in the shipping build: it writes a line per command at 10 Hz for as long as the gimbal is moving.

`util/test-osc.sh` is the companion for the other job: a short `oscsend` sequence to watch the gimbal respond by eye, with nothing to build and nothing to read afterwards.
