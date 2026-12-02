import RPi.GPIO as GPIO
import board
import busio
import adafruit_bme280.advanced as adafruit_bme280
import SSD1331
from PIL import Image,ImageDraw,ImageFont, ImageOps
from datetime import datetime

PRESSURE_AT_SEA_LEVEL_PHA= 1027

#figure out if we want to make this measurment every loop or after some time idk 5 sec or some shit


def draw_display(disp:SSD1331.SSD1331, font:ImageFont):
    #clear the display and set the background to black
    #write white text values -> if needed split it into two screens
    #make some cute blue emojis
    pass

def read_bme_sensor(bme:adafruit_bme280.Adafruit_BME280_I2C):
    print("\nTemperature: %0.1f C" % bme.temperature)
    print("Humidity: %0.1f %%" % bme.humidity)
    print("Pressure: %0.1f hPa" % bme.pressure)

try: 
    #sensor variables definition
    i2c = busio.I2C(board.SCL, board.SDA)
    bme280 = adafruit_bme280.Adafruit_BME280_I2C(i2c, 0x76)

    #setup sensor parameters
    bme280.mode = adafruit_bme280.MODE_NORMAL
    bme280.standby_period = adafruit_bme280.STANDBY_TC_500
    bme280.iir_filter = adafruit_bme280.IIR_FILTER_X16
    bme280.overscan_pressure = adafruit_bme280.OVERSCAN_X16
    bme280.overscan_humidity = adafruit_bme280.OVERSCAN_X1
    bme280.overscan_temperature = adafruit_bme280.OVERSCAN_X2

    #set up OLED display
    disp = SSD1331.SSD1331()

    disp.Init()
    disp.clear()
    font = ImageFont.truetype("Font.ttf",8)

    while True:
        now = datetime.now()
        current_time = now.strftime("%H:%M:%S")
except KeyboardInterrupt:
    pass
finally:
    GPIO.cleanup()