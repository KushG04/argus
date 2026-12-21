"""Render the gesture guide with Pillow. No camera, model or Argus runtime."""
from functools import lru_cache
from math import atan2, cos, pi, sin
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

HERE = Path(__file__).parent
S = 2
BG, PANEL, LINE = "#0b1727", "#142840", "#385470"
BLUE, MINT, GOLD, WHITE = "#92d0ff", "#65ebcc", "#ffce78", "#f4f9ff"
WIDTH, HEIGHT = 354, 264


@lru_cache
def font(size):
    for name in ("Arial Bold.ttf", "DejaVuSans-Bold.ttf"):
        try:
            return ImageFont.truetype(name, size * S)
        except OSError:
            continue
    return ImageFont.load_default(size * S)


def smooth(t, start=0, end=1):
    f = min(1, max(0, (t - start) / (end - start)))
    return f * f * (3 - 2 * f)


class Tile:
    def __init__(self, title, hint, color):
        self.im = Image.new("RGB", (WIDTH * S, HEIGHT * S), BG)
        self.d = ImageDraw.Draw(self.im)
        self.d.rounded_rectangle((8, 8, WIDTH*S-8, HEIGHT*S-8), 32, PANEL)
        self.color = color
        for y, label, size, fill in [(30, title, 20, WHITE), (234, hint, 15, color)]:
            self.d.text((WIDTH*S/2, y*S), label, fill, font(size), anchor="mm")

    def dot(self, p, radius, fill):
        x, y = p
        self.d.ellipse(((x-radius)*S, (y-radius)*S, (x+radius)*S, (y+radius)*S), fill)

    def stroke(self, pts, fill, width):
        self.d.line([(round(x*S), round(y*S)) for x, y in pts], fill, width*S, joint="curve")
        for pt in (pts[0], pts[-1]):
            self.dot(pt, width/2, fill)

    def arrow(self, pts):
        self.stroke(pts, self.color, 3)
        (a, b), (x, y) = pts[-2:]
        angle = atan2(y-b, x-a)
        for turn in (-.57, .57):
            self.stroke([(x, y), (x-11*cos(angle+turn), y-11*sin(angle+turn))], self.color, 3)

    def hand(self, pose, x=177, y=202, angle=0, fold=0, pinch=0, scale=1, reach=1):
        def at(u, v):
            return (x+scale*(u*cos(angle)-v*sin(angle)), y+scale*(u*sin(angle)+v*cos(angle)))

        def segment(path, width, fill, outline="#274b72"):
            pts = [at(*p) for p in path]
            self.stroke(pts, outline, round((width+4)*scale))
            self.stroke(pts, fill, round(width*scale))

        opened = {"point": "i", "right": "im", "pair": "im", "ring": "mr",
                  "rock": "ip", "shaka": "p", "palm": "imrp", "fist": ""}[pose]
        skin = "#b5dfff"
        segment([(0, 0), (0, -44)], 39, skin)
        segment([(-8, -52), (8, -52)], 56, skin)
        # Blend the wrist into the palm.
        self.stroke([at(0, -5), at(0, -50)], skin, round(38*scale))
        for i, digit in enumerate("imrp"):
            u = -30 + i*20
            base = -72 + (6, 0, 3, 12)[i]
            straight = (1-fold) if digit in opened else 0
            if pose == "right" and digit == "m":
                straight = reach
            length = (65, 72, 66, 52)[i]
            spread = (u*.62 if pose == "palm" else u*.12)
            if digit == "p" and pose in ("shaka", "rock"):
                spread = 31 if pose == "shaka" else 17
            tip = (u+spread*straight, base+23-(length+23)*straight)
            if digit == ("m" if pose == "right" else "i") and pinch:
                tip = (tip[0]*(1-pinch)-32*pinch, tip[1]*(1-pinch)-91*pinch)
            joint = (u+spread*straight*.4, base-8-straight*length*.35)
            if digit == "m" and pose == "right":
                joint = (-10-6*pinch, -80-22*reach)
            segment([(u, base+10), joint, tip], 17, skin if straight > .5 else BLUE)
            if straight > .75:
                self.stroke([at(u-6, base+8), at(u+6, base+8)], skin, round(5*scale))
        thumb = {"palm": (-76, -86), "shaka": (-80, -65), "point": (-65, -73),
                 "right": (-65, -73)}.get(pose, (6, -53))
        bend = max(fold, 1 if pose == "fist" else 0)
        tx, ty = thumb
        tx, ty = tx*(1-bend)+6*bend, ty*(1-bend)-53*bend
        tx, ty = tx*(1-pinch)-46*pinch, ty*(1-pinch)-83*pinch
        segment([(-19, -30), (-40, -54), (tx, ty)], 21, skin)
        if pinch > .9:
            self.dot(at(-39, -87), 5, GOLD)
        self.dot((x, y), 8, BG)
        self.dot((x, y), 5, self.color)


def swipe(title, hint, pose, dx=0, dy=0, turn=0):
    def draw(t):
        tile = Tile(title, hint, GOLD if turn else MINT)
        f = smooth(t)
        y = 175 if dy else 201
        if dx:
            tile.arrow([(177-dx/2, 88 if pose == "fist" else 53),
                        (177+dx/2, 88 if pose == "fist" else 53)])
            tile.stroke([(177-dx/2, y), (177+dx/2, y)], LINE, 2)
        if dy:
            tile.arrow([(278, 131-dy/2), (278, 131+dy/2)])
        if turn:
            tile.arrow([(177+turn*142*sin(i/100), y-142*cos(i/100)) for i in range(88, 128, 2)])
        tile.hand(pose, 177+dx*(f-.5), y+dy*(f-.5), turn*f*.52,
                  scale=.59 if dy else .86)
        return tile.im
    return draw


