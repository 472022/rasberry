"""Control five Raspberry Pi relay channels from Node-RED tank readings.

Run with --dry-run to monitor the dashboard using simulated GPIO pins.
Check the GPIO pin assignments and relay polarity before connecting hardware.
"""

import argparse
import asyncio
from contextlib import ExitStack
import logging
import signal
import time


SERVER_URL = "http://192.168.150.100:1880"
SOCKETIO_PATH = "ui/socket.io"
WIDGET_ID = "898d1fbded7706d3"

LEVEL_LIMIT = 95.0
DATA_TIMEOUT_SECONDS = 30.0
RECONNECT_DELAY_SECONDS = 5.0

# BCM GPIO numbering, in the same order as the five tanks in msg.payload.
RELAY_PINS = (17, 27, 22, 23, 24)
RELAY_ACTIVE_HIGH = False  # Set True for an active-high relay board.

logger = logging.getLogger(__name__)


class TankController:
    def __init__(self, relays):
        self.relays = relays
        self.last_update = None

    def all_off(self):
        self.last_update = None
        for pin, relay in zip(RELAY_PINS, self.relays):
            try:
                relay.off()
            except Exception:
                logger.exception("Unable to switch off GPIO %s", pin)

    def update(self, data):
        # Other dashboard widgets also publish update-value events.
        if not isinstance(data, dict) or data.get("id") != WIDGET_ID:
            return

        message = data.get("msg")
        tanks = message.get("payload") if isinstance(message, dict) else None

        # The readings have no tank IDs, so their order and count must match.
        if not isinstance(tanks, list) or len(tanks) != len(self.relays):
            logger.warning("Unexpected tank payload. Switching all relays OFF.")
            self.all_off()
            return

        for index, (tank, relay) in enumerate(zip(tanks, self.relays), start=1):
            try:
                raw_level = tank["level"]
                if isinstance(raw_level, bool):
                    raise ValueError("Boolean is not a tank level")
                level = float(raw_level)
                if not 0 <= level <= 100:
                    raise ValueError("Level outside the range 0-100")
            except (KeyError, TypeError, ValueError, OverflowError):
                relay.off()
                logger.warning("Tank %s: invalid level | Relay OFF", index)
                continue

            # Stop filling at 95% or above and resume when below 95%.
            should_run = level < LEVEL_LIMIT
            relay.value = should_run
            logger.info(
                "Tank %s: %.2f%% | GPIO %s | Relay %s",
                index,
                level,
                RELAY_PINS[index - 1],
                "ON" if should_run else "OFF",
            )

        self.last_update = time.monotonic()

    def check_timeout(self):
        if (
            self.last_update is not None
            and time.monotonic() - self.last_update >= DATA_TIMEOUT_SECONDS
        ):
            logger.warning("Tank readings timed out. Switching all relays OFF.")
            self.all_off()


async def monitor_connection(controller):
    import socketio

    # A new connection gets its own session ID automatically.
    sio = socketio.AsyncClient(reconnection=False, handle_sigint=False)
    receiving = False
    gpio_failure = False

    @sio.event
    async def connect():
        nonlocal receiving
        receiving = True
        logger.info("Connected to Node-RED. Waiting for tank readings.")

    @sio.on("update-value")
    async def update_value(data):
        nonlocal receiving, gpio_failure
        if not receiving:
            return
        try:
            controller.update(data)
        except Exception:
            receiving = False
            gpio_failure = True
            controller.all_off()
            logger.exception("Failed to control relay outputs")

    @sio.event
    async def disconnect(reason=None):
        nonlocal receiving
        receiving = False
        controller.all_off()
        logger.warning("Disconnected from Node-RED. Relay outputs switched OFF.")

    try:
        logger.info("Connecting to %s/%s", SERVER_URL, SOCKETIO_PATH)
        # Node-RED Dashboard uses a polling handshake followed by a
        # WebSocket upgrade. The library also handles ping/pong packets.
        await sio.connect(
            SERVER_URL,
            socketio_path=SOCKETIO_PATH,
            transports=["polling", "websocket"],
            wait_timeout=10,
        )

        # Wait for live readings, because a state replay can contain data
        # cached before this connection was established.
        while sio.connected and not gpio_failure:
            controller.check_timeout()
            await asyncio.sleep(0.5)
        if gpio_failure:
            raise RuntimeError("Relay control failed")
    except socketio.exceptions.ConnectionError as exc:
        logger.warning("Connection failed: %s", exc)
    finally:
        receiving = False
        controller.all_off()
        await sio.disconnect()


async def monitor_dashboard(controller):
    while True:
        await monitor_connection(controller)
        logger.info("Reconnecting in %s seconds", RECONNECT_DELAY_SECONDS)
        await asyncio.sleep(RECONNECT_DELAY_SECONDS)


async def run(dry_run):
    from gpiozero import OutputDevice

    pin_factory = None
    if dry_run:
        from gpiozero.pins.mock import MockFactory

        pin_factory = MockFactory()
        logger.info("Dry-run mode: GPIO outputs are simulated.")

    # Request cancellation on normal service shutdown as well as Ctrl+C.
    task = asyncio.current_task()
    loop = asyncio.get_running_loop()
    loop.add_signal_handler(signal.SIGTERM, task.cancel)

    with ExitStack() as stack:
        relays = [
            stack.enter_context(
                OutputDevice(
                    pin,
                    active_high=RELAY_ACTIVE_HIGH,
                    initial_value=False,
                    pin_factory=pin_factory,
                )
            )
            for pin in RELAY_PINS
        ]
        controller = TankController(relays)
        logger.info("All five relays initialized OFF.")
        try:
            await monitor_dashboard(controller)
        finally:
            controller.all_off()
            logger.info("Shutdown: relay outputs switched OFF.")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Simulate GPIO outputs")
    args = parser.parse_args()

    logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(message)s")
    try:
        asyncio.run(run(args.dry_run))
    except (KeyboardInterrupt, asyncio.CancelledError):
        logger.info("Controller stopped.")


if __name__ == "__main__":
    main()
