# Part of the firestone_autoclicker fork by kodaence-oss (GPL-3.0, based on Marco Sulla's firestone_autoclicker).
"""Reads hero / war machine stats off Firestone screens with OCR and keeps
them in a spreadsheet.

Needs the Tesseract OCR program installed (Windows installer:
https://github.com/UB-Mannheim/tesseract/wiki) and the python packages
pytesseract + openpyxl (installed automatically on first use).

This module never clicks anything: you open the hero / war machine screens
yourself, it only looks.
"""

import csv
import datetime
import importlib
import importlib.util
import json
import re
import shutil
import subprocess
import sys
import time
from collections import Counter
from pathlib import Path

# the layout numbers below were measured on a 1920x1080 game window
BASE_SCALE_REF = 607  # px between "Main" and "Advanced attributes" headers
EQUIP_REF = 358       # px between the "Gear" and "Jewels" column headers


# --------------------------------------------------------------------------
# setup
# --------------------------------------------------------------------------

def ensure_stats_dependencies():
    missing = [
        pip for mod, pip in (("pytesseract", "pytesseract"),
                             ("openpyxl", "openpyxl"))
        if importlib.util.find_spec(mod) is None
    ]

    if missing:
        print(f"Installing {', '.join(missing)}...")

        try:
            subprocess.check_call(
                [sys.executable, "-m", "pip", "install", *missing]
            )
        except (subprocess.CalledProcessError, OSError) as e:
            sys.exit(f"Could not install {missing}: {e}")

        importlib.invalidate_caches()

    import pytesseract

    if shutil.which("tesseract") is None:
        for candidate in (
            r"C:\Program Files\Tesseract-OCR\tesseract.exe",
            r"C:\Program Files (x86)\Tesseract-OCR\tesseract.exe",
            "/opt/homebrew/bin/tesseract",
            "/usr/local/bin/tesseract",
        ):
            if Path(candidate).exists():
                pytesseract.pytesseract.tesseract_cmd = candidate
                break
        else:
            sys.exit(
                "The Tesseract OCR program is not installed. Windows: " +
                "https://github.com/UB-Mannheim/tesseract/wiki  (tick " +
                "'add to PATH'), Linux: apt install tesseract-ocr, " +
                "macOS: brew install tesseract"
            )


# --------------------------------------------------------------------------
# OCR helpers
# --------------------------------------------------------------------------

def _cv():
    import cv2
    import numpy as np
    return cv2, np


def _binary(img, thr, scale, invert=True):
    """Light text -> black on white (invert=True) at a given threshold."""
    cv2, _ = _cv()
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    mode = cv2.THRESH_BINARY_INV if invert else cv2.THRESH_BINARY
    _, b = cv2.threshold(g, thr, 255, mode)
    return cv2.copyMakeBorder(b, 10, 10, 10, 10, cv2.BORDER_CONSTANT, value=255)


def _otsu(img, scale=2):
    cv2, _ = _cv()
    g = cv2.cvtColor(img, cv2.COLOR_BGR2GRAY)
    g = cv2.resize(g, None, fx=scale, fy=scale, interpolation=cv2.INTER_CUBIC)
    g = cv2.createCLAHE(clipLimit=2.0, tileGridSize=(8, 8)).apply(g)
    return g


def ocr_words(img, scale=2):
    """Dark-text OCR of a whole screen. Returns a list of dicts with the
    word text and its box in the ORIGINAL image coordinates."""
    import pytesseract

    data = pytesseract.image_to_data(
        _otsu(img, scale),
        config="--psm 6",
        output_type=pytesseract.Output.DICT,
    )
    words = []

    for i, text in enumerate(data["text"]):
        text = text.strip()

        if not text:
            continue

        words.append({
            "text": text,
            "x": data["left"][i] / scale,
            "y": data["top"][i] / scale,
            "w": data["width"][i] / scale,
            "h": data["height"][i] / scale,
            "line": (data["block_num"][i], data["par_num"][i], data["line_num"][i]),
        })

    return words


