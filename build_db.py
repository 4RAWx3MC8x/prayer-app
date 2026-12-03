"""يبني قاعدة بيانات من صور التقويم
  python build_db.py 2026-12-01 2026-12-31
الناتج: prayer.db + data.json (للموقع) + مجلد images + failed.txt
الصور المحمّلة ما تنحمّل مرة ثانية.
"""
import datetime as dt, json, pathlib, sqlite3, sys, time, urllib.request
from PIL import Image, ImageOps
import pytesseract
from fetch import URL, TIMES, parse, ocr, box

GREG_DAY = box(158, 180, 440, 300)
GREG_YEAR = box(163, 390, 260, 425)
IMAGES = pathlib.Path("images")

def read_day(g, expected):
    """يقص حول الرقم الأبيض بالضبط، ويجرب أكثر من طريقة قراءة"""
    w, h = g.size
    c = g.crop((int(GREG_DAY[0]*w), int(GREG_DAY[1]*h), int(GREG_DAY[2]*w), int(GREG_DAY[3]*h)))
    c = c.point(lambda p: 0 if p > 150 else 255)  # رقم أسود على أبيض
    bbox = ImageOps.invert(c).getbbox()
    if not bbox:
        return ""
    c = ImageOps.expand(c.crop(bbox), border=25, fill=255)
    c = c.resize((c.width*2, c.height*2), Image.LANCZOS)
    seen = []
    for psm in (7, 8, 6, 13, 10):
        t = pytesseract.image_to_string(c, config=f"--psm {psm} -c tessedit_char_whitelist=0123456789").strip()
        if t == expected:
            return t
        seen.append(t)
    return next((t for t in seen if t), "")

def check_date(img, date):
    g = img.convert("L")
    day = read_day(g, str(date.day))
    year = ocr(g, GREG_YEAR, chars="0123456789")
    if (day, year) != (str(date.day), str(date.year)):
        raise ValueError(f"تاريخ الصورة لا يطابق (قرأ يوم '{day}' سنة '{year}')")

def get_image(date):
    path = IMAGES / f"{date.isoformat()}.jpg"
    if not path.exists():
        url = URL.format(n=date.timetuple().tm_yday)
        req = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0"})
        raw = urllib.request.urlopen(req, timeout=30).read()
        path.write_bytes(raw)
        time.sleep(1)  # حتى لا نضغط على الموقع
    return path

def main(start, end):
    IMAGES.mkdir(exist_ok=True)
    db = sqlite3.connect("prayer.db")
    cols = ["date", "weekday", "hijri_day", "hijri_month", "event", *TIMES]
    db.execute(f"CREATE TABLE IF NOT EXISTS days (date TEXT PRIMARY KEY, {', '.join(cols[1:])})")
    failed, date = [], start
    while date <= end:
        path = None
        try:
            path = get_image(date)
            with Image.open(path) as img:
                check_date(img, date)
                d = parse(img, date)
            row = {**d, **d.pop("times")}
            db.execute(f"INSERT OR REPLACE INTO days ({', '.join(cols)}) VALUES ({', '.join('?'*len(cols))})",
                       [row[c] for c in cols])
            db.commit()
            print("OK  ", date)
        except Exception as e:
            if path: path.unlink(missing_ok=True)  # نعيد تحميلها المرة الجاية
            failed.append(f"{date}: {e}")
            print("FAIL", date, e)
        date += dt.timedelta(days=1)

    db.row_factory = sqlite3.Row
    out = {r["date"]: dict(r) for r in db.execute("SELECT * FROM days ORDER BY date")}
    pathlib.Path("data.json").write_text(json.dumps(out, ensure_ascii=False), encoding="utf-8")
    # فحص التسلسل: اليوم الهجري لازم يزيد واحد، أو يرجع 1 بعد 29 أو 30
    prev = None
    for key, r in out.items():
        cur = (dt.date.fromisoformat(key), int(r["hijri_day"]))
        if prev and (cur[0] - prev[0]).days == 1:
            if not (cur[1] == prev[1] + 1 or (cur[1] == 1 and prev[1] >= 29)):
                print("راجع التاريخ الهجري:", prev[0], prev[1], "->", cur[0], cur[1])
        prev = cur
    pathlib.Path("failed.txt").write_text("\n".join(failed), encoding="utf-8")
    if failed and len(failed) == (end - start).days + 1:
        sys.exit("كل الأيام فشلت")  # تظهر المهمة حمراء في GitHub
    print(f"المحفوظ: {len(out)} | الفاشل: {len(failed)}")

if __name__ == "__main__":
    if len(sys.argv) != 3:
        sys.exit("الاستخدام: python build_db.py 2026-12-01 2026-12-31")
    main(*map(dt.date.fromisoformat, sys.argv[1:]))
