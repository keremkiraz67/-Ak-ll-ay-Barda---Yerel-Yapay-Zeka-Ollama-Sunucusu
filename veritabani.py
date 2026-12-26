import json
import time
from pathlib import Path

DB_YOL = Path(__file__).resolve().parent / "acb_veritabani.json"

def db_oku():
    if DB_YOL.exists():
        try:
            return json.loads(DB_YOL.read_text(encoding="utf-8"))
        except Exception:
            pass
    return {"oyunlar": [], "bilinenler": {}}

def kayit_ekle(nesne, bildi, gecmis):
    veri = db_oku()
    ad = nesne.strip().capitalize()
    veri["oyunlar"].append({
        "tarih": time.strftime("%Y-%m-%d %H:%M"),
        "nesne": ad,
        "bildi": bildi,
        "soru_sayisi": len(gecmis)
    })
    if ad:
        veri["bilinenler"][ad] = gecmis[-10:]
    DB_YOL.write_text(json.dumps(veri, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"[VERITABANI] Kaydedildi -> {ad} ({'BILDIM' if bildi else 'BILEMEDIM'})")

def bilinen_listesi():
    veri = db_oku()
    liste = list(veri.get("bilinenler", {}).keys())
    return ", ".join(liste[-25:]) if liste else "Henuz kayit yok"
