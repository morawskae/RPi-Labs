import argparse
from contextlib import ExitStack
from datetime import datetime
import os
from pathlib import Path
import re
import ssl
import time

import adafruit_bme280.advanced as adafruit_bme280
import board
import busio
import paho.mqtt.client as mqtt
from neopixel import NeoPixel
import dotenv
import RPi.GPIO as GPIO

dotenv.load_dotenv()
# to run use command: sudo .venv/bin/python -X faulthandler ./task10.py
BME280_ADDRESS = 0x76
SEA_LEVEL_PRESSURE_HPA = 993
PUBLISH_INTERVAL_SECONDS = 15
PIXEL_COUNT = 2
PIXEL_PIN = board.D18
PIXEL_BRIGHTNESS = 0.2
PIXEL_ORDER = "GRB"

BROKER_HOST = "io.adafruit.com"
BROKER_PORT = 8883


def read_bme_sensor(bme):
    temperature = bme.temperature
    humidity = bme.humidity
    pressure = bme.pressure
    return temperature, humidity, pressure


def setup_bme280(i2c):
    bme = adafruit_bme280.Adafruit_BME280_I2C(i2c, BME280_ADDRESS)
    bme.standby_period = adafruit_bme280.STANDBY_TC_500
    bme.iir_filter = adafruit_bme280.IIR_FILTER_X16
    bme.overscan_pressure = adafruit_bme280.OVERSCAN_X16
    bme.overscan_humidity = adafruit_bme280.OVERSCAN_X1
    bme.overscan_temperature = adafruit_bme280.OVERSCAN_X2
    bme.mode = adafruit_bme280.MODE_NORMAL
    return bme

def setup_pixels(use_spi):
    if use_spi:
        return NeoPixel(
            board.SPI(), PIXEL_COUNT, brightness=PIXEL_BRIGHTNESS,
            pixel_order=PIXEL_ORDER, auto_write=False,
        )

    return NeoPixel(
        PIXEL_PIN, PIXEL_COUNT, brightness=PIXEL_BRIGHTNESS,
        pixel_order=PIXEL_ORDER, auto_write=False,
    )


def parse_color(payload):
    color = payload.decode("ascii", errors="replace").strip()
    if re.fullmatch(r"#?[0-9a-fA-F]{6}", color) is None:
        return None

    color = color.removeprefix("#")
    red = int(color[0:2], 16)
    green = int(color[2:4], 16)
    blue = int(color[4:6], 16)
    return red, green, blue


def setup_mqtt(username, key, pixels):
    feed_prefix = f"{username}/feeds"
    color_topics = {f"{feed_prefix}/led-color": 0, f"{feed_prefix}/led2-color": 1}
    power_topics = {f"{feed_prefix}/led-power": 0, f"{feed_prefix}/led2-power": 1}
    led_topics = [*color_topics, *power_topics]
    errors_topic = f"{username}/errors"
    throttle_topic = f"{username}/throttle"
    selected_colors = [(0, 0, 0)] * PIXEL_COUNT
    power_on = [False] * PIXEL_COUNT

    def on_connect(client, userdata, flags, reason_code, properties):
        if reason_code.is_failure:
            print(f"Adafruit IO rejected the connection: {reason_code}", flush=True)
            return

        print("Connected to Adafruit IO", flush=True)
        client.subscribe([(topic, 0) for topic in (*led_topics, errors_topic, throttle_topic)])

    def on_subscribe(client, userdata, mid, reason_codes, properties):
        for topic, reason_code in zip(led_topics, reason_codes):
            if reason_code.is_failure:
                print(f"Adafruit IO rejected the subscription to {topic}", flush=True)
            else:
                client.publish(f"{topic}/get", payload=b"\0")

    def on_connect_fail(client, userdata):
        print("Could not reach Adafruit IO. Retrying…", flush=True)

    def on_message(client, userdata, message):
        if message.topic in (errors_topic, throttle_topic):
            print(f"Adafruit IO: {message.payload.decode(errors='replace')}", flush=True)
            return

        if message.topic in color_topics:
            index = color_topics[message.topic]
            rgb = parse_color(message.payload)
            if rgb is None:
                print(f"Ignored invalid LED color: {message.payload!r}", flush=True)
                return

            selected_colors[index] = rgb
            color = "#{:02X}{:02X}{:02X}".format(*rgb)
            print(f"LED {index + 1} color {color}", flush=True)
        elif message.topic in power_topics:
            index = power_topics[message.topic]
            power = message.payload.decode("ascii", errors="replace").strip().upper()
            if power not in ("ON", "OFF"):
                print(f"Ignored invalid LED power value: {message.payload!r}", flush=True)
                return

            power_on[index] = power == "ON"
            print(f"LED {index + 1} power {power}", flush=True)
        else:
            return

        pixels[index] = selected_colors[index] if power_on[index] else (0, 0, 0)
        pixels.show()

    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set(username, key)
    client.tls_set_context(ssl.create_default_context())
    client.reconnect_delay_set(min_delay=5, max_delay=60)
    client.on_connect = on_connect
    client.on_subscribe = on_subscribe
    client.on_connect_fail = on_connect_fail
    client.on_message = on_message
    return client


def publish_readings(client, username, temperature, humidity, pressure):
    readings = (
        ("temperature", temperature),
        ("humidity", humidity),
        ("pressure", pressure),
    )
    for feed, value in readings:
        result = client.publish(f"{username}/feeds/{feed}", f"{value:.2f}", qos=0)
        if result.rc != mqtt.MQTT_ERR_SUCCESS:
            print(f"Could not send {feed}: {mqtt.error_string(result.rc)}", flush=True)
            return

    print(f"MQTT sent {temperature:.2f} °C, {humidity:.2f} %, {pressure:.2f} hPa", flush=True)


def main():
    parser = argparse.ArgumentParser(description="Task 10 Raspberry Pi weather station")
    display_mode = parser.add_mutually_exclusive_group()
    display_mode.add_argument("--spi-led", action="store_true", help="Use SPI for the WS2812 and skip the OLED")
    args = parser.parse_args()
    username = os.getenv("AIO_USERNAME", "").strip()
    key = os.getenv("AIO_KEY", "").strip()
    if not username or not key:
        parser.error("Set the AIO_USERNAME and AIO_KEY environment variables.")

    with ExitStack() as cleanup:
        i2c = busio.I2C(board.SCL, board.SDA)
        cleanup.callback(i2c.deinit)
        bme = setup_bme280(i2c)
        disp = None

        cleanup.callback(GPIO.cleanup)

        pixels = setup_pixels(args.spi_led)
        cleanup.callback(pixels.deinit)
        cleanup.callback(pixels.show)
        cleanup.callback(pixels.fill, (0, 0, 0))
        pixels.fill((0, 0, 0))
        pixels.show()
        client = setup_mqtt(username, key, pixels)
        client.connect_async(BROKER_HOST, BROKER_PORT, keepalive=60)
        client.loop_start()
        cleanup.callback(client.loop_stop)
        cleanup.callback(client.disconnect)

        last_check = -1
        while True:
            now = time.time()
            temperature, humidity, pressure = read_bme_sensor(bme)

            if now - last_check >= PUBLISH_INTERVAL_SECONDS and client.is_connected():
                last_check = now 
                publish_readings(client, username, temperature, humidity, pressure)

if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nWeather station stopped.")
