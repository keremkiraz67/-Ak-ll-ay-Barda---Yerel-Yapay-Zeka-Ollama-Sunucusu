import json
import os
import tempfile
import threading
import time
from pathlib import Path

DB_YOL = Path(__file__).resolve().parent / "acb_veritabani.json"
MAX_DB_BYTES = 16 * 1024 * 1024
_DB_LOCK = threading.Lock()


class VeritabaniHatasi(Exception):
    pass


def db_oku():
    try:
        with DB_YOL.open("rb") as dosya:
            ham = dosya.read(MAX_DB_BYTES + 1)
    except FileNotFoundError:
        return {"oyunlar": [], "bilinenler": {}}
    except OSError as hata:
        raise VeritabaniHatasi("Veritabani okunamadi") from hata

    if len(ham) > MAX_DB_BYTES:
        raise VeritabaniHatasi("Veritabani boyut sinirini asti")
    try:
        veri = json.loads(ham.decode("utf-8"))
    except (ValueError, RecursionError) as hata:
        raise VeritabaniHatasi("Veritabani JSON verisi gecersiz") from hata
    if (
        not isinstance(veri, dict)
        or not isinstance(veri.get("oyunlar"), list)
        or not isinstance(veri.get("bilinenler"), dict)
        or not all(isinstance(oyun, dict) for oyun in veri["oyunlar"])
        or not all(
            isinstance(gecmis, list) and all(isinstance(soru, str) for soru in gecmis)
            for gecmis in veri["bilinenler"].values()
        )
    ):
        raise VeritabaniHatasi("Veritabani yapisi gecersiz")
    return veri


def kayit_ekle(nesne, bildi, gecmis):
    with _DB_LOCK:
        veri = db_oku()
        ad = nesne.strip()
        veri["oyunlar"].append({
            "tarih": time.strftime("%Y-%m-%d %H:%M"),
            "nesne": ad,
            "bildi": bildi,
            "soru_sayisi": len(gecmis),
        })
        if bildi and ad:
            veri["bilinenler"].pop(ad, None)
            veri["bilinenler"][ad] = gecmis[-10:]

        gecici_yol = None
        try:
            icerik = json.dumps(veri, ensure_ascii=False, indent=2, allow_nan=False).encode("utf-8")
            if len(icerik) > MAX_DB_BYTES:
                raise VeritabaniHatasi("Veritabani boyut sinirina ulasti")
            with tempfile.NamedTemporaryFile(dir=DB_YOL.parent, delete=False) as dosya:
                gecici_yol = Path(dosya.name)
                dosya.write(icerik)
                dosya.flush()
                os.fsync(dosya.fileno())
            gecici_yol.replace(DB_YOL)
            gecici_yol = None
        except (OSError, ValueError, RecursionError) as hata:
            raise VeritabaniHatasi("Veritabani kaydedilemedi") from hata
        finally:
            if gecici_yol is not None:
                try:
                    gecici_yol.unlink(missing_ok=True)
                except OSError:
                    pass


def bilinen_listesi():
    veri = db_oku()
    liste = [
        ad[:160] for ad in list(veri["bilinenler"])[-25:]
        if not ad.startswith("Bilinmeyen (")
    ]
    return ", ".join(liste) if liste else "Henuz kayit yok"