def words_text(words):
    lines = {}

    for w in words:
        lines.setdefault(w["line"], []).append(w["text"])

    return "\n".join(" ".join(v) for v in lines.values())


def vote(crop, pattern, thresholds=(150, 165, 180, 195, 210, 225, 240),
         scale=3, psm=7, whitelist=None):
    """OCR one small crop at many thresholds and return the most common
    reading that matches `pattern` (None if nothing matches)."""
    import pytesseract

    if crop is None or crop.size == 0 or min(crop.shape[:2]) < 6:
        return None

    cfg = f"--psm {psm}"

    if whitelist:
        cfg += f" -c tessedit_char_whitelist={whitelist}"

    rx = re.compile(pattern)
    seen = Counter()

    for thr in thresholds:
        for invert in (True,):
            text = pytesseract.image_to_string(
                _binary(crop, thr, scale, invert), config=cfg
            ).strip().replace(" ", "")

            if text and rx.fullmatch(text):
                seen[text] += 1

    return seen.most_common(1)[0][0] if seen else None


def crop(img, cx, cy, half_w, half_h):
    h, w = img.shape[:2]
    x0, x1 = int(max(0, cx - half_w)), int(min(w, cx + half_w))
    y0, y1 = int(max(0, cy - half_h)), int(min(h, cy + half_h))
    return img[y0:y1, x0:x1]


VALUE = r"[+\-]?\d[\d,]*(?:\.\d+)?[A-Za-z%\"']{0,3}"
# no quote characters in the whitelist: they break tesseract's config parsing
VALUE_WL = "0123456789.,%+-abcdefghijklmnopqrstuvwxyzKMBT"


# --------------------------------------------------------------------------
# reading one screen
# --------------------------------------------------------------------------

def _light_words(img, thr=200, scale=2, psm=11):
    import pytesseract

    d = pytesseract.image_to_data(
        _binary(img, thr, scale),
        config=f"--psm {psm}",
        output_type=pytesseract.Output.DICT,
    )
    out = []

    for i, t in enumerate(d["text"]):
        t = t.strip()

        if t:
            out.append({
                "text": t,
                "x": (d["left"][i] - 10) / scale,
                "y": (d["top"][i] - 10) / scale,
                "w": d["width"][i] / scale,
                "h": d["height"][i] / scale,
            })

    return out


def read_identity(img, words):
    """name / level / xp / power of the hero or war machine shown."""
    h, w = img.shape[:2]
    out = {}
    left = _light_words(img[:, : int(w * 0.40)])

    xp = next((t for t in left if re.fullmatch(r"\d{1,6}/\d{1,6}", t["text"])), None)

    if xp:
        cur, mx = xp["text"].split("/")
        out["xp"] = f"{cur}/{mx}"

        out["name"] = vote(
            crop(img, xp["x"] + xp["w"] / 2, xp["y"] - 28, 85, 17),
            r"[A-Z][A-Za-z'\-]{2,}",
            whitelist="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz-",
        )

        lvl = vote(
            crop(img, xp["x"] - 164, xp["y"] + 8, 28, 18),
            r"\d{1,3}", psm=7, whitelist="0123456789",
        )
        out["level"] = int(lvl) if lvl else None

    power_word = next(
        (t for t in left if t["text"].lower().startswith("power")), None
    )

    if power_word:
        p = vote(
            crop(img, power_word["x"] + power_word["w"] + 80,
                 power_word["y"] + 14, 82, 17),
            r"\d{1,3}(?:,\d{3})+", whitelist="0123456789,",
        )
        out["power"] = int(p.replace(",", "")) if p else None

    return out


def _num(text):
    """'7,171,200' -> 7171200 ; leaves game notation like '439.39gg' alone."""
    if text and re.fullmatch(r"\d{1,3}(?:,\d{3})+", text):
        return int(text.replace(",", ""))

    return text


def _phrase_anchors(words):
    """Centres of the 'Main attributes' / 'Advanced attributes' headers."""
    found = []

    for i, wd in enumerate(words):
        if wd["text"].lower().startswith("attrib") and i > 0:
            prev = words[i - 1]

            if abs(prev["y"] - wd["y"]) < 15:
                left = prev["x"]
                kind = "adv" if prev["text"].lower().startswith("adv") else "main"
            else:
                left = wd["x"] - 90
                kind = "main"

            found.append({
                "kind": kind,
                "cx": (left + wd["x"] + wd["w"]) / 2,
                "cy": wd["y"] + wd["h"] / 2,
            })

    mains = [a for a in found if a["kind"] == "main"]
    advs = [a for a in found if a["kind"] == "adv"]

    if not mains and len(found) >= 1:
        found.sort(key=lambda a: a["cx"])
        found[0]["kind"] = "main"
        mains = [found[0]]
        advs = found[1:2]

        for a in advs:
            a["kind"] = "adv"

    return (mains[0] if mains else None), (advs[0] if advs else None)


ROW_DY = (58, 130, 197)


def _label_value(img, words, label_prefix, scale):
    """The value written right of a label like 'Class:'."""
    for wd in words:
        if wd["text"].lower().startswith(label_prefix):
            return vote(
                crop(img, wd["x"] + wd["w"] + 90 * scale,
                     wd["y"] + wd["h"] / 2, 90 * scale, 17 * scale),
                r"[A-Za-z]{3,14}",
                whitelist="ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz",
            )

    return None


def parse_attributes(img, words, text, default_scale=1.0):
    main, adv = _phrase_anchors(words)

    if main is None:
        return {}

    is_hero_info = "class" in text.lower() and "specialization" in text.lower()
    scale = default_scale

    # on the hero info tab the two headers are 607 px apart at 1920x1080
    if is_hero_info and adv is not None and adv["cx"] - main["cx"] > 200:
        scale = max(0.5, min(2.0, (adv["cx"] - main["cx"]) / BASE_SCALE_REF))

    is_wm_bonus = "bonuses affect" in text.lower() or "its crew" in text.lower()
    out = {}

    def cell(cx, cy, hw=62):
        return vote(
            crop(img, cx, cy, hw * scale, 24 * scale),
            VALUE, whitelist=VALUE_WL
        )

    prefix = "wm_bonus_" if is_wm_bonus and not is_hero_info else ""

    for name, dy in zip(("damage", "health", "armor"), ROW_DY):
        out[prefix + name] = cell(main["cx"] + 24 * scale, main["cy"] + dy * scale)

    if is_hero_info and adv is not None:
        cells = {
            "crit_chance": (-88, ROW_DY[0]), "crit_damage": (151, ROW_DY[0]),
            "attack_speed": (-88, ROW_DY[1]), "dodge": (151, ROW_DY[1]),
        }

        for name, (dx, dy) in cells.items():
            out[name] = cell(adv["cx"] + dx * scale, adv["cy"] + dy * scale, 55)

        for key, label in (("class", "class"), ("specialization", "specializ"),
                           ("resource", "resource")):
            out[key] = _label_value(img, words, label, scale)

        # "Attack style:" is two words; the value follows "style:"
        out["attack_style"] = _label_value(img, words, "style", scale)
    elif adv is not None and not is_wm_bonus:
        # war machine: one advanced attribute + a specialization
        out["advanced_1"] = cell(adv["cx"] + 25 * scale, adv["cy"] + ROW_DY[0] * scale, 55)
        out["specialization"] = _label_value(img, words, "specializ", scale)
    elif adv is None and not is_wm_bonus:
        out["specialization"] = _label_value(img, words, "specializ", scale)

    return {k: (_num(v) if isinstance(v, str) else v) for k, v in out.items() if v}


# ---- hero equipment tab ---------------------------------------------------

def _rarity(hsv, ix, iy):
    """Item rarity from the colour of the icon background."""
    import numpy as np

    def cls(hue):
        if 5 <= hue <= 25: return "legendary"   # orange
        if 125 <= hue <= 165: return "epic"     # purple
        if 95 < hue < 125: return "rare"        # blue
        if 35 <= hue <= 85: return "uncommon"   # green
        return None

    votes = Counter()
    points = [(sx * 24, sy * 24) for sx in (-1, 1) for sy in (-1, 1)]
    points += [(-20, -20), (20, -20), (-20, 20), (20, 20),
               (-23, 0), (23, 0), (0, -23), (0, 23)]

    for dx, dy in points:
        x, y = int(ix + dx), int(iy + dy)

        if y < 3 or x < 3:
            continue

        p = hsv[y - 2:y + 3, x - 2:x + 3].reshape(-1, 3)
        p = p[(p[:, 1] > 90) & (p[:, 2] > 90)]

        if len(p):
            c = cls(float(np.median(p[:, 0])))

            if c:
                votes[c] += 1

    return votes.most_common(1)[0][0] if votes else None


def parse_equipment(img, words, default_scale=1.0):
    cv2, _ = _cv()
    hdr = {}

    for wd in words:
        key = wd["text"].lower().rstrip(":")

        if key in ("gear", "jewels", "soulstones") and key not in hdr:
            hdr[key] = wd

    if "gear" not in hdr:
        return {}

    def cx(wd):
        return wd["x"] + wd["w"] / 2

    scale = default_scale

    if "jewels" in hdr:
        scale = max(0.5, min(2.0, (cx(hdr["jewels"]) - cx(hdr["gear"])) / EQUIP_REF))

    gy = hdr["gear"]["y"] + hdr["gear"]["h"] / 2
    hsv = cv2.cvtColor(img, cv2.COLOR_BGR2HSV)
    out = {}

    layout = {  # tier -> (dy, dx offsets)
        3: (137, (-55, 54)), 2: (292, (-109, 0, 108)), 1: (467, (-109, 0, 108))
    }
    columns = (("gear", "gear", (3, 2, 1), 53),
               ("jewels", "jewel", (2, 1), -3),
               ("soulstones", "soulstone", (1,), 1))

    for key, label, tiers, power_dx in columns:
        if key not in hdr:
            continue

        for tier in tiers:
            dy, dxs = layout[tier]

            for slot, dx in enumerate(dxs, 1):
                ix, iy = cx(hdr[key]) + dx * scale, gy + dy * scale
                lvl = vote(
                    crop(img, ix + 14 * scale, iy + 21 * scale, 12 * scale, 13 * scale),
                    r"\d{1,2}", psm=7, whitelist="0123456789",
                )

                if lvl:
                    out[f"{label}_t{tier}_{slot}_level"] = int(lvl)
                    out[f"{label}_t{tier}_{slot}_rarity"] = _rarity(hsv, ix, iy)

        p = vote(
            crop(img, cx(hdr[key]) + power_dx * scale, gy + 545 * scale,
                 90 * scale, 17 * scale),
            r"\d{1,3}(?:,\d{3})+", whitelist="0123456789,",
        )

        if p:
            out[f"{label}_power"] = _num(p)

    return out


# ---- awakening ------------------------------------------------------------

PCT = r"\+?\d{1,3}(?:,\d{3})*(?:\.\d+)?[A-Za-z]{0,2}%"


def parse_awakening(img, words, text, default_scale=1.0):
    h, w = img.shape[:2]
    x0 = int(w * 0.38)
    lw = _light_words(img[:, x0:], thr=210, psm=6)

    for wd in lw:
        wd["x"] += x0

    head = next((wd for wd in lw if wd["text"].lower().startswith("awaken")
                 and any(o["text"].lower().startswith("level")
                         and abs(o["y"] - wd["y"]) < 12 for o in lw)), None)

    if head is None:
        return {}

    line = [o for o in lw if abs(o["y"] - head["y"]) < 12]
    nums = [o for o in line if re.fullmatch(r"\d{1,3}", o["text"])]
    out = {}

    if nums:
        out["awakening_level"] = int(nums[-1]["text"])

    left = min(o["x"] for o in line if o["x"] >= head["x"] - 260)
    right = max(o["x"] + o["w"] for o in line)
    cx, cy = (left + right) / 2, head["y"] + head["h"] / 2
    s = default_scale

    for key, dx in (("awakening_hero_effect", -305), ("awakening_gold_effect", 305)):
        v = vote(crop(img, cx + dx * s, cy + 350 * s, 85 * s, 22 * s),
                 PCT, whitelist="0123456789.,%+KMBT")

        if v:
            out[key] = v if v.startswith("+") else "+" + v

    return out


