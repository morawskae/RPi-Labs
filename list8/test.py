#from encoder import Encoder
import time
import os

from PIL import Image,ImageDraw,ImageFont
def encoderValueChange():
    pass

ENC_A=27
ENC_B=17

FOLDER_DIR = "C:/Users/emili/Desktop/main/studia/semestr5/IOT/RPi-Labs/list8/photo_dir"
PIC_INTERVAL_S = 2
dir_list = os.listdir(FOLDER_DIR)
dir_len = len(dir_list)

index = 0
last_check = -1

print(dir_list)

def displayPicture(index):
    image = Image.open(f"{FOLDER_DIR}/{dir_list[index]}").resize((96,64),Image.Resampling.LANCZOS)
    image.show()

def updateIndex(direction:bool): # true -> next, false ->previous
    if(direction):
        index = (index + 1)%dir_len
        displayPicture
    else:
        index = (index - 1)%dir_len

#encoder = Encoder(ENC_A, ENC_B,callback = encoderValueChange);

while True:
    now = time.time()
    if(now - PIC_INTERVAL_S>=last_check or last_check==-1):
        print("two seconds")
        print(index, dir_list[index])
        index = (index + 1)%dir_len
        displayPicture(index)




#try:
 #   while True:
#        pass
#finally:
#    pass
