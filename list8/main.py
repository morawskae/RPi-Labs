from datetime import datetime
from pathlib import Path
import time
import RPi.GPIO as GPIO
import board
import busio
import adafruit_bme280.advanced as adafruit_bme280
import SSD1331
from PIL import Image, ImageDraw, ImageFont, ImageOps
import os


SEA_LEVEL_PRESSURE_HPA = 1038
BME280_ADDRESS = 0x76
SAMPLE_INTERVAL_SECONDS = 1

WIDTH, HEIGHT = 96, 64
WHITE = "#FFFFFF"

FOLDER_DIR = "/home/pi/list9/icons"

ICON_SIZE = (8, 8)

ROW_LAYOUT = (
    ("Tmp", "device_thermostat.png", 6),
    ("Hm", "water_drop.png", 16),
    ("Prs", "speed.png", 26),
    ("Alt", "landscape.png", 36),
)


images =[]

def load_icon(filename):
    image = Image.open(filename).convert("RGBA")
    image = ImageOps.fit(image,ICON_SIZE,method = Image.LANCZOS)
    return image 

def draw_display(disp, font, images, values, date, date_font):
    image = Image.new("RGB", (WIDTH, HEIGHT), "black")
    draw = ImageDraw.Draw(image)

    draw.line((2, 41, 93, 41), fill="#16304A")

    for (label, _, y), icon, value in zip(ROW_LAYOUT, images, values):
        icon_x = 2 
        icon_y = y - ICON_SIZE[1]//2
        image.paste(icon,(icon_x,icon_y),icon)
        draw.text((15, y), label, font=font, fill=WHITE, anchor="lm")
        draw.text((93, y), value, font=font, fill=WHITE, anchor="rm")

    draw.text((0, 57), date, font=date_font, fill=WHITE, anchor="lm")

    disp.ShowImage(image, 0, 0)


def calculate_altitude(pressure_hpa, sea_level_pressure_hpa):
    pressure_ratio = pressure_hpa / sea_level_pressure_hpa #ISA model 
    return 44330.0 * (1.0 - pressure_ratio ** 0.1903)


def read_bme_sensor(bme):
    temperature = bme.temperature
    humidity = bme.humidity
    pressure = bme.pressure
    return temperature, humidity, pressure


def main():
    font_path = Path(__file__).with_name("Font.ttf")
    font = ImageFont.truetype(str(font_path), 11)
    date_font = ImageFont.truetype(str(font_path), 9)

    i2c = busio.I2C(board.SCL, board.SDA)

    for label, filename, y in ROW_LAYOUT:
        if filename.strip():
            file_path = os.path.join(FOLDER_DIR, filename)
            images.append(load_icon(file_path))

    print(images)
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
                    current_datetime.strftime("%H:%M:%S  %d.%m.%Y"),
                )

                print(rows)

                if rows != previous_rows:
                    draw_display(disp, font,images ,rows[0:4], rows[4],date_font)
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