# ---- enchanting tabs -------------------------------------------------------

def _slug(text, n=48):
    text = re.sub(r"^increases\s+(the\s+)?", "", text.strip(), flags=re.I)
    text = re.sub(r"[^a-z0-9]+", "_", text.lower()).strip("_")
    return text[:n].rstrip("_")


KEYWORDS = ("increases", "damage", "health", "armor", "hero", "heroes",
            "guardians", "war", "machine", "crew", "gold", "earnings", "this", "all")


def _row_description(img, row_y, scale=1.0):
    """Re-read the description of an enchant row: cream text on dark brown
    reads far better with a light-text threshold than in the whole-screen pass.
    Returns lower-case text, or '' when nothing sensible was read."""
    import pytesseract

    h, w = img.shape[:2]
    c = crop(img, w * 0.655, row_y - 58 * scale, w * 0.195, 37 * scale)
    best, best_score = "", 0

    for thr in (165, 185, 205, 225):
        text = pytesseract.image_to_string(_binary(c, thr, 2), config="--psm 6").lower()
        score = sum(k in text for k in KEYWORDS)

        if score > best_score:
            best, best_score = text, score

    return " ".join(best.split())


def _canonical_key(section, desc):
    stats = re.findall(r"damage|health|armor", desc)
    stats = list(dict.fromkeys(stats))

    if section == "jewel" or "war machine" in desc or (
        "machine" in desc and "crew" in desc
    ):
        scope = "war_machine"
    elif "guardian" in desc:
        scope = "all_heroes_guardians"
    elif "all heroes" in desc:
        scope = "all_heroes"
    elif "this hero" in desc:
        scope = "this_hero"
    else:
        scope = None

    if not stats and "gold" in desc:
        return f"{section}_ench_gold_earnings"

    if stats and scope:
        return f"{section}_ench_{'_'.join(stats)}_{scope}"

    return None


