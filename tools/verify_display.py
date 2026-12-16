"""Compare the app-only Retina capture against the 2x source cache."""
from pathlib import Path
from PIL import Image, ImageStat, ImageChops

folder = Path.home()/'Library/Application Support/弗糯糯/A01-check'
frames = {}
for index in (0,1,53,75,79,118,119,120):
    image = Image.open(folder/f'{index:03}.png').convert('RGBA')
    ref = Image.open(f'work/idle/{index%120:03}.webp').convert('RGBA')
    assert image.size == (368,400)
    assert image.getchannel('A').tobytes() == ref.getchannel('A').tobytes()
    assert image.getpixel((0,0))[3] == 0
    frames[index] = image
feet = [im.crop((0,324,368,400)).tobytes() for im in frames.values()]
assert len(set(feet)) == 1 and frames[0].tobytes() == frames[120].tobytes()
for bg in (0,128,255):
    matte = Image.new('RGBA',image.size,(bg,bg,bg,255))
    rgb = {i: Image.alpha_composite(matte,f).convert('RGB') for i,f in frames.items()}
    speeds = []
    for i,j in [(118,119),(119,120),(0,1)]:
        diff = ImageChops.difference(rgb[i],rgb[j])
        peak = max(x[1] for x in diff.getextrema())
        mean = sum(ImageStat.Stat(diff).mean)/3
        print(bg,i,j,round(mean,5),peak)
        speeds.append(mean)
    # The new loop passes the rest anchor in motion. Check for a spike,
    # pause or reversal by predicting the seam from its neighbours.
    assert min(speeds)>0 and max(speeds)/min(speeds) < 1.2
    residual = ImageChops.difference(rgb[0], Image.blend(rgb[119],rgb[1],.5))
    acceleration = max(x[1] for x in residual.getextrema())
    print('seam residual', acceleration)
    assert acceleration <= 10
print('OK')
