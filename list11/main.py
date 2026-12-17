import os
from threading import Event
from time import monotonic

import board
import neopixel
from gpiozero import Button
from paho.mqtt import client as mqtt


AIO_USERNAME = os.environ["AIO_USERNAME"]
AIO_KEY = os.environ["AIO_KEY"]

BUTTON_TOPIC = f"{AIO_USERNAME}/feeds/rpi-button"
ALERT_TOPIC = f"{AIO_USERNAME}/feeds/rpi-email-alert"

BUTTON_GPIO = 17
ALERT_DURATION = 5.0
RED = (255, 0, 0)
OFF = (0, 0, 0)

alert_received = Event()


def on_connect(client, userdata, flags, reason_code, properties):
    if reason_code.is_failure:
        print(f"MQTT connection failed: {reason_code}", flush=True)
        return

    client.subscribe(ALERT_TOPIC)
    print(f"Connected. Subscribed to {ALERT_TOPIC}", flush=True)


def on_message(client, userdata, message):
    if message.topic == ALERT_TOPIC and message.payload.strip().lower() == b"alert":
        alert_received.set()


def publish_button_press(client):
    result = client.publish(BUTTON_TOPIC, "pressed")

    if result.rc == mqtt.MQTT_ERR_SUCCESS:
        print("Button press queued for MQTT delivery.", flush=True)
    else:
        print(f"Could not publish button press: {mqtt.error_string(result.rc)}",
              flush=True)


def main():
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set(AIO_USERNAME, AIO_KEY)
    client.tls_set()
    client.on_connect = on_connect
    client.on_message = on_message

    pixels = neopixel.NeoPixel(board.D18, 2, brightness=0.2)
    pixels.fill(OFF)

    client.connect_async("io.adafruit.com", 8883, keepalive=60)
    client.loop_start()

    try:
        with Button(BUTTON_GPIO, pull_up=True, bounce_time=0.05) as button:
            button.when_pressed = lambda: publish_button_press(client)
            alert_deadline = None

            while True:
                timeout = (
                    None
                    if alert_deadline is None
                    else max(0, alert_deadline - monotonic())
                )

                if alert_received.wait(timeout):
                    alert_received.clear()
                    pixels[0] = RED
                    alert_deadline = monotonic() + ALERT_DURATION
                    print("Email alert received.", flush=True)
                else:
                    pixels[0] = OFF
                    alert_deadline = None
    except KeyboardInterrupt:
        pass
    finally:
        client.disconnect()
        client.loop_stop()
        pixels.fill(OFF)
        pixels.deinit()


if __name__ == "__main__":
    main()