def parse_enchant(img, words, section, default_scale=1.0):
    lines = {}

    for wd in words:
        lines.setdefault(wd["line"], []).append(wd)

    ordered = sorted(
        ((sum(w["y"] for w in ws) / len(ws), " ".join(w["text"] for w in ws), ws)
         for ws in lines.values()),
        key=lambda t: t[0],
    )

    rows, pending = [], []

    for y, line, line_words in ordered:
        if re.search(r"effect", line, re.I) and len(re.findall(PCT, line)) >= 2:
            vals = re.findall(PCT, line)
            boxes = [wd for wd in line_words
                     if re.fullmatch(r"[+\-]?[\d.,]+[A-Za-z]{0,2}%", wd["text"])]

            # the whole-screen pass confuses digits (1,600 -> 1,400): read each
            # value again on its own
            if len(boxes) >= 2:
                for i, box in enumerate(boxes[:2]):
                    again = vote(
                        crop(img, box["x"] + box["w"] / 2, box["y"] + box["h"] / 2,
                             box["w"] / 2 + 14, box["h"] / 2 + 9),
                        PCT, whitelist="0123456789.,%+",
                    )

                    if again:
                        vals[i] = again if again.startswith("+") else "+" + again

            # the green "next" value sometimes loses a comma: it must be bigger
            # than the current one, otherwise read it again more carefully
            def _n(v):
                try:
                    return float(re.sub(r"[^\d.]", "", v))
                except ValueError:
                    return 0.0
            
            if len(boxes) >= 2 and _n(vals[1]) <= _n(vals[0]):
                box = boxes[1]
                
                for pad in (22, 30, 16):
                    again = vote(
                        crop(img, box["x"] + box["w"] / 2 + 6, 
                             box["y"] + box["h"] / 2, box["w"] / 2 + pad, 
                             box["h"] / 2 + 10),
                        PCT, whitelist="0123456789.,%+",
                        thresholds=(90, 105, 120, 135, 150, 165, 180, 195),
                    )
                    
                    if again:
                        again = again if again.startswith("+") else "+" + again
                        
                        if _n(again) > _n(vals[0]):
                            vals[1] = again
                            break
            
            desc = " ".join(pending)
            m = re.search(r"Increases.*", desc, re.I)
            rows.append({"desc": (m.group(0) if m else desc).strip(),
                         "cur": vals[0], "next": vals[1], "y": y,
                         "needs_rarity": False})
            pending = []
        elif re.search(r"requires\s+higher", line, re.I) and rows:
            rows[-1]["needs_rarity"] = True
        elif re.search(r"increases|damage|health|armor|guardians|crew|war machine",
                       line, re.I) and "enchant" not in line.lower()[:7]:
            pending.append(re.sub(r"^\W+", "", line))
        else:
            pending = pending[-1:] if pending else []

    enchants = [wd for wd in words if wd["text"].lower().startswith("enchant")
                and wd["text"].lower() != "enchanting"]
    out = {}

    for row in rows:
        if not row["desc"]:
            continue

        better = _canonical_key(section, _row_description(img, row["y"], default_scale))
        base = better or f"{section}_ench_{_slug(row['desc'])}"
        out[base] = row["cur"]
        out[base + "_next"] = row["next"]

        if row["needs_rarity"]:
            out[base + "_needs_higher_rarity"] = "yes"

        near = [e for e in enchants if abs((e["y"] + 55 * default_scale) - row["y"]) < 40]

        if near:
            e = near[0]
            cost = vote(
                crop(img, e["x"] + e["w"] / 2 + 30 * default_scale,
                     e["y"] + 40 * default_scale, 55 * default_scale, 18 * default_scale),
                r"\d{1,3}(?:,\d{3})*", whitelist="0123456789,",
            )

            if cost:
                out[base + "_cost"] = _num(cost)

    return out


# ---- war machine upgrades ---------------------------------------------------

def parse_wm_upgrades(img, words, text, default_scale=1.0):
    h, w = img.shape[:2]
    s = default_scale
    out = {}

    ups = sorted((wd for wd in words if wd["text"].lower().startswith("upgrade")
                  and wd["y"] > h * 0.4 and wd["text"].lower() != "upgrades"),
                 key=lambda wd: wd["x"])

    for name, wd in zip(("damage", "health", "armor"), ups[:3]):
        ucx = wd["x"] + wd["w"] / 2 + 23 * s
        ucy = wd["y"] + wd["h"] / 2

        lv = vote(crop(img, ucx + 66 * s, ucy - 161 * s, 58 * s, 17 * s),
                  r"\d{1,3}/\d{1,3}", whitelist="0123456789/")

        if lv:
            cur, mx = lv.split("/")
            out[f"upgrade_{name}_level"] = int(cur)
            out[f"upgrade_{name}_max"] = int(mx)

        bonus = vote(crop(img, ucx, ucy - 74 * s, 78 * s, 20 * s),
                     r"\+?[\d,]+\.\d+%", whitelist="0123456789.,%+")

        if bonus:
            out[f"upgrade_{name}_bonus"] = bonus if bonus.startswith("+") else "+" + bonus

        cost = vote(crop(img, ucx + 25 * s, ucy + 51 * s, 60 * s, 18 * s),
                    r"\d{2,5}", whitelist="0123456789")

        if cost:
            out[f"upgrade_{name}_cost"] = int(cost)

    m = re.search(r"Total\s+levels:?\s*(\d+)", text, re.I)

    if m:
        out["total_levels"] = int(m.group(1))

    m = re.search(r"Milestone\s+effect:?[^\d]*([\d.,]+[A-Za-z]?%)", text, re.I)

    if m:
        out["milestone_effect"] = m.group(1)

    m = re.search(r"Next\s+milestone.*?Total\s+levels\s*(\d+)", text, re.I | re.S)

    if m:
        out["next_milestone_levels"] = int(m.group(1))

    bp = vote(crop(img, w - 250 * s, 33 * s, 50 * s, 20 * s),
              r"\d{1,6}", whitelist="0123456789")

    if bp:
        out["blueprints"] = int(bp)

    return out


