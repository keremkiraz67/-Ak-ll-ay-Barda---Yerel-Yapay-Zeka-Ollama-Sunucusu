from dataclasses import dataclass, field
from http.client import HTTPException
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from itertools import count
from pathlib import Path
from threading import BoundedSemaphore, Lock
from urllib.error import HTTPError
from urllib.parse import parse_qs, unquote, urlsplit
import json
import logging
import mimetypes
import os
import re
import shutil
import time
import urllib.request

import veritabani

HOST = "127.0.0.1"
PORT = 8000
MODEL = os.environ.get("OLLAMA_MODEL", "gemma4:12b")
OLLAMA_API = "http://127.0.0.1:11434/api/generate"
OLLAMA_TIMEOUT = 30
MAX_OLLAMA_BYTES = 256 * 1024
MAX_QUERY = 8192
MAX_ROUNDS = 20
SESSION_TTL = 1800
MAX_SESSIONS = 64
ROOT = Path(__file__).resolve().parent
MEDIA_TYPES = {".swf": "application/x-shockwave-flash", ".flv": "video/x-flv"}
ASSET_EXTENSIONS = {".swf", ".flv", ".xml", ".png", ".jpg", ".jpeg", ".gif", ".mp3"}
BASE_VIDEOS = (30, 36, 55, 64, 123)
TR_MAP = str.maketrans("çğıöşüÇĞİÖŞÜ", "cgiosuCGIOSU")
CEVAPLAR = {"1": "EVET", "2": "HAYIR", "3": "BILMIYORUM", "4": "GENELLIKLE", "5": "NADIREN", "0": "BAZEN"}
YEDEKLER = (
    "Canli bir varlik midir?", "Elektronik bir cihaz midir?",
    "Yenilebilir bir sey midir?", "Evde bulunur mu?", "Insan elinden kucuk mudur?",
    "Satin alinabilir bir sey midir?", "Dogada bulunur mu?", "Hareket eder mi?",
    "Metalden yapilmis midir?", "Suyla ilgili midir?", "Ses cikarir mi?",
    "Bir insan tasiyabilir mi?", "Cocuklar tarafindan kullanilir mi?",
    "Bir hayvandan buyuk mudur?", "Mutfakta bulunur mu?", "Isik yayar mi?",
    "Disarida kullanilir mi?", "Yuvarlak midir?", "Kirilabilir mi?",
)
BITIS = "PES ETTIM! Bilemedim! Yeni oyun baslasin mi?"
LOG = logging.getLogger(__name__)


class YerelOllama(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


OLLAMA_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}), YerelOllama())


def temizle_tr(s):
    s = s.translate(TR_MAP).replace(",", " ").replace("=", " ")
    return " ".join(re.sub(r"[^ -~]", " ", s).split())[:160].strip()


def subtract_nine(s):
    return s.translate(str.maketrans("0123456789", "9876543210"))


def crypto_encrypt(text):
    return subtract_nine(text.encode("latin-1").hex())


def crypto_decrypt(cipher):
    if len(cipher) % 2 or not re.fullmatch(r"[0-9a-fA-F]*", cipher):
        raise ValueError("Gecersiz protokol alani")
    return bytes.fromhex(subtract_nine(cipher)).decode("latin-1")


@dataclass
class Oyun:
    gecmis: list = field(default_factory=list)
    sorular: set = field(default_factory=set)
    yanlislar: list = field(default_factory=list)
    soru: str = ""
    tahmin: str = ""


def soru_anahtari(soru):
    return temizle_tr(soru).lower().rstrip(" ?.!")


def gemma_soru_uret(oyun):
    try:
        hafiza = veritabani.bilinen_listesi()
    except veritabani.VeritabaniHatasi as hata:
        LOG.warning("%s", hata)
        hafiza = "Hafiza kullanilamiyor"

    son_hak = len(oyun.gecmis) == MAX_ROUNDS - 1
    prompt = (
        "Sen Lipton Akilli Cay Bardagi oyunusun. Oyuncunun tuttugu seyi en fazla "
        "20 turda bul. Tek bir kisa Turkce soru yaz. Sorulari tekrarlama. "
        "En az 4 cevap sonrasi eminsen tam olarak '[TAHMIN] Tuttugun sey X mi?' yaz. "
        "Son turda mutlaka bu bicimde bir tahmin yap.\n"
        f"Son tur: {'Evet' if son_hak else 'Hayir'}\n"
        f"Bilinenler: {hafiza}\n"
        f"Yanlis tahminler: {', '.join(oyun.yanlislar)}\n"
        + "\n".join(oyun.gecmis)
    )
    payload = json.dumps({
        "model": MODEL, "prompt": prompt, "stream": False, "think": False,
        "keep_alive": "15m", "options": {"temperature": 0.5, "num_predict": 120},
    }).encode("utf-8")
    req = urllib.request.Request(OLLAMA_API, data=payload, headers={"Content-Type": "application/json"})
    sonuc = ""
    try:
        with OLLAMA_OPENER.open(req, timeout=OLLAMA_TIMEOUT) as response:
            if response.length is not None and response.length > MAX_OLLAMA_BYTES:
                raise ValueError("Ollama yaniti cok buyuk")
            ham = response.read(MAX_OLLAMA_BYTES + 1)
            if response.length:
                raise ValueError("Ollama yaniti eksik")
        if len(ham) > MAX_OLLAMA_BYTES:
            raise ValueError("Ollama yaniti cok buyuk")
        veri = json.loads(ham.decode("utf-8"))
        if not isinstance(veri, dict) or veri.get("error") or not isinstance(veri.get("response"), str):
            raise ValueError("Ollama response alani gecersiz")
        sonuc = next((satir.strip() for satir in veri["response"].splitlines() if satir.strip()), "")
        if not sonuc:
            raise ValueError("Ollama bos yanit verdi")
    except HTTPError as hata:
        hata.close()
        LOG.warning("Ollama HTTP hatasi: %s", hata.code)
    except (OSError, HTTPException, ValueError, RecursionError) as hata:
        LOG.warning("Ollama yaniti kullanilamadi: %s", hata)

    tahmin_mi = sonuc[:8].translate(TR_MAP).upper() == "[TAHMIN]"
    soru = temizle_tr(sonuc[8:] if tahmin_mi else sonuc)
    anahtar = soru_anahtari(soru)
    if anahtar and anahtar not in oyun.sorular:
        if tahmin_mi and len(oyun.gecmis) >= 4:
            eslesme = re.fullmatch(r"Tuttugun sey (.+?) m[iu]\??", soru, re.IGNORECASE)
            if eslesme:
                nesne = eslesme[1]
                if len(nesne) <= 80 and nesne.lower() not in oyun.yanlislar:
                    return soru, nesne
        elif not tahmin_mi and not son_hak and soru.endswith("?"):
            return soru, ""

    if son_hak:
        return "", ""
    return next((s for s in YEDEKLER if soru_anahtari(s) not in oyun.sorular), ""), ""


def flv_parcalari(dosya):
    """Yield validated FLV byte ranges, omitting audio tags."""
    boyut = os.fstat(dosya.fileno()).st_size
    dosya.seek(0)
    baslik = dosya.read(9)
    if len(baslik) != 9 or baslik[:3] != b"FLV":
        raise ValueError("Gecersiz FLV basligi")
    baslangic = int.from_bytes(baslik[5:9], "big")
    if not 9 <= baslangic <= boyut - 4:
        raise ValueError("Gecersiz FLV baslik uzunlugu")
    dosya.seek(baslangic)
    if dosya.read(4) != bytes(4):
        raise ValueError("Gecersiz FLV ilk etiket uzunlugu")
    yield 9, baslangic + 4 - 9
    konum = baslangic + 4
    while konum < boyut:
        dosya.seek(konum)
        etiket = dosya.read(11)
        if len(etiket) != 11:
            raise ValueError("Eksik FLV etiketi")
        veri_boyutu = int.from_bytes(etiket[1:4], "big")
        etiket_sonu = konum + 11 + veri_boyutu
        if etiket_sonu + 4 > boyut:
            raise ValueError("Eksik FLV etiket verisi")
        dosya.seek(etiket_sonu)
        if dosya.read(4) != (11 + veri_boyutu).to_bytes(4, "big"):
            raise ValueError("Gecersiz FLV etiket uzunlugu")
        if etiket[0] & 0x1f != 8:
            yield konum, 15 + veri_boyutu
        konum = etiket_sonu + 4


