"""Draw four original low-pixel flipbooks; no sampled/imported image or mesh."""
from pathlib import Path
from PIL import Image, ImageDraw
import math
OUT=Path(__file__).resolve().parents[1]/'textures'
S=48;F=8
def paint(kind):
    sheet=Image.new('RGBA',(S,S*F))
    for i in range(F):
        tile=Image.new('RGBA',(S,S));d=ImageDraw.Draw(tile)
        # Flap quickly, glide through held poses. Body and twig roots don't wobble.
        if kind.startswith('bird'):
            w=[0,2,8,13,7,1,0,0][i]; dark=(41,47,51,255);mid=(62,70,71,255)
            if kind=='bird_swift':
                d.polygon([(22,21),(15,18+w//2),(3,9+w),(7,17+w),(18,26),(24,28)],fill=dark)
                d.polygon([(24,22),(34,18+w//2),(45,9+w),(40,18+w),(30,25),(23,28)],fill=dark)
                d.polygon([(23,17),(26,19),(27,25),(24,31),(27,37),(23,35),(20,37),(22,30),(20,24)],fill=mid)
            else: # banking swallow; swept near wing and a distinct forked tail
                d.polygon([(21,22),(14,17+w//2),(4,8+w),(8,20+w),(20,28),(26,27)],fill=dark)
                d.polygon([(23,25),(33,18+w//2),(41,12+w),(38,23+w//2),(27,28)],fill=mid)
                d.polygon([(29,19),(32,21),(31,24),(25,27),(18,31),(12,39),(14,30),(7,33),(16,26),(20,23)],fill=dark)
        else:
            green=kind=='leaf_green'
            colors=([(54,77,39,255),(79,102,51,255),(95,120,63,255)] if green else [(132,105,49,255),(162,128,58,255),(184,145,69,255)])
            wind=[0,1,2,2,1,0,-1,-1][i]
            # Anchored short twig and six tapered leaves; the tip moves <=2/48 of its width.
            d.line([(8,31),(17,27),(26,22),(37+wind,16+wind)],fill=colors[0],width=2)
            for k,(x,y,side) in enumerate([(12,29,-1),(17,27,1),(22,25,-1),(26,23,1),(31,20,-1),(35,18,1)]):
                z=wind*(k+1)//6
                if side<0:d.polygon([(x,y),(x-5,y-2),(x-7+z,y-7+z),(x-2+z,y-6+z)],fill=colors[k%2+1])
                else:d.polygon([(x,y),(x+4,y),(x+7+z,y+4+z),(x+2+z,y+4+z)],fill=colors[k%2+1])
        sheet.paste(tile,(0,S*i))
    OUT.mkdir(exist_ok=True);sheet.save(OUT/('campus_life_nature_'+kind+'.png'),optimize=True)
if __name__=='__main__':
    for kind in ['bird_swift','bird_swallow','leaf_green','leaf_gold']:paint(kind)
