"""The two cleaners that charge in the Bot bays by day stand on cradles 2 and 5 (the map's cradles are numbered 2, 3, 5,
7, 11, 13 and 14), so their chest plates read 2 and 5. This repaints the plate of the Unit 19 and Unit 23 renders on
every frame, leaving every other pixel and the timing as they were. The NPC ids stay cleaner-19 and cleaner-23, so saved
games keep working. Run from the repo root: python3 scripts/cleaner_plates.py"""
from PIL import Image

DARK = (42, 38, 68)  # the plate's digits
GLYPHS = {'2': ['###', '..#', '###', '#..', '###'], '5': ['###', '#..', '###', '..#', '###']}  # the plates' 3x5 font
JOBS = [('assets/portraits/cleaner-19.gif', 'assets/portraits/cleaner-2.gif', '2'),
        ('assets/portraits/cleaner-23.gif', 'assets/portraits/cleaner-5.gif', '5')]


def repaint(src: str, dst: str, digit: str) -> None:
    im = Image.open(src)
    frames, durations = [], []
    for i in range(im.n_frames):
        im.seek(i)
        durations.append(im.info['duration'])
        f = im.convert('RGB')
        old = [(x, y) for x in range(30, 62) for y in range(60, 95) if f.getpixel((x, y)) == DARK]
        x0, y0 = min(x for x, _ in old), min(y for _, y in old)  # the first of the two digits
        plate = f.getpixel((x0 - 1, y0))
        for p in old:
            f.putpixel(p, plate)
        for r, row in enumerate(GLYPHS[digit]):
            for c, ch in enumerate(row):
                if ch == '#':
                    f.putpixel((x0 + 3 + c, y0 + r), DARK)  # one digit sits 3 px right of where two start
        frames.append(f)
    frames[0].save(dst, save_all=True, append_images=frames[1:], duration=durations, loop=im.info.get('loop', 0), disposal=1)


if __name__ == '__main__':
    for job in JOBS:
        repaint(*job)
