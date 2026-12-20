# Part of the firestone_autoclicker fork by kodaence-oss (GPL-3.0, based on Marco Sulla's firestone_autoclicker).
"""Finds out how much bigger (or smaller) your game looks on screen than the 
pictures in image/ were made, so the script can resize them to fit.

Show the game's MAIN screen (the one with the guild icon and the advice 
icons on the left), then run:  python firestone.py --auto-scale
"""

import re
import statistics
from pathlib import Path

# always tried (when they exist) + every image whose name ends with _advice
ALWAYS = ("guild", "exit_guild", "close_buy", "upgrade", "start", "claim_green")
MIN_SCORE = 0.78


def _gray(img):
    import cv2
    return cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)


def _best_scale(screen, template):
    import cv2
    
    def score(s):
        t = cv2.resize(template, None, fx=s, fy=s, 
                       interpolation=cv2.INTER_AREA if s < 1 else cv2.INTER_CUBIC)
        h, w = t.shape
        
        if h < 12 or w < 12 or h >= screen.shape[0] or w >= screen.shape[1]:
            return -1.0
        
        return float(cv2.matchTemplate(screen, t, cv2.TM_CCOEFF_NORMED).max())
    
    coarse = [round(0.6 + 0.1 * i, 2) for i in range(16)]       # 0.6 .. 2.1
    top = max(coarse, key=score)
    fine = [round(top - 0.08 + 0.02 * i, 2) for i in range(9)]
    best = max(fine, key=score)
    return best, score(best)


def estimate_image_scale(screen_bgr, image_dir, names=None, image_ext=".png"):
    """Returns (consensus_scale_or_None, [(name, score, scale), ...])."""
    import cv2
    
    image_dir = Path(image_dir)
    
    if names is None:
        names = [n for n in ALWAYS if (image_dir / (n + image_ext)).exists()]
        names += sorted(p.stem for p in image_dir.glob("*_advice" + image_ext))
    
    screen = _gray(screen_bgr)
    results = []
    
    for name in names:
        img = cv2.imread(str(image_dir / (name + image_ext)))
        
        if img is None:
            continue
        
        template = _gray(img)
        
        if template.std() < 8:      # flat picture, matches anything
            continue
        
        scale, sc = _best_scale(screen, template)
        results.append((name, sc, scale))
    
    results.sort(key=lambda r: -r[1])
    good = [r for r in results if r[1] >= MIN_SCORE]
    
    if len(good) < 2:
        return None, results
    
    median = statistics.median(r[2] for r in good)
    agree = [r for r in good if abs(r[2] - median) <= 0.05]
    
    if len(agree) < 2:
        return None, results
    
    return round(statistics.mean(r[2] for r in agree), 2), results


def write_ini_value(ini_path, section, key, value):
    """Set key = value inside [section], keeping the comments of the file."""
    path = Path(ini_path)
    text = path.read_text(encoding="utf-8")
    nl = "\r\n" if "\r\n" in text else "\n"
    m = re.search(rf"^\[{re.escape(section)}\][^\n]*$", text, re.M)
    
    if not m:
        path.write_text(f"[{section}]{nl}{key} = {value}{nl}{nl}" + text, encoding="utf-8")
        return
    
    nxt = re.search(r"^\[", text[m.end():], re.M)
    end = m.end() + nxt.start() if nxt else len(text)
    block = text[m.end():end]
    pattern = re.compile(rf"^{re.escape(key)}\s*=.*$", re.M)
    
    if pattern.search(block):
        block = pattern.sub(f"{key} = {value}", block, count=1)
    else:
        block = f"{nl}{key} = {value}" + block
    
    path.write_text(text[:m.end()] + block + text[end:], encoding="utf-8")


def refresh_template(screen_bgr, image_path, scale, min_score=0.8, backup_suffix="_original", 
                     skip_if_above=None):
    """Cut a fresh copy of `image_path` out of the live screen.

    The picture is looked for at `scale`; where it is found (score >= min_score) 
    that piece of the screen is stored, shrunk back to the size the other images 
    have (the script enlarges them again by `scale` when it searches).
    Returns (score_before, score_after) or None when it was not found."""
    import cv2
    import shutil
    
    image_path = Path(image_path)
    old = cv2.imread(str(image_path), cv2.IMREAD_COLOR)
    
    if old is None:
        return None
    
    h, w = old.shape[:2]
    big = cv2.resize(old, (max(1, round(w * scale)), max(1, round(h * scale))),
                     interpolation=cv2.INTER_LANCZOS4 if scale > 1 else cv2.INTER_AREA)
    res = cv2.matchTemplate(screen_bgr, big, cv2.TM_CCOEFF_NORMED)
    _, before, _, (x, y) = cv2.minMaxLoc(res)
    
    if before < min_score:
        return None
    
    if skip_if_above is not None and before >= skip_if_above:
        return float(before), float(before)
    
    piece = screen_bgr[y:y + big.shape[0], x:x + big.shape[1]]
    stored = cv2.resize(piece, (w, h), interpolation=cv2.INTER_AREA)
    
    # what the script will search with after saving
    again = cv2.resize(stored, (big.shape[1], big.shape[0]), 
                       interpolation=cv2.INTER_LANCZOS4 if scale > 1 else cv2.INTER_AREA)
    after = float(cv2.matchTemplate(screen_bgr, again, cv2.TM_CCOEFF_NORMED).max())
    
    backup = image_path.with_name(image_path.stem + backup_suffix + image_path.suffix)
    
    if not backup.exists():
        shutil.copy(image_path, backup)
    
    cv2.imwrite(str(image_path), stored)
    return float(before), after
