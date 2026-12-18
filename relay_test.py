from time import sleep

from gpiozero import OutputDevice

RELAY_PIN = 17  # BCM GPIO number (physical pin 11)
DELAY_SECONDS = 5

with OutputDevice(RELAY_PIN, active_high=False, initial_value=False) as relay:
    try:
        while True:
            relay.on()
            print("Relay ON", flush=True)
            sleep(DELAY_SECONDS)

            relay.off()
            print("Relay OFF", flush=True)
            sleep(DELAY_SECONDS)
    except KeyboardInterrupt:
        print("Relay test stopped")
    finally:
        relay.off()
