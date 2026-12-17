"""Link-health monitor simulation for OVERCLOCK 2027, Defence PS-02.

Two nodes (ESP32 and NodeMCU over ESP-NOW, 2.4 GHz) swap a heartbeat every 0.5 s. The radio is a
log-distance path-loss model with shadowing and fast fading; the monitor runs the same state machine
the firmware will run. Three scenarios from the problem statement: gradual degradation as the team
walks apart, sudden loss behind an obstacle, and intermittent interference.

Run: python3 linksim.py   (writes linksim.png and linksim.json next to this file)
"""
import json
import os

import matplotlib
import numpy as np

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402

HERE = os.path.dirname(os.path.abspath(__file__))
RNG = np.random.default_rng(7)

HB = 0.5            # heartbeat period, s
P_TX = 8.0          # dBm, ESP32 default-ish transmit power
PL0, D0 = 40.0, 1.0  # path loss at 1 m, 2.4 GHz
N_EXP = 3.0         # path-loss exponent, outdoor with clutter
SHADOW = 4.0        # dB, slow shadowing (log-normal)
SENS = -92.0        # dBm, where half the frames get through
WIN = 10            # heartbeats in the moving window (5 s)
LOST_AFTER = 6      # missed heartbeats in a row = 3 s of silence


def received(dist, extra_loss, interference):
    shadow = RNG.normal(0, SHADOW)
    fading = 10 * np.log10(RNG.exponential(1.0))   # Rayleigh power
    rssi = P_TX - (PL0 + 10 * N_EXP * np.log10(max(dist, D0) / D0)) - extra_loss + shadow + fading
    margin = rssi - SENS - interference
    ok = RNG.random() < 1 / (1 + np.exp(-margin / 2.0))
    rtt = 6 + RNG.exponential(3) + (0 if margin > 8 else RNG.exponential(25))   # ms, retries near the edge
    return rssi, ok, rtt


class Monitor:
    """healthy / degraded / lost with hysteresis, as in the firmware."""

    def __init__(self):
        self.state, self.hist, self.missed, self.rssi = "healthy", [], 0, []

    def step(self, ok, rssi):
        self.hist = (self.hist + [ok])[-WIN:]
        self.missed = 0 if ok else self.missed + 1
        if ok:
            self.rssi = (self.rssi + [rssi])[-WIN:]
        pdr = sum(self.hist) / len(self.hist)
        avg = np.mean(self.rssi) if self.rssi else -120
        if self.missed >= LOST_AFTER:
            self.state = "lost"
        elif self.state == "healthy" and (pdr < 0.8 or avg < -84):
            self.state = "degraded"
        elif self.state in ("degraded", "lost") and pdr >= 0.9 and avg >= -80:
            self.state = "healthy"
        elif self.state == "lost" and ok:
            self.state = "degraded"
        return pdr, avg


def naive(rssi, ok):
    """What a signal-bars alarm does: one threshold on the last reading."""
    return "alarm" if (not ok or rssi < -84) else "fine"


def scenario(name, seconds, dist, extra, interf):
    t = np.arange(0, seconds, HB)
    mon, rows = Monitor(), []
    for ti in t:
        rssi, ok, rtt = received(dist(ti), extra(ti), interf(ti))
        pdr, avg = mon.step(ok, rssi)
        rows.append((ti, rssi if ok else np.nan, pdr, avg, mon.state, naive(rssi, ok), rtt if ok else np.nan))
    return name, rows


SCEN = [
    scenario("Gradual: teams walk apart, 5 m to 260 m", 180,
             lambda t: 5 + t * 1.42, lambda t: 0, lambda t: 0),
    scenario("Sudden: link blocked behind a wall at 60 s", 120,
             lambda t: 15, lambda t: 0 if t < 60 or t > 95 else 38, lambda t: 0),
    scenario("Intermittent: interference bursts", 120,
             lambda t: 20, lambda t: 0, lambda t: 32 if 20 <= t % 30 < 26 else 0),
]

COL = {"healthy": "#1E8E3E", "degraded": "#E8A317", "lost": "#C5221F"}
fig, axes = plt.subplots(3, 1, figsize=(11, 7.2), dpi=170, sharex=False)
summary = {}
for ax, (name, rows) in zip(axes, SCEN):
    t = np.array([r[0] for r in rows])
    ax.plot(t, [r[1] for r in rows], ".", ms=2.5, color="#9AA0A6", label="RSSI per heartbeat (dBm)")
    ax.plot(t, [r[3] for r in rows], color="#12172B", lw=1.4, label="RSSI, 5 s average")
    ax.set_ylim(-112, -30)
    ax.set_ylabel("dBm", fontsize=8)
    ax2 = ax.twinx()
    ax2.plot(t, [r[2] * 100 for r in rows], color="#1A73E8", lw=1.2, label="Packet delivery, 5 s (%)")
    ax2.set_ylim(-5, 105)
    ax2.set_ylabel("%", fontsize=8)
    states = [r[4] for r in rows]
    for i in range(len(t)):
        ax.axvspan(t[i], t[i] + HB, ymin=0, ymax=0.06, color=COL[states[i]], lw=0)
    ax.set_title(name, fontsize=9.5, loc="left")
    ax.tick_params(labelsize=7.5)
    ax2.tick_params(labelsize=7.5)
    flips = sum(1 for a, b in zip(states, states[1:]) if a != b)
    naive_flips = sum(1 for a, b in zip([r[5] for r in rows], [r[5] for r in rows][1:]) if a != b)
    first = {s: next((round(r[0], 1) for r in rows if r[4] == s), None) for s in ("degraded", "lost")}
    summary[name] = {"state_changes": flips, "single_threshold_alarm_changes": naive_flips,
                     "first_degraded_s": first["degraded"], "first_lost_s": first["lost"]}
axes[0].legend(loc="upper right", fontsize=7, frameon=False)
axes[0].plot([], [], color="#1A73E8", lw=1.2, label="Packet delivery, 5 s (%), right axis")
axes[0].legend(loc="upper right", fontsize=7, frameon=False)
axes[-1].set_xlabel("time (s); bottom strip: monitor state, green healthy, amber degraded, red lost", fontsize=8)
fig.tight_layout()
fig.savefig(os.path.join(HERE, "linksim.png"))
json.dump(summary, open(os.path.join(HERE, "linksim.json"), "w"), indent=1)
print(json.dumps(summary, indent=1))
