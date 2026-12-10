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


BME280_ADDRESS = 0x76
SEA_LEVEL_PRESSURE_HPA = 1038
SAMPLE_INTERVAL_SECONDS = 1
PUBLISH_INTERVAL_SECONDS = 15
PIXEL_COUNT = 2
PIXEL_PIN = board.D18
PIXEL_BRIGHTNESS = 0.2
PIXEL_ORDER = "GRB"

BROKER_HOST = "io.adafruit.com"
BROKER_PORT = 8883

ASSET_DIR = Path(__file__).resolve().parent
ICON_DIR = Path("/home/pi/list9/icons")
ICON_SIZE = (8, 8)
ROW_LAYOUT = (
    ("Tmp", "device_thermostat.png", 6),
    ("Hm", "water_drop.png", 16),
    ("Prs", "speed.png", 26),
    ("Alt", "landscape.png", 36),
)


def load_icon(filename):
    from PIL import Image, ImageOps

    with Image.open(filename) as image:
        return ImageOps.fit(image.convert("RGBA"), ICON_SIZE, method=Image.Resampling.LANCZOS)


def draw_display(disp, font, images, values, date, date_font):
    from PIL import Image, ImageDraw

    image = Image.new("RGB", (96, 64), "black")
    draw = ImageDraw.Draw(image)
    draw.line((2, 41, 93, 41), fill="#16304A")

    for (label, _, y), icon, value in zip(ROW_LAYOUT, images, values):
        image.paste(icon, (2, y - ICON_SIZE[1] // 2), icon)
        draw.text((15, y), label, font=font, fill="white", anchor="lm")
        draw.text((93, y), value, font=font, fill="white", anchor="rm")

    draw.text((0, 57), date, font=date_font, fill="white", anchor="lm")
    disp.ShowImage(image, 0, 0)


def calculate_altitude(pressure_hpa, sea_level_pressure_hpa):
    pressure_ratio = pressure_hpa / sea_level_pressure_hpa
    return 44330.0 * (1.0 - pressure_ratio ** 0.1903)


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
        from neopixel_spi import NeoPixel_SPI

        return NeoPixel_SPI(
            board.SPI(), PIXEL_COUNT, brightness=PIXEL_BRIGHTNESS,
            pixel_order=PIXEL_ORDER, auto_write=False,
        )

    from neopixel import NeoPixel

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
        # Restore the dashboard settings once the subscriptions are active.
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
    display_mode.add_argument("--no-oled", action="store_true", help="Run without the SSD1331")
    display_mode.add_argument("--spi-led", action="store_true", help="Use SPI for the WS2812 and skip the OLED")
    args = parser.parse_args()
    username = os.environ.get("AIO_USERNAME", "").strip()
    key = os.environ.get("AIO_KEY", "").strip()
    if not username or not key:
        parser.error("Set the AIO_USERNAME and AIO_KEY environment variables.")

    with ExitStack() as cleanup:
        i2c = busio.I2C(board.SCL, board.SDA)
        cleanup.callback(i2c.deinit)
        bme = setup_bme280(i2c)

        disp = None
        if not (args.no_oled or args.spi_led):
            import RPi.GPIO as GPIO
            import SSD1331
            from PIL import ImageFont

            font_path = ASSET_DIR / "Font.ttf"
            font = ImageFont.truetype(str(font_path), 11)
            date_font = ImageFont.truetype(str(font_path), 9)
            images = [load_icon(ICON_DIR / filename) for _, filename, _ in ROW_LAYOUT]

            cleanup.callback(GPIO.cleanup)
            disp = SSD1331.SSD1331()
            disp.Init()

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

        next_publish = 0
        while True:
            sample_started = time.monotonic()
            temperature, humidity, pressure = read_bme_sensor(bme)

            if disp is not None:
                altitude = calculate_altitude(pressure, SEA_LEVEL_PRESSURE_HPA)
                date = datetime.now().strftime("%H:%M:%S  %d.%m.%Y")
                values = (
                    f"{temperature:.1f} °C",
                    f"{humidity:.1f} %",
                    f"{pressure:.1f} hPa",
                    f"{altitude:.0f} m",
                )
                draw_display(disp, font, images, values, date, date_font)

            if sample_started >= next_publish and client.is_connected():
                publish_readings(client, username, temperature, humidity, pressure)
                next_publish = sample_started + PUBLISH_INTERVAL_SECONDS

            elapsed = time.monotonic() - sample_started
            time.sleep(max(0, SAMPLE_INTERVAL_SECONDS - elapsed))


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("\nWeather station stopped.")
