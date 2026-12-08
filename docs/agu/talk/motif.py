# Brand ring motif as transparent PNGs (pptxgenjs layouts cannot hold shapes).
from PIL import Image, ImageDraw
DPI, SS = 200, 4
PURPLE, CORAL, YELLOW = (88,47,140,255), (239,88,87,255), (252,223,62,255)
def canvas(w, h):
    im = Image.new("RGBA", (int(w*DPI*SS), int(h*DPI*SS)), (0,0,0,0)); return im, ImageDraw.Draw(im)
def px(v): return v*DPI*SS
def ring(d, cx, cy, r, width_in, col):
    d.ellipse([px(cx-r), px(cy-r), px(cx+r), px(cy+r)], outline=col, width=max(1,int(px(width_in))))
def dot(d, cx, cy, r, col):
    d.ellipse([px(cx-r), px(cy-r), px(cx+r), px(cy+r)], fill=col)
def save(im, path, w, h):
    im.resize((int(w*DPI), int(h*DPI)), Image.LANCZOS).save(path)
# Title slide: full slide 13.333 x 7.5
W, H = 13.333, 7.5
im, d = canvas(W, H)
ring(d, 13.3, 0.6, 3.9 + 0.375, 0.75, PURPLE)   # thick ring (outer radius incl. stroke)
ring(d, 13.3, 0.6, 4.9, 0.025, CORAL)
dot(d, 11.55, 5.45, 0.55, CORAL); dot(d, 9.35, 6.3, 0.15, YELLOW)
save(im, "img/motif_title.png", W, H)
# Closing slide: smaller rings, top right
im, d = canvas(W, H)
ring(d, 13.5, -0.1, 1.9 + 0.25, 0.5, PURPLE)
ring(d, 13.5, -0.1, 2.75, 0.025, CORAL)
dot(d, 12.55, 6.75, 0.32, CORAL); dot(d, 11.95, 6.95, 0.09, YELLOW)
save(im, "img/motif_close.png", W, H)
# Footer badge: region x 0..1.0, y 6.7..7.5
w, h = 1.0, 0.8
im, d = canvas(w, h)
ring(d, 0.55, 0.47, 0.34, 0.018, CORAL)
dot(d, 0.55, 0.47, 0.2, PURPLE)
dot(d, 0.86, 0.17, 0.045, YELLOW)
save(im, "img/motif_footer.png", w, h)
print("ok")