def parse_wm_roster(img, default_scale=1.0):
    """The row of war machine tiles at the bottom: their levels."""
    h = img.shape[0]
    s = default_scale
    levels = []

    for k in range(9):
        v = vote(
            crop(img, (285 + 142 * k) * s, h - 21 * s, 24 * s, 14 * s),
            r"\d{1,3}", psm=7, whitelist="0123456789",
        )
        levels.append(int(v) if v else None)

    return levels if sum(v is not None for v in levels) >= 3 else None


# --------------------------------------------------------------------------
# putting a screen together
# --------------------------------------------------------------------------

def read_screen(img, default_scale=1.0):
    """Returns None when the screen is not a hero / war machine screen, else
    {"entity", "type", "screens": [...], "fields": {...}, "roster": [...]}"""
    words = ocr_words(img)
    text = words_text(words)
    low = text.lower()

    screens = []
    fields = {}

    is_wm = "blueprint" in low or (
        "attributes" in low and "class" not in low
        and "bonuses affect" not in low and "specializ" in low
    )

    title = None

    for sec in ("gear", "jewel", "soulstone"):
        if re.search(sec + r"\s+enchant", low):
            title = sec

    if title:
        screens.append(f"{title} enchanting")
        fields.update(parse_enchant(img, words, title, default_scale))
    elif "hero equipment" in low or ("jewels" in low and "soulstones" in low):
        screens.append("equipment")
        fields.update(parse_equipment(img, words, default_scale))

    if "blueprint" in low:
        screens.append("war machine upgrades")
        fields.update(parse_wm_upgrades(img, words, text, default_scale))

    if "attributes" in low and (
        "specializ" in low or "bonuses affect" in low or "its crew" in low
    ):
        a = parse_attributes(img, words, text, default_scale)

        if a:
            screens.append("attributes")
            fields.update(a)

    if "awakening" in low:
        a = parse_awakening(img, words, text, default_scale)

        if a:
            screens.append("awakening")
            fields.update(a)

    if not screens:
        return None

    ident = read_identity(img, words)
    name = ident.pop("name", None)

    if not name:
        return None

    fields.update({k: v for k, v in ident.items() if v is not None})
    result = {"entity": name, "type": "War machine" if is_wm else "Hero",
              "screens": screens, "fields": fields}

    if "war machine upgrades" in screens:
        result["roster"] = parse_wm_roster(img, default_scale)

    return result


# --------------------------------------------------------------------------
# storage: json (latest values) + csv (history) + xlsx (what you open)
# --------------------------------------------------------------------------

FIELD_ORDER = [
    "level", "xp", "power", "class", "specialization", "attack_style",
    "resource", "damage", "health", "armor", "crit_chance", "crit_damage",
    "attack_speed", "dodge", "advanced_1", "wm_bonus_damage", "wm_bonus_health",
    "wm_bonus_armor", "awakening_level", "awakening_hero_effect",
    "awakening_gold_effect", "gear_power", "jewel_power", "soulstone_power",
    "total_levels", "milestone_effect", "next_milestone_levels", "blueprints",
]


def _pretty(field):
    return field.replace("_ench_", " enchant: ").replace("_", " ").capitalize()


def _sort_fields(fields):
    known = [f for f in FIELD_ORDER if f in fields]
    rest = sorted(f for f in fields if f not in FIELD_ORDER)
    return known + rest


