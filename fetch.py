"""يقرأ صورة اليوم من تقويم الهادي ويحفظ البيانات في data.json
التشغيل:  python fetch.py               (اليوم بتوقيت البحرين)
للتجربة:  python fetch.py --image x.jpg --date 2026-12-03
"""
import argparse, datetime as dt, difflib, io, json, re, urllib.request
from PIL import Image, ImageOps
import pytesseract
import os

# مسار Tesseract على ويندوز (على GitHub يشتغل بدونه)
WIN = r"C:\Program Files\Tesseract-OCR\tesseract.exe"
if os.path.exists(WIN):
    pytesseract.pytesseract.tesseract_cmd = WIN

URL = "https://www.taqweemalhadee.com/Taqweem/Date/Date{n}.jpg"
BAHRAIN = dt.timezone(dt.timedelta(hours=3))
DAYS = ["الإثنين", "الثلاثاء", "الأربعاء", "الخميس", "الجمعة", "السبت", "الأحد"]

MONTHS = ["محرم", "صفر", "ربيع الأول", "ربيع الآخر", "جمادى الأولى", "جمادى الآخرة",
          "رجب", "شعبان", "شهر رمضان", "شوال", "ذو القعدة", "ذو الحجة"]

# أماكن الحقول كنسبة من أبعاد الصورة: (يسار، أعلى، يمين، أسفل)
# إذا كان تصميم صورة الموقع مختلف، عدّل هذه الأرقام فقط
W, H = 1280, 720
def box(l, t, r, b): return (l / W, t / H, r / W, b / H)

TIMES = {  # الاسم: (المكان، أقل ساعة، أعلى ساعة) بنظام 12 ساعة
    "fajr":    (box(1010, 515, 1145, 565), (3, 5)),
    "sunrise": (box(832, 515, 970, 565),   (4, 6)),
    "dhuhr":   (box(654, 515, 793, 565),   (11, 12)),
    "asr":     (box(477, 515, 615, 565),   (2, 4)),
    "maghrib": (box(300, 515, 437, 565),   (4, 7)),
    "isha":    (box(123, 515, 262, 565),   (5, 8)),
}
HIJRI_DAY = box(560, 170, 780, 295)
HIJRI_MONTH = box(500, 345, 800, 400)
EVENT = box(160, 592, 1140, 632)

def ocr(img, b, lang="eng", chars=None):
    w, h = img.size
    c = img.crop((int(b[0]*w), int(b[1]*h), int(b[2]*w), int(b[3]*h)))
    c = c.resize((c.width*3, c.height*3), Image.LANCZOS)
    c = ImageOps.expand(c, border=30, fill=c.getpixel((0, 0)))
    cfg = "--psm 7" + (f" -c tessedit_char_whitelist={chars}" if chars else "")
    return pytesseract.image_to_string(c, lang=lang, config=cfg).strip()

def read_hijri_day(img):
    """يقص حول الرقم بالضبط ويصوّت بين عدة طرق قراءة"""
    w, h = img.size
    b = HIJRI_DAY
    c = img.crop((int(b[0]*w), int(b[1]*h), int(b[2]*w), int(b[3]*h)))
    c = c.point(lambda p: 0 if p < 90 else 255)  # الرقم أسود والخلفية رمادية
    bbox = ImageOps.invert(c).getbbox()
    if not bbox:
        return ""
    c = ImageOps.expand(c.crop(bbox), border=25, fill=255)
    votes = []
    for scale in (1, 2):
        big = c.resize((c.width*scale, c.height*scale), Image.LANCZOS)
        for psm in (7, 8, 6, 13, 10):
            t = pytesseract.image_to_string(big, config=f"--psm {psm} -c tessedit_char_whitelist=0123456789").strip()
            if t.isdigit() and 1 <= int(t) <= 30:
                votes.append(t)
    return max(votes, key=votes.count) if votes else ""

def parse(img, date):
    img = img.convert("L")
    times, errors = {}, []
    for name, (b, (lo, hi)) in TIMES.items():
        raw = ocr(img, b, chars="0123456789:")
        m = re.fullmatch(r"(\d{1,2}):([0-5]\d)", raw)
        if m and lo <= int(m[1]) <= hi:
            times[name] = raw
        else:
            errors.append(f"{name}: '{raw}'")
    if errors:  # لا ننشر وقت صلاة مشكوك فيه
        raise ValueError("قراءة غير صحيحة -> " + ", ".join(errors))
    month = difflib.get_close_matches(ocr(img, HIJRI_MONTH, "ara"), MONTHS, n=1, cutoff=0.6)
    day = read_hijri_day(img)
    if not month or not day:
        raise ValueError(f"تعذرت قراءة التاريخ الهجري (اليوم '{day}' الشهر {month})")
    return {
        "date": date.isoformat(),
        "weekday": DAYS[date.weekday()],
        "hijri_day": day,
        "hijri_month": month[0],
        "event": ocr(img, EVENT, "ara"),
        "times": times,
    }

def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--image")
    ap.add_argument("--date")
    a = ap.parse_args()
    date = dt.date.fromisoformat(a.date) if a.date else dt.datetime.now(BAHRAIN).date()
    n = date.timetuple().tm_yday  # 3 ديسمبر 2026 = 337
    if a.image:
        raw = open(a.image, "rb").read()
    else:
        req = urllib.request.Request(URL.format(n=n), headers={"User-Agent": "Mozilla/5.0"})
        raw = urllib.request.urlopen(req, timeout=30).read()
    img = Image.open(io.BytesIO(raw))
    data = parse(img, date)
    img.convert("RGB").save("today.jpg")
    with open("data.json", "w", encoding="utf-8") as f:
        json.dump(data, f, ensure_ascii=False, indent=2)
    print(json.dumps(data, ensure_ascii=False, indent=2))

if __name__ == "__main__":
    main()