class OyunSunucusu(ThreadingHTTPServer):
    def __init__(self, address, handler):
        self.oturumlar = {}
        self.oturum_kilidi = Lock()
        self.istek_yuvalari = BoundedSemaphore(16)
        self.ollama_yuvalari = BoundedSemaphore(2)
        self.kimlikler = count(200)
        super().__init__(address, handler)

    def process_request(self, request, client_address):
        if not self.istek_yuvalari.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except BaseException:
            self.istek_yuvalari.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.istek_yuvalari.release()


class IstekHatasi(Exception):
    def __init__(self, durum):
        self.durum = durum


class Handler(BaseHTTPRequestHandler):
    timeout = 10

    def end_headers(self):
        self.send_header("Cache-Control", "no-store")
        self.send_header("X-Content-Type-Options", "nosniff")
        super().end_headers()

    def basliklar(self, tur, boyut):
        self.send_response(200)
        self.send_header("Content-Type", tur)
        self.send_header("Content-Length", str(boyut))
        self.end_headers()

    def gonder(self, veri, tur):
        self.basliklar(tur, len(veri))
        if self.command != "HEAD":
            self.wfile.write(veri)

    def protokol_yaniti(self, soru):
        with self.server.oturum_kilidi:
            qid = next(self.server.kimlikler)
        # The legacy client expects guess=0 even when the server tracks a guess.
        veri = crypto_encrypt(f"ok=1,id={qid},text={temizle_tr(soru)},guess=0,badword=0")
        body = f"servertime={int(time.time())}##{veri}".encode("ascii")
        self.gonder(body, "text/plain; charset=us-ascii")

    def oyun_kaydi(self, nesne, bildi, gecmis):
        try:
            veritabani.kayit_ekle(nesne, bildi, gecmis)
        except veritabani.VeritabaniHatasi as hata:
            LOG.error("%s", hata)
            return False
        return True

    def tur_oyna(self, oyun, kod, yeni):
        if yeni:
            oyun.gecmis.clear()
            oyun.sorular.clear()
            oyun.yanlislar.clear()
            oyun.soru = ""
            oyun.tahmin = ""
        elif oyun.soru:
            oyun.gecmis.append(f"Soru: {oyun.soru} -> Cevap: {CEVAPLAR[kod]}")
            if oyun.tahmin:
                if kod == "1":
                    mesaj = f"HA! BILDIM! Tuttugun sey {oyun.tahmin}. Yeni oyun icin cevapla!"
                    kaydedildi = self.oyun_kaydi(oyun.tahmin, True, oyun.gecmis)
                    oyun.soru = oyun.tahmin = ""
                    return mesaj if kaydedildi else mesaj + " Kayit yapilamadi."
                oyun.yanlislar.append(oyun.tahmin.lower())

        if len(oyun.gecmis) < MAX_ROUNDS:
            oyun.soru, oyun.tahmin = gemma_soru_uret(oyun)
            if oyun.soru:
                oyun.sorular.add(soru_anahtari(oyun.soru))
                return oyun.soru

        kaydedildi = self.oyun_kaydi("Bilinmeyen", False, oyun.gecmis)
        oyun.soru = oyun.tahmin = ""
        return BITIS if kaydedildi else BITIS + " Kayit yapilamadi."

    def oyun_istegi(self, sorgu):
        try:
            alanlar = parse_qs(sorgu, keep_blank_values=True, max_num_fields=16, errors="strict")
            degerler = alanlar.get("q", [""])
            if len(degerler) != 1:
                raise ValueError("Tek q alani bekleniyor")
            parcalar = degerler[0].split("-", 4)
            cozulmus = [crypto_decrypt(p) for p in parcalar[1:4]]
            kod = cozulmus[0].strip() if cozulmus else ""
            gecmis = cozulmus[1] if len(cozulmus) > 1 else ""
            yeni = len(gecmis) < 3
            if not yeni and kod not in CEVAPLAR:
                raise ValueError("Gecersiz cevap kodu")
        except ValueError as hata:
            raise IstekHatasi(400) from hata

        ip = self.client_address[0]
        with self.server.oturum_kilidi:
            simdi = time.monotonic()
            for adres, (_, kilit, zaman) in list(self.server.oturumlar.items()):
                if simdi - zaman >= SESSION_TTL and not kilit.locked():
                    del self.server.oturumlar[adres]
            if ip not in self.server.oturumlar:
                if len(self.server.oturumlar) >= MAX_SESSIONS:
                    raise IstekHatasi(503)
                self.server.oturumlar[ip] = (Oyun(), Lock(), simdi)
            oyun, kilit, _ = self.server.oturumlar[ip]
            if not kilit.acquire(blocking=False):
                raise IstekHatasi(409)
        try:
            if not self.server.ollama_yuvalari.acquire(blocking=False):
                raise IstekHatasi(503)
            try:
                soru = self.tur_oyna(oyun, kod, yeni or not oyun.soru)
            finally:
                self.server.ollama_yuvalari.release()
            self.protokol_yaniti(soru)
        finally:
            with self.server.oturum_kilidi:
                self.server.oturumlar[ip] = (oyun, kilit, time.monotonic())
                kilit.release()

    def dosya_gonder(self, yol, sessiz=False):
        aday = ROOT.joinpath(*yol)
        try:
            if aday.resolve() != aday or not aday.is_file():
                raise IstekHatasi(404)
            dosya = aday.open("rb")
        except (OSError, RuntimeError) as hata:
            raise IstekHatasi(404) from hata
        with dosya:
            tur = MEDIA_TYPES.get(aday.suffix.lower()) or mimetypes.guess_type(aday.name)[0]
            if not sessiz:
                self.basliklar(tur or "application/octet-stream", os.fstat(dosya.fileno()).st_size)
                if self.command != "HEAD":
                    shutil.copyfileobj(dosya, self.wfile, length=65536)
                return
            try:
                boyut = 9 + sum(uzunluk for _, uzunluk in flv_parcalari(dosya))
            except ValueError as hata:
                LOG.warning("FLV okunamadi (%s): %s", aday.name, hata)
                raise IstekHatasi(500) from hata
            self.basliklar("video/x-flv", boyut)
            if self.command == "HEAD":
                return
            dosya.seek(0)
            baslik = bytearray(dosya.read(9))
            baslik[4] &= ~0x04
            self.wfile.write(baslik)
            try:
                for konum, kalan in flv_parcalari(dosya):
                    dosya.seek(konum)
                    while kalan:
                        parca = dosya.read(min(kalan, 65536))
                        if not parca:
                            return
                        self.wfile.write(parca)
                        kalan -= len(parca)
            except ValueError as hata:
                LOG.warning("FLV aktarim sirasinda degisti: %s", hata)

    def yonlendir(self):
        host = self.headers.get("Host", "").lower()
        yerel_hostlar = {"localhost", HOST, f"localhost:{self.server.server_port}", f"{HOST}:{self.server.server_port}"}
        if host and host not in yerel_hostlar:
            raise IstekHatasi(403)
        origin = self.headers.get("Origin")
        if origin and origin != f"http://{host}":
            raise IstekHatasi(403)
        parsed = urlsplit(self.path)
        if parsed.scheme or parsed.netloc or not parsed.path.startswith("/"):
            raise IstekHatasi(400)
        if len(parsed.query) > MAX_QUERY:
            raise IstekHatasi(414)
        path = unquote(parsed.path, errors="strict")
        route = path.lower()
        if route in {"/default.aspx", "/db"} and self.headers.get("Sec-Fetch-Site") in {"cross-site", "same-site"}:
            raise IstekHatasi(403)
        if route == "/default.aspx":
            if self.command == "HEAD":
                raise IstekHatasi(405)
            sorgu = parsed.query
            if self.command == "POST":
                if self.headers.get("Transfer-Encoding"):
                    raise IstekHatasi(400)
                uzunluk = self.headers.get("Content-Length", "0")
                if not re.fullmatch(r"[0-9]{1,10}", uzunluk):
                    raise IstekHatasi(400)
                uzunluk = int(uzunluk)
                if uzunluk > MAX_QUERY:
                    raise IstekHatasi(413)
                if uzunluk and not sorgu:
                    if self.headers.get_content_type() != "application/x-www-form-urlencoded":
                        raise IstekHatasi(415)
                    ham = self.rfile.read(uzunluk)
                    if len(ham) != uzunluk:
                        raise IstekHatasi(400)
                    sorgu = ham.decode("ascii")
            self.oyun_istegi(sorgu)
            return
        if self.command == "POST":
            raise IstekHatasi(405)
        if route in {"/", "/t"}:
            self.gonder(
                b'<!doctype html><html lang="tr"><meta charset="utf-8"><title>Akilli Cay Bardagi</title>'
                b'<body style="margin:0;height:100vh;background:#000"><embed src="/Main.swf" flashvars="data=data.xml"'
                b' base="/" width="100%" height="100%" type="application/x-shockwave-flash"'
                b' allowscriptaccess="sameDomain"></body></html>',
                "text/html; charset=utf-8",
            )
        elif route == "/db":
            try:
                veri = json.dumps(veritabani.db_oku(), ensure_ascii=True, allow_nan=False).encode("utf-8")
            except (veritabani.VeritabaniHatasi, ValueError) as hata:
                LOG.error("%s", hata)
                raise IstekHatasi(500) from hata
            self.gonder(veri, "application/json; charset=utf-8")
        elif route == "/crossdomain.xml":
            self.gonder(
                b'<cross-domain-policy><site-control permitted-cross-domain-policies="none"/></cross-domain-policy>',
                "text/x-cross-domain-policy",
            )
        else:
            yol = path[1:].split("/")
            if any(not p or p.startswith(".") or any(ord(c) < 32 or c in "\\:" for c in p) for p in yol):
                raise IstekHatasi(404)
            if Path(yol[-1]).suffix.lower() not in ASSET_EXTENSIONS:
                raise IstekHatasi(404)
            video = re.fullmatch(r"/videos/([0-9]{1,20})\.flv", route)
            if video and (qid := int(video[1])) >= 200:
                try:
                    self.dosya_gonder(("videos", f"{BASE_VIDEOS[qid % len(BASE_VIDEOS)]:03d}.flv"), sessiz=True)
                    return
                except IstekHatasi as hata:
                    if hata.durum != 404:
                        raise
            self.dosya_gonder(yol)

    def do_GET(self):
        try:
            self.yonlendir()
        except IstekHatasi as hata:
            self.send_error(hata.durum)
        except ValueError:
            self.send_error(400)

    do_HEAD = do_POST = do_GET

    def handle(self):
        try:
            super().handle()
        except (ConnectionError, TimeoutError):
            pass
        except OSError as hata:
            LOG.warning("Istek tamamlanamadi: %s", hata)


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    with OyunSunucusu((HOST, PORT), Handler) as sunucu:
        print(f"Akilli Cay Bardagi: http://{HOST}:{PORT}/", flush=True)
        try:
            sunucu.serve_forever()
        except KeyboardInterrupt:
            pass