class StatsStore:
    def __init__(self, folder, xlsx_name="firestone_stats.xlsx"):
        self.folder = Path(folder)
        self.json_path = self.folder / "firestone_stats.json"
        self.history_path = self.folder / "firestone_stats_history.csv"
        self.xlsx_path = self.folder / xlsx_name
        self.data = {}

        if self.json_path.exists():
            try:
                self.data = json.loads(self.json_path.read_text(encoding="utf-8"))
            except ValueError:
                self.data = {}

    def update(self, result):
        """Merge a read_screen() result. Returns the list of changed fields."""
        now = datetime.datetime.now().isoformat(timespec="seconds")
        changed = []

        updates = [(result["type"], result["entity"], result["fields"])]

        if result.get("roster"):
            updates.append((
                "War machine", "(roster)",
                {f"slot_{i}_level": v for i, v in enumerate(result["roster"], 1)
                 if v is not None},
            ))

        for kind, entity, fields in updates:
            row = self.data.setdefault(kind, {}).setdefault(entity, {})

            for key, value in fields.items():
                if row.get(key) != value:
                    changed.append((kind, entity, key, value))
                    row[key] = value

            if any(c[1] == entity and c[0] == kind for c in changed):
                row["_updated"] = now

        if changed:
            self._save(now, changed)

        return changed

    def _save(self, now, changed):
        self.folder.mkdir(parents=True, exist_ok=True)
        self.json_path.write_text(json.dumps(self.data, indent=1), encoding="utf-8")
        new = not self.history_path.exists()

        with open(self.history_path, "a", newline="", encoding="utf-8") as f:
            w = csv.writer(f)

            if new:
                w.writerow(["timestamp", "type", "name", "field", "value"])

            for kind, entity, key, value in changed:
                w.writerow([now, kind, entity, key, value])

        self.export_xlsx()

    def export_xlsx(self):
        from openpyxl import Workbook
        from openpyxl.styles import Alignment, Font, PatternFill
        from openpyxl.utils import get_column_letter

        wb = Workbook()
        wb.remove(wb.active)
        head_fill = PatternFill("solid", fgColor="5B3A1E")
        head_font = Font(bold=True, color="FFFFFF")

        for kind, sheet in (("Hero", "Heroes"), ("War machine", "War machines")):
            ws = wb.create_sheet(sheet)
            rows = self.data.get(kind, {})
            fields = set()

            for r in rows.values():
                fields.update(k for k in r if not k.startswith("_"))

            cols = _sort_fields(fields)
            ws.append([kind, "Last updated"] + [_pretty(c) for c in cols])

            for name in sorted(rows):
                r = rows[name]
                ws.append([name, r.get("_updated", "")] + [r.get(c) for c in cols])

            self._style(ws, head_fill, head_font, Alignment, get_column_letter)

        ws = wb.create_sheet("History")
        ws.append(["Timestamp", "Type", "Name", "Field", "Value"])

        if self.history_path.exists():
            with open(self.history_path, newline="", encoding="utf-8") as f:
                for i, row in enumerate(csv.reader(f)):
                    if i:
                        ws.append(row)

        self._style(ws, head_fill, head_font, Alignment, get_column_letter)

        tmp = self.xlsx_path.with_suffix(".tmp.xlsx")
        wb.save(tmp)

        try:
            tmp.replace(self.xlsx_path)
        except PermissionError:
            print(f"Close {self.xlsx_path.name} in Excel to update it "
                  f"(data is safe in {self.json_path.name}); saved as {tmp.name}")

    @staticmethod
    def _style(ws, fill, font, Alignment, letter):
        for cell in ws[1]:
            cell.fill, cell.font = fill, font
            cell.alignment = Alignment(wrap_text=True, vertical="center")

        ws.freeze_panes = "B2"

        for i, col in enumerate(ws.columns, 1):
            width = max(len(str(c.value)) if c.value is not None else 0 for c in col)
            ws.column_dimensions[letter(i)].width = min(max(10, width + 2), 34)


def load_image(path):
    cv2, _ = _cv()
    img = cv2.imread(str(path))

    if img is None:
        raise ValueError(f"cannot read image {path}")

    return img


def summarize(result, changed):
    names = ", ".join(result["screens"])
    return (f"{result['type']} {result['entity']} [{names}]: "
            f"{len(changed)} new/changed values")
