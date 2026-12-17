# LinkWatchSim

Simulation for our OVERCLOCK 2027 entry, Defence PS-02: a portable unit that detects when a communication link is weak or gone and warns the team.

Two nodes (an ESP32 and a NodeMCU over ESP-NOW) swap a heartbeat every 0.5 s. The radio here is a log-distance path-loss model (40 dB at 1 m, exponent 3) with 4 dB log-normal shadowing and Rayleigh fading. The monitor runs the same state machine the firmware will run:

| State | When |
|---|---|
| healthy | delivery 90% or more and average RSSI -80 dBm or better (this is also the bar to come back) |
| degraded | delivery under 80% or average RSSI under -84 dBm |
| lost | 6 heartbeats missed in a row (3 s); the next heartbeat that arrives ends it |

Window: the last 10 heartbeats (5 s). The 4 dB gap between the enter and leave thresholds is the hysteresis that stops the alarm from flickering at the edge.

## Scenarios

1. Gradual: the teams walk apart from 5 m to 260 m over 180 s
2. Sudden: the link goes behind a wall (38 dB extra loss) from 60 s to 95 s
3. Intermittent: 6 s interference bursts every 30 s

![results](linksim.png)

| Scenario | Monitor state changes | Single-threshold alarm changes | First degraded (s) | First lost (s) |
|---|---|---|---|---|
| Gradual | 19 | 37 | 30.0 | 88.5 |
| Sudden | 4 | 14 | 61.0 | 62.5 |
| Intermittent | 15 | 44 | 21.0 | 22.5 |

The single-threshold column is what a plain signal-bars alarm does on the same data: alarm whenever the last reading is below -84 dBm or missing.

## Run it

```
pip install -r requirements.txt
python3 linksim.py
```

The random seed is fixed, so the numbers and the chart come out the same every run.
