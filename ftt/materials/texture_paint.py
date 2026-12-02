"""Pillow-only tiled 2D brush. Coverage is applied once against pre-stroke RGB."""
import math
from PIL import Image, ImageChops, ImageDraw

TILE = 128
HISTORY_BYTES = 64 * 1024 * 1024


def brush_limit(size):
    return max(1, min(512, min(size) // 4))


def brush_box(point, diameter):
    # Anchor to texels: a one-pixel brush always addresses exactly one texel.
    x, y = (math.floor(v) for v in point)
    d = max(1, int(diameter))
    left, top = x - (d - 1) // 2, y - (d - 1) // 2
    return left, top, left + d, top + d


def brush_mask(diameter):
    d = max(1, int(diameter))
    mask = Image.new('L', (d, d), 255 if d == 1 else 0)
    if d == 1:return mask
    ImageDraw.Draw(mask).ellipse((0, 0, d - 1, d - 1), fill=255)
    return mask


def composite(before, mask, color, opacity):
    a = before.getchannel('A')
    weight = mask.point([round(i * max(0, min(100, opacity)) / 100) for i in range(256)])
    out = Image.composite(Image.new('RGB', before.size, color), before.convert('RGB'), weight)
    out.putalpha(a)
    return out


class TextureStrokeDocument:
    def __init__(self, image):
        self.image = image.convert('RGBA')
        self.undo_stack, self.redo_stack = [], []
        self.pending, self.coverage = {}, {}
        self.active = False
        self.serial = self.revision = 0

    def begin(self, diameter, color, opacity):
        self.finish()
        self.active = True
        self.diameter, self.color, self.opacity = int(diameter), tuple(color), int(opacity)
        self.mask = brush_mask(diameter)

    def tile_box(self, key):
        x,y = (i*TILE for i in key)
        return x,y,min(x+TILE,self.image.width),min(y+TILE,self.image.height)

    def segment(self, start, end):
        if not self.active:
            return False
        # Sample closely enough to keep even the one-pixel brush connected.
        dx,dy = end[0]-start[0],end[1]-start[1]
        steps = max(1, math.ceil(math.hypot(dx,dy)/max(.5,self.diameter*.20)))
        touched = set()
        previous = None
        for i in range(steps+1):
            p = (start[0]+dx*i/steps, start[1]+dy*i/steps)
            l,t,r,b = brush_box(p,self.diameter)
            if (l,t)==previous:continue
            previous=(l,t)
            x0,y0,x1,y1=max(0,l),max(0,t),min(self.image.width,r),min(self.image.height,b)
            if x0>=x1 or y0>=y1:continue
            for ty in range(y0//TILE,(y1-1)//TILE+1):
                for tx in range(x0//TILE,(x1-1)//TILE+1):
                    key=(tx,ty);a,c,e,f=self.tile_box(key)
                    u,v,z,q=max(a,l),max(c,t),min(e,r),min(f,b)
                    part=self.mask.crop((u-l,v-t,z-l,q-t))
                    if not part.getbbox():continue
                    if key not in self.coverage:
                        self.coverage[key]=Image.new('L',(e-a,f-c))
                        self.pending[key]=self.image.crop((a,c,e,f))
                    tile=self.coverage[key]; region=(u-a,v-c,z-a,q-c)
                    old=tile.crop(region);new=ImageChops.lighter(old,part)
                    if old.tobytes()!=new.tobytes():
                        tile.paste(new,(u-a,v-c));touched.add(key)
        for key in touched:
            self.image.paste(composite(self.pending[key],self.coverage[key],self.color,self.opacity),self.tile_box(key))
        return bool(touched)

    def finish(self):
        if self.pending:
            record=[]
            for key,before in self.pending.items():
                after=self.image.crop(self.tile_box(key))
                if after.tobytes()!=before.tobytes():record.append((key,before,after))
            if record:
                self.serial+=1
                self.undo_stack.append((self.revision,self.serial,record));self.revision=self.serial
                self.redo_stack.clear()
                while len(self.undo_stack)>1 and (len(self.undo_stack)>100 or sum(sum(a.width*a.height*8 for _,a,b in r[2]) for r in self.undo_stack)>HISTORY_BYTES):self.undo_stack.pop(0)
        self.pending={};self.coverage={};self.active=False

    def undo(self):
        self.finish()
        if not self.undo_stack:return False
        r=self.undo_stack.pop()
        for key,a,b in r[2]:self.image.paste(a,self.tile_box(key))
        self.revision=r[0];self.redo_stack.append(r);return True

    def redo(self):
        self.finish()
        if not self.redo_stack:return False
        r=self.redo_stack.pop()
        for key,a,b in r[2]:self.image.paste(b,self.tile_box(key))
        self.revision=r[1];self.undo_stack.append(r);return True

    def preview_dab(self, point, diameter, color, opacity):
        l,t,r,b=brush_box(point,diameter)
        box=(max(0,l),max(0,t),min(self.image.width,r),min(self.image.height,b))
        a,c,e,f=box
        if e<=a or f<=c:return None
        mask=brush_mask(diameter).crop((a-l,c-t,e-l,f-t))
        return box,composite(self.image.crop(box),mask,color,opacity)
