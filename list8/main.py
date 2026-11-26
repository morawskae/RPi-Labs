#!/usr/bin/python
# -*- coding:utf-8 -*-

from tkinter.tix import IMAGE
import SSD1331
import time
import config
import  os
import RPi.GPIO as GPIO

from PIL import Image,ImageDraw,ImageFont, ImageOps
from encoder import Encoder

FOLDER_DIR = "/home/pi/list8/photo_dir"
PIC_INTERVAL_S = 5
LAST_CHECK = -1

ENC_A = 27
ENC_B = 17

index=0
dir_list = os.listdir(FOLDER_DIR)
dir_len = len(dir_list)

images = []

clkLastState = GPIO.LOW

for filename in dir_list:
    file_path = os.path.join(FOLDER_DIR, filename)
    image = Image.open(file_path).convert("RGB")
    image = ImageOps.fit(image,(96,64),method = Image.LANCZOS)
    images.append(image)

def display_picture(index:int, images, disp:SSD1331.SSD1331, font:ImageFont):
    print("function called")
    print("--")

    image = images[index].copy()
    print(image.width, image.height)
    draw = ImageDraw.Draw(image)

    draw.rectangle((0, 0, 95, 63), outline="WHITE", width=1)

    #image_ctime = time.strftime("%H:%M:%S", time.localtime(os.path.getctime(file_path)))
    draw.text((2,2),"test",font=font)

    disp.ShowImage(image,0,0)


def encoder_test(images,disp,font):
    global clkLastState,index, LAST_CHECK
    clkState = GPIO.input(ENC_A)
    if clkState != clkLastState and clkState == GPIO.LOW:
        dtState = GPIO.input(ENC_B)
        if dtState != clkState:
            index = (index + 1) % dir_len
            print("CW")
            LAST_CHECK = time.time()
            print("function called from here")
            display_picture(index, images, disp, font)
        else:
            index = (index - 1) % dir_len
            print("CCW")
            LAST_CHECK = time.time()
            print("function called from here")
            display_picture(index, images, disp, font)
    clkLastState = clkState



def encoderValueChange(value, direction):
    global index, LAST_CHECK

    if direction == "R":
        index = (index + 1) % dir_len
    elif direction == "L":
        index = (index - 1) % dir_len

    LAST_CHECK = time.time()

    display_picture(index, images, disp, font)

try:
    if dir_len == 0:
        raise ValueError("No images found");
    disp = SSD1331.SSD1331()

    disp.Init()
    disp.clear()
    font = ImageFont.truetype("Font.ttf",8)

    GPIO.setmode(GPIO.BCM)
    GPIO.setup(ENC_A, GPIO.IN, pull_up_down=GPIO.PUD_UP)
    GPIO.setup(ENC_B, GPIO.IN, pull_up_down=GPIO.PUD_UP)   # encoder = Encoder(ENC_A, ENC_B,callback = encoderValueChange)
    clkLastState = GPIO.input(ENC_A)

    display_picture(index, images, disp, font)
    LAST_CHECK = time.time()

    while True:
        now = time.time()
        encoder_test(images,disp,font)
        if(now - PIC_INTERVAL_S >= LAST_CHECK):
            LAST_CHECK = now
            index = (index +1)%dir_len
            display_picture(index, images, disp,font)
        
except KeyboardInterrupt:
    pass
finally:
    GPIO.cleanup()