def tap(title, hint, kind):
    def draw(t):
        tile = Tile(title, hint, GOLD)
        def pulse(u):
            return smooth(u, .05, .42) - smooth(u, .54, .95)
        pinch = pulse(t)
        x = 177
        if kind == "double":
            pinch = pulse((2*t) % 1)
        if kind == "drag":
            pinch = smooth(t, 0, .16)-smooth(t, .82, 1)
            x = 130+94*smooth(t, .52, .8)
            tile.arrow([(121, 56), (233, 56)])
        reach = smooth(t, 0, .28) - smooth(t, .7, 1)
        tile.hand("right" if kind == "right" else "point", x, pinch=pinch, reach=reach)
        return tile.im
    return draw


def change(title, hint, close):
    def draw(t):
        tile = Tile(title, hint, BLUE)
        tile.hand("palm", fold=smooth(t) if close else 1-smooth(t))
        return tile.im
    return draw


def shaka(t):
    tile = Tile("Play / pause", "Shaka   ·   Hold for 0.35 s", GOLD)
    tile.hand("shaka", y=203)
    tile.stroke([(100, 62), (254, 62)], LINE, 5)
    tile.stroke([(100, 62), (100+154*t, 62)], GOLD, 5)
    return tile.im


def rock(t):
    tile = Tile("Rock ready", "Index + pinky   ·   Hold briefly", MINT)
    tile.hand("rock", scale=.87)
    tile.stroke([(100, 62), (254, 62)], LINE, 5)
    tile.stroke([(100, 62), (100+154*min(1, t*2.33), 62)], MINT, 5)
    return tile.im


def momentum(t):
    tile = Tile("Momentum", "Flick, then hold still", MINT)
    tile.hand("pair", y=206-57*smooth(t, 0, .38), scale=.60)
    for i in range(5):
        y = 64+(i*27+120*(1-(1-t)**2)) % 135
        tile.stroke([(261, y), (295, y)], MINT if i == 1 else LINE, 6)
    tile.arrow([(82, 160), (82, 102)])
    return tile.im


def switch(t):
    tile = Tile("Select app", "Move fist, then open palm", BLUE)
    x = 118+118*smooth(t, 0, .48)-55*smooth(t, .48, .72)
    for i in (118, 177, 236):
        tile.dot((i, 62), 7, MINT if abs(i-x) < 29.5 else LINE)
    tile.hand("palm", x, fold=1-smooth(t, .72, 1), scale=.8)
    return tile.im


def render(name, tiles, steps=20, speed=50):
    frames = []
    for i in range(steps+1):
        im = Image.new("RGB", (2*WIDTH*S, len(tiles)//2*HEIGHT*S), BG)
        for j, draw in enumerate(tiles):
            im.paste(draw(i/steps), ((j%2)*WIDTH*S, (j//2)*HEIGHT*S))
        small = im.resize((im.width//S, im.height//S), Image.Resampling.LANCZOS)
        if not frames:
            palette = small.quantize(96)
        frames.append(small.quantize(palette=palette, dither=Image.Dither.NONE))
    frames[0].save(HERE / (name+".gif"), save_all=True, append_images=frames[1:],
                   loop=0, duration=[speed if name == "playback" else 460]+[speed]*(steps-1)+[900], optimize=True)


if __name__ == "__main__":
    render("clicks", [
        tap("Left click", "Thumb to index", "left"),
        tap("Right click", "Thumb to middle", "right"),
        tap("Double-click", "Two quick index taps", "double"),
        tap("Drag and drop", "Pinch, hold, move, release", "drag"),
    ], 32)
    render("scroll", [
        swipe("Move pointer", "Point with index", "point", dx=100),
        momentum,
        swipe("Vertical scroll", "Middle + ring", "ring", dy=-62),
        swipe("Horizontal scroll", "Index + middle", "pair", dx=104),
    ])
    render("apps", [
        change("Open Apps", "Palm to fist", True),
        change("Dismiss Apps", "Fist to palm", False),
        swipe("Open app switcher", "Fist right for next app", "fist", dx=110),
        switch,
    ], 30)
    render("palm", [
        swipe("Desktop right", "Swipe left", "palm", dx=-110),
        swipe("Desktop left", "Swipe right", "palm", dx=110),
        swipe("Mission Control", "Swipe up", "palm", dy=-62),
        swipe("App Exposé", "Swipe down", "palm", dy=62),
    ])
    render("fist", [
        swipe("Previous app", "Swipe left", "fist", dx=-110),
        swipe("Next app", "Swipe right", "fist", dx=110),
        swipe("Toggle fullscreen", "Swipe up", "fist", dy=-62),
        swipe("Minimize window", "Swipe down", "fist", dy=62),
    ])
    render("playback", [shaka, rock], 7, 50)
    render("rock", [
        swipe("Previous track", "Slide left", "rock", dx=-100),
        swipe("Next track", "Slide right", "rock", dx=100),
        swipe("Volume down", "Move down", "rock", dy=62),
        swipe("Volume up", "Move up", "rock", dy=-62),
        swipe("Brightness down", "Tilt counterclockwise", "rock", turn=-1),
        swipe("Brightness up", "Tilt clockwise", "rock", turn=1),
    ])
