from threading import Event
from time import monotonic

import board
from neopixel import NeoPixel
import RPi.GPIO as GPIO
import paho.mqtt.client as mqtt
from dotenv import load_dotenv
import os

load_dotenv()

AIO_USERNAME = os.getenv("AIO_USERNAME")
AIO_KEY = os.getenv("AIO_KEY")

BUTTON_TOPIC = f"{AIO_USERNAME}/feeds/lab-11.rpi-button"
ALERT_TOPIC = f"{AIO_USERNAME}/feeds/lab-11.rpi-email-alert"

BUTTON_GPIO = 5
ALERT_DURATION = 5.0
RED = (255, 0, 0)
OFF = (0, 0, 0)

alert_received = Event()
# to run use command: sudo ./venv/bin/python -X faulthandler ./main.py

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

    pixels = NeoPixel(board.D18, 2, brightness=0.2)
    pixels.fill(OFF)

    GPIO.setmode(GPIO.BCM)
    GPIO.setup(BUTTON_GPIO,GPIO.IN,pull_up_down=GPIO.PUD_UP)

    client.connect_async("io.adafruit.com", 8883, keepalive=60)
    client.loop_start()

    try:
        last_reading = GPIO.input(BUTTON_GPIO)
        stable_state = last_reading
        last_change = monotonic()
        alert_deadline = None

        while True:
            now = monotonic()
            reading = GPIO.input(BUTTON_GPIO)

            if reading != stable_state and now - last_change >= 0.05:
                stable_state = reading
                if stable_state == GPIO.LOW:
                    publish_button_press(client)

            if alert_received.wait(timeout=0.01):
                alert_received.clear()
                pixels[0] = RED
                alert_deadline = monotonic() + ALERT_DURATION
                print("Email alert received.", flush=True)

            if alert_deadline is not None and monotonic() >= alert_deadline:
                pixels[0] = OFF
                alert_deadline = None

    except KeyboardInterrupt:
        pass


if __name__ == "__main__":
    main()