# Raspberry Pi tank relay controller

This Python controller receives tank readings from the Node-RED dashboard over Socket.IO and operates five independent relay channels. A relay turns ON below 95% and OFF at 95% or above.

## Configuration

Edit the settings at the top of `tank_relay.py` to match your installation.

| Tank | BCM GPIO | Physical header pin |
| --- | --- | --- |
| 1 | 17 | 11 |
| 2 | 27 | 13 |
| 3 | 22 | 15 |
| 4 | 23 | 16 |
| 5 | 24 | 18 |

The default configuration expects the five tank readings in this order and an active-low relay board. Set `RELAY_ACTIVE_HIGH = True` if your board uses active-high inputs.

The controller initially switches all relays OFF, reconnects after connection loss, and switches all relays OFF if no tank update arrives within `DATA_TIMEOUT_SECONDS` (30 seconds by default). Set this timeout to suit the measurement interval.

## Installation on Raspberry Pi OS

```bash
sudo apt update
sudo apt install python3-venv python3-gpiozero python3-lgpio
python3 -m venv --system-site-packages .venv
source .venv/bin/activate
pip install -r requirements.txt
```

Monitor the dashboard with simulated relay outputs first.

```bash
python tank_relay.py --dry-run
```

Confirm the tank ordering, relay polarity, wiring and GPIO assignments before running with physical relays. Use a 3.3 V-compatible relay driver and ensure the de-energized relay stops filling.

```bash
python tank_relay.py
```

The controller uses the `update-value` event from the configured dashboard widget. It establishes its own Socket.IO session and waits for incoming readings each time it connects.
