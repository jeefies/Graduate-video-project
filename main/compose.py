import math, os
from PIL import Image, ImageFilter, ImageDraw

W,H = 1280,720
D = 50*W/36.0                      # camera distance (50mm)
BG = (240,240,238)

# ---- build a polaroid RGBA (white border, thicker bottom) once per photo ----
def make_polaroid(path, photo_w):
    im = Image.open(path).convert("RGB")
    r = photo_w/im.width
    im = im.resize((photo_w, int(im.height*r)), Image.LANCZOS)
    pw,ph = im.size
    b   = int(pw*0.045)            # top/side border
    bb  = int(pw*0.14)             # bottom border
    card = Image.new("RGBA",(pw+2*b, ph+b+bb),(255,255,255,255))
    card.paste(im,(b,b))
    # subtle inner line
    d=ImageDraw.Draw(card)
    d.rectangle([b-1,b-1,b+pw,b+ph],outline=(220,220,218,255),width=1)
    return card

# cards: (file, base_photo_width, z, rest(x,y) as frac, rotation, breath(amp,freq,phase), flyin(start_s, from_angle))
CARDS = [
    dict(f="src/photo2.jpg", pw=760, z=-120, rest=(0.50,0.54), rot=-2.5,
         amp=0.030, freq=0.13, ph=0.0, t0=0.0,  fa=250),   # hero front, sharp
    dict(f="src/photo1.jpg", pw=560, z=520,  rest=(0.235,0.42), rot=-7.0,
         amp=0.045, freq=0.19, ph=1.7, t0=0.35, fa=200),   # mid-left
    dict(f="src/photo3.jpg", pw=520, z=1080, rest=(0.785,0.60), rot=6.5,
         amp=0.050, freq=0.16, ph=3.4, t0=0.65, fa=20),    # back-right, blurred
]

POLY = {c["f"]: make_polaroid(c["f"], c["pw"]) for c in CARDS}

def shadow_for(card):
    pw,ph = card.size
    pad=70
    s=Image.new("RGBA",(pw+2*pad,ph+2*pad),(0,0,0,0))
    blk=Image.new("RGBA",(pw,ph),(0,0,0,90))
    # use card alpha as shadow silhouette
    s.paste(blk,(pad,pad),card)
    s=s.filter(ImageFilter.GaussianBlur(28))
    return s,pad

SHAD = {c["f"]:shadow_for(POLY[c["f"]]) for c in CARDS}

def ease_out(t):                    # cubic ease-out
    return 1-(1-t)**3

def render(time_s, cam_pan):
    canvas=Image.new("RGB",(W,H),BG)
    # back-to-front
    order=sorted(CARDS,key=lambda c:-c["z"])
    for c in order:
        z=c["z"]; persp=D/(D+z)
        # breathing scale
        breath=1+c["amp"]*math.sin(2*math.pi*c["freq"]*time_s + c["ph"])
        scale=persp*breath
        # rest position (px)
        rx=c["rest"][0]*W; ry=c["rest"][1]*H
        # drift (pseudo-wiggle), only x/y
        dx=14*math.sin(2*math.pi*0.22*time_s + c["ph"])*0.7
        dy=14*math.sin(2*math.pi*0.22*time_s + c["ph"]+2.1)*0.7
        # camera parallax: nearer (small z) moves more
        px=cam_pan*persp
        # fly-in
        dur=0.7
        prog=(time_s-c["t0"])/dur
        if prog<0:
            continue
        if prog<1:
            e=ease_out(prog)
            off=(1-e)*320
            a=math.radians(c["fa"])
            fx=math.cos(a)*off; fy=math.sin(a)*off
            alpha=min(1.0, prog/0.6)
        else:
            fx=fy=0; alpha=1.0
        cx=rx+dx+px+fx; cy=ry+dy+fy

        poly=POLY[c["f"]]; shp,pad=SHAD[c["f"]]
        # scale + rotate card
        nw=max(1,int(poly.width*scale)); nh=max(1,int(poly.height*scale))
        ci=poly.resize((nw,nh),Image.LANCZOS).rotate(c["rot"],expand=True,resample=Image.BICUBIC)
        # depth-of-field blur (focus at hero z=-120 -> ~0); far = more blur
        blur=abs(z-(-120))/300.0
        if blur>0.4:
            ci=ci.filter(ImageFilter.GaussianBlur(blur))
        # shadow scaled same
        sw=int(shp.width*scale); sh=int(shp.height*scale)
        si=shp.resize((sw,sh),Image.LANCZOS).rotate(c["rot"],expand=True,resample=Image.BICUBIC)
        if alpha<1:
            si=si.point(lambda p:int(p*alpha)) if si.mode!='RGBA' else _fade(si,alpha)
            ci=_fade(ci,alpha)
        # paste shadow (offset down-right) then card
        canvas.paste(si,(int(cx-si.width/2+10*scale),int(cy-si.height/2+12*scale)),si)
        canvas.paste(ci,(int(cx-ci.width/2),int(cy-ci.height/2)),ci)
    return canvas

def _fade(img,a):
    img=img.convert("RGBA")
    r,g,b,al=img.split()
    al=al.point(lambda p:int(p*a))
    return Image.merge("RGBA",(r,g,b,al))

if __name__=="__main__":
    import sys
    os.makedirs("anim",exist_ok=True)
    if sys.argv[1]=="still":
        render(3.4, -30).save("demo_still.png")
        print("still done")
    else:
        fps=24; secs=5.0; N=int(fps*secs)
        for i in range(N):
            t=i/fps
            pan=-60 + 120*(i/(N-1))     # slow horizontal camera pan
            render(t,pan).save(f"anim/f{i:03d}.png")
        print("frames",N)
