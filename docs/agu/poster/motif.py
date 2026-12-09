# Poster header band (36 x 3.95 in, 300 dpi for print): the deck's ring motif, cropped to the band (#34). Run from docs/agu/poster.
from PIL import Image, ImageDraw
DPI, SS, W, H = 300, 2, 36.0, 3.95
TEAL, PURPLE, CORAL, YELLOW = (30, 62, 73, 255), (88, 47, 140, 255), (239, 88, 87, 255), (252, 223, 62, 255)
im = Image.new("RGBA", (int(W * DPI * SS), int(H * DPI * SS)), TEAL)
d = ImageDraw.Draw(im)
px = lambda v: v * DPI * SS
def ring(cx, cy, r, w, col):
    d.ellipse([px(cx - r), px(cy - r), px(cx + r), px(cy + r)], outline=col, width=max(1, int(px(w))))
def dot(cx, cy, r, col):
    d.ellipse([px(cx - r), px(cy - r), px(cx + r), px(cy + r)], fill=col)
ring(36.6, 0.9, 3.2, 0.75, PURPLE)
ring(36.6, 0.9, 4.2, 0.035, CORAL)
dot(33.75, 3.05, 0.32, CORAL)
dot(32.95, 3.35, 0.1, YELLOW)
im.resize((int(W * DPI), int(H * DPI)), Image.LANCZOS).convert("RGB").save("img/header.png")
print("wrote img/header.png")
