from datetime import datetime
from pathlib import Path
import time
import RPi.GPIO as GPIO
import board
import busio
import adafruit_bme280.advanced as adafruit_bme280
import SSD1331
from PIL import Image, ImageDraw, ImageFont


SEA_LEVEL_PRESSURE_HPA = 1027
BME280_ADDRESS = 0x76
SAMPLE_INTERVAL_SECONDS = 1

WIDTH, HEIGHT = 96, 64
BLUE = "#388DC6"
WHITE = "#FFFFFF"

ICON_DIR = Path(__file__).resolve().parent / "icons"
ICON_SIZE = (8, 8)

ROW_LAYOUT = (
    ("Temp", "device_thermostat.png", 6),
    ("Hum", "water_drop.png", 16),
    ("Press", "speed.png", 26),
    ("Alt", "landscape.png", 36),
    ("Time", "schedule.png", 47),
    ("Date", "calendar_today.png", 57),
)


def load_icon_mask(filename):
    with Image.open(ICON_DIR / filename) as icon:
        alpha = icon.convert("RGBA").getchannel("A")
        return alpha.resize(ICON_SIZE, Image.Resampling.LANCZOS)

def draw_display(disp, font, icon_masks, values):
    image = Image.new("RGB", (WIDTH, HEIGHT), "black")
    draw = ImageDraw.Draw(image)

    draw.line((2, 41, 93, 41), fill="#16304A")

    for (label, _, y), mask, value in zip(ROW_LAYOUT, icon_masks, values):
        draw.bitmap((2, y - ICON_SIZE[1] // 2), mask, fill=BLUE)
        draw.text((15, y), label, font=font, fill=WHITE, anchor="lm")
        draw.text((93, y), value, font=font, fill=WHITE, anchor="rm")

    disp.ShowImage(image, 0, 0)


def calculate_altitude(pressure_hpa, sea_level_pressure_hpa):
    pressure_ratio = pressure_hpa / sea_level_pressure_hpa
    return 44330.0 * (1.0 - pressure_ratio ** 0.1903)


def read_bme_sensor(bme):
    temperature = bme.temperature
    humidity = bme.humidity
    pressure = bme.pressure
    return temperature, humidity, pressure


def main():
    font_path = Path(__file__).with_name("Font.ttf")
    font = ImageFont.truetype(str(font_path), 8)

    icon_masks = [load_icon_mask(filename) for _, filename, _ in ROW_LAYOUT]

    i2c = busio.I2C(board.SCL, board.SDA)

    try:
        bme = adafruit_bme280.Adafruit_BME280_I2C(i2c, BME280_ADDRESS)
        bme.standby_period = adafruit_bme280.STANDBY_TC_500
        bme.iir_filter = adafruit_bme280.IIR_FILTER_X16
        bme.overscan_pressure = adafruit_bme280.OVERSCAN_X16
        bme.overscan_humidity = adafruit_bme280.OVERSCAN_X1
        bme.overscan_temperature = adafruit_bme280.OVERSCAN_X2
        bme.mode = adafruit_bme280.MODE_NORMAL

        disp = SSD1331.SSD1331()
        disp.Init()

        last_check = -1
        previous_rows = None

        while True:
            now = time.time()

            if now - last_check >= SAMPLE_INTERVAL_SECONDS:
                last_check = now

                temperature, humidity, pressure = read_bme_sensor(bme)
                altitude = calculate_altitude(pressure, SEA_LEVEL_PRESSURE_HPA)
                current_datetime = datetime.fromtimestamp(now)

                rows = (
                    f"{temperature:.1f} °C",
                    f"{humidity:.1f} %",
                    f"{pressure:.1f} hPa",
                    f"{altitude:.0f} m",
                    current_datetime.strftime("%H:%M:%S"),
                    current_datetime.strftime("%d.%m.%Y"),
                )

                if rows != previous_rows:
                    draw_display(disp, font,icon_masks ,rows)
                    previous_rows = rows

    finally:
        i2c.deinit()


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        pass
    finally:
        GPIO.cleanup()