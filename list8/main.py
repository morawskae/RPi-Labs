#!/usr/bin/python
# -*- coding:utf-8 -*-

import SSD1331
import time
import config
import traceback
import  os

from PIL import Image,ImageDraw,ImageFont
from encoder import Encoder

FOLDER_DIR = "C:/Users/emili/Desktop/main/studia/semestr5/IOT/RPi-Labs/list8/photo_dir"
PIC_INTERVAL_S = 2
LAST_CHECK = -1

ENC_A=27
ENC_B=17

index=0
dir_list = os.listdir(FOLDER_DIR)
dir_len = len(dir_list)

def display_picture(index:int, dir_list, disp:SSD1331.SSD1331, font:ImageFont):
    disp.clear()

    file_path = os.path.join(FOLDER_DIR, dir_list[index])

    image = Image.open(file_path).convert("RGB")
    image = image.resize((96,64),Image.Resampling.LANCZOS)

    draw = ImageDraw.Draw(image)
    draw.rectangle((0, 0, 95, 63), outline="WHITE", width=1)

    image_ctime = time.strftime("%H:%M:%S", time.localtime(os.path.getctime(file_path)))
    draw.text((2,2),image_ctime,font=font,fill="WHITE")

    disp.ShowImage(image,0,0)



def encoderValueChange(value, direction):
    global index
    global LAST_CHECK

    LAST_CHECK = time.time()

    if(direction == "R"):
        index = (index +1)%dir_len
    else:
        index = (index -1)%dir_len
    display_picture(index,dir_list,disp,font)

try:
    if dir_len == 0:
        raise ValueError("No images found");
    disp = SSD1331.SSD1331()

    disp.Init()
    disp.clear()
    encoder = Encoder(ENC_A, ENC_B,callback = encoderValueChange)
    font = ImageFont.truetype("Font.ttf",8)
    display_picture(index, dir_list, disp, font)
    LAST_CHECK = time.time()

    while True:
        now = time.time()
        if(now - PIC_INTERVAL_S >= LAST_CHECK):
            LAST_CHECK = now
            index = (index +1)%dir_len
            display_picture(index, dir_list, disp,font)
        
except KeyboardInterrupt:
    config.module_exit()
    exit()