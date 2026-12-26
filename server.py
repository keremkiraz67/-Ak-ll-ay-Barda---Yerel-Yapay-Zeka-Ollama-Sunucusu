from http.server import ThreadingHTTPServer, SimpleHTTPRequestHandler
from urllib.parse import urlparse, parse_qs, unquote
from pathlib import Path
import urllib.request
import json
import os
import re
import time
import veritabani

HOST = "0.0.0.0"
PORT = 8000
MODEL = "gemma4:12b"
OLLAMA_API = "http://" + "127.0.0." + "1:11434/api/generate"
ROOT = Path(__file__).resolve().parent
VIDEO_DIR = ROOT / "videos"

BASE_VIDEOS = [30, 36, 55, 64, 123]
SESSIONS = {}
NEXT_ID = 200
TR_MAP = str.maketrans("\u00e7\u011f\u0131\u00f6\u015f\u00fc\u00c7\u011e\u0130\u00d6\u015e\u00dc", "cgiosuCGIOSU")
CEVAPLAR = {"1": "EVET", "2": "HAYIR", "3": "BILMIYORUM", "4": "GENELLIKLE", "5": "NADIREN", "0": "BAZEN"}

def temizle_tr(s):
    return s.translate(TR_MAP).replace(",", " ").strip()

def subtract_nine(s):
    return "".join(str(9 - int(c)) if "0" <= c <= "9" else c for c in s)

def crypto_encrypt(text):
    return subtract_nine("".join(f"{ord(c):02x}" for c in text))

def crypto_decrypt(cipher):
    try:
        h = subtract_nine(cipher.strip())
        return "".join(chr(int(h[i:i+2], 16)) for i in range(0, len(h), 2))
    except Exception:
        return ""

def sessiz_flv(d):
    o = bytearray(d[:9])
    o[4] = 1
    o.extend(b"\x00" * 4)
    i = 13
    while i + 15 <= len(d):
        t = d[i]
        sz = int.from_bytes(d[i+1:i+4], "big")
        if i + 15 + sz > len(d):
            break
        if t != 8:
            o.extend(d[i:i+15+sz])
        i += 15 + sz
    return bytes(o)

def gemma_soru_uret(gecmis, yanlislar):
    hafiza = veritabani.bilinen_listesi()
    yasak = ", ".join(yanlislar) if yanlislar else "Yok"
    sorulanlar = [g.split("->")[0].replace("Soru:", "").strip() for g in gecmis]
    yasak_sorular = " | ".join(sorulanlar) if sorulanlar else "Yok"

    mesaj = (
        "Sen Lipton Akilli Cay Bardagi oyunusun. Oyuncu aklindan bir nesne, canli veya kavram tuttu. "
        "Amacin en fazla 20 soruda bunu bilmek.\n"
        f"Veritabanindaki ogrenilmis seyler: {hafiza}\n"
        f"Yanlis tahmin edilenler: {yasak}\n"
        f"DAHA ONCE SORULAN SORULAR (ASLA TEKRAR SORMA): {yasak_sorular}\n"
        "Soru ve cevap gecmisi:\n" + ("\n".join(gecmis) if gecmis else "Henuz soru sorulmadi.") + "\n\n"
        "Kurallar:\n"
        "1. Yukaridaki yasakli sorulardan HICBIRINI tekrar sorma, tamamen farkli bir ozellik sor.\n"
        "2. Eger %80 eminsen ve en az 4 soru sorulduysa tahmin et ve basina [TAHMIN] ekle (Ornek: [TAHMIN] Tuttugun sey Termos mu?).\n"
        "3. Sadece tek bir kisa soru cumlesi yaz, Turkce karakter kullanma."
    )
    payload = json.dumps({
        "model": MODEL,
        "prompt": mesaj,
        "stream": False,
        "think": False,
        "keep_alive": "15m",
        "options": {"temperature": 0.5, "num_predict": 120}
    }).encode("utf-8")
    req = urllib.request.Request(OLLAMA_API, data=payload, headers={"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            yanit = json.loads(r.read().decode("utf-8")).get("response", "").strip()
            satirlar = [temizle_tr(x) for x in yanit.splitlines() if temizle_tr(x)]
            ham = satirlar[0] if satirlar else "Canli bir varlik midir?"
            tahmin_mi = "[TAHMIN]" in ham.upper() or len(gecmis) >= 19
            temiz = re.sub(r"\[TAHMIN\]", "", ham, flags=re.IGNORECASE).strip()
            if any(temiz.lower() == s.lower() for s in sorulanlar):
                yedekler = ["Canli bir varlik midir?", "Elektronik bir cihaz midir?", "Yenilebilir bir sey midir?", "Evde bulunur mu?", "Insan elinden kucuk mudur?"]
                temiz = yedekler[len(gecmis) % len(yedekler)]
            return temiz, (1 if tahmin_mi else 0)
    except Exception as e:
        print("[OLLAMA HATA]", e)
        return "Satin alinabilir bir sey midir?", 0

class Handler(SimpleHTTPRequestHandler):
    def log_message(self, fmt, *args):
        print("[HTTP]", fmt % args)

    def end_headers(self):
        self.send_header("Cache-Control", "no-store, no-cache, must-revalidate")
        self.send_header("Access-Control-Allow-Origin", "*")
        super().end_headers()

    def do_GET(self):
        global NEXT_ID
        ip = self.client_address[0]
        if ip not in SESSIONS:
            SESSIONS[ip] = {"hist": [], "qmap": {}, "tahmin_bekliyor": False, "son_tahmin": "", "yanlislar": []}
        sess = SESSIONS[ip]
        parsed = urlparse(self.path)

        if parsed.path.lower() == "/t":
            b = b'<!DOCTYPE html><html><body style="margin:0;background:#000"><embed src="Main.swf" flashvars="data=data.xml" base="." width="100%" height="100%" type="application/x-shockwave-flash" allowscriptaccess="always"></body></html>'
            self.send_response(200)
            self.send_header("Content-Type", "text/html")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
            return

        if parsed.path.lower() == "/db":
            b = json.dumps(veritabani.db_oku(), ensure_ascii=False, indent=2).encode("utf-8")
            self.send_response(200)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(b)))
            self.end_headers()
            self.wfile.write(b)
            return

        m = re.fullmatch(r"/videos/(\d+)\.flv", parsed.path, flags=re.IGNORECASE)
        if m:
            qid = int(m.group(1))
            if qid >= 200:
                base_id = BASE_VIDEOS[qid % len(BASE_VIDEOS)]
                src = VIDEO_DIR / f"{base_id:03d}.flv"
                if src.exists():
                    data = sessiz_flv(src.read_bytes())
                    self.send_response(200)
                    self.send_header("Content-Type", "video/x-flv")
                    self.send_header("Content-Length", str(len(data)))
                    self.end_headers()
                    self.wfile.write(data)
                    return

        if parsed.path.lower() == "/default.aspx":
            qs = parse_qs(parsed.query, keep_blank_values=True)
            q_raw = unquote(qs.get("q", [""])[0])
            parts = [crypto_decrypt(p) if i in (1, 2, 3) and p else p for i, p in enumerate(q_raw.split("-"))]
            hist_str = parts[2] if len(parts) > 2 else ""
            kod = (parts[1] if len(parts) > 1 else "").strip()
            cevap_ad = CEVAPLAR.get(kod, kod)

            if not hist_str or len(hist_str) < 3:
                sess["hist"] = []
                sess["tahmin_bekliyor"] = False
                sess["son_tahmin"] = ""
                sess["yanlislar"] = []
            else:
                if sess["tahmin_bekliyor"]:
                    nesne = sess["son_tahmin"].replace("Tuttugun sey", "").replace("mi?", "").replace("mu?", "").strip()
                    if cevap_ad == "EVET":
                        veritabani.kayit_ekle(nesne, True, sess["hist"])
                        qid = NEXT_ID; NEXT_ID += 1
                        mesaj = f"HA! BILDIM! Tuttugun sey {nesne}. Yeni oyun icin cevapla!"
                        sess["hist"] = []; sess["tahmin_bekliyor"] = False
                        body = f"servertime={int(time.time())}##{crypto_encrypt(f'ok=1,id={qid},text={mesaj},guess=0,badword=0')}".encode("ascii")
                        self.send_response(200); self.send_header("Content-Type", "text/plain; charset=us-ascii"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
                        return
                    else:
                        sess["yanlislar"].append(nesne)
                        sess["tahmin_bekliyor"] = False
                        if len(sess["hist"]) >= 20:
                            veritabani.kayit_ekle(f"Bilinmeyen ({', '.join(sess['yanlislar'])})", False, sess["hist"])
                            qid = NEXT_ID; NEXT_ID += 1
                            mesaj = "PES ETTIM! Bilemedim, bu sefer sen kazandin! Yeni oyun baslasin mi?"
                            sess["hist"] = []
                            body = f"servertime={int(time.time())}##{crypto_encrypt(f'ok=1,id={qid},text={mesaj},guess=0,badword=0')}".encode("ascii")
                            self.send_response(200); self.send_header("Content-Type", "text/plain; charset=us-ascii"); self.send_header("Content-Length", str(len(body))); self.end_headers(); self.wfile.write(body)
                            return

                if sess["qmap"]:
                    son_qid = max(sess["qmap"].keys())
                    sess["hist"].append(f"Soru: {sess['qmap'][son_qid]} -> Cevap: {cevap_ad}")

            soru, guess_flag = gemma_soru_uret(sess["hist"], sess["yanlislar"])
            qid = NEXT_ID
            NEXT_ID += 1
            sess["qmap"][qid] = soru
            sess["tahmin_bekliyor"] = (guess_flag == 1)
            if guess_flag == 1:
                sess["son_tahmin"] = soru

            payload = f"ok=1,id={qid},text={soru},guess=0,badword=0"
            body = f"servertime={int(time.time())}##{crypto_encrypt(payload)}".encode("ascii")
            print(f"\n[{ip} - {'TAHMIN' if guess_flag else 'SORU'} #{len(sess['hist'])+1}]: {soru}\n")

            self.send_response(200)
            self.send_header("Content-Type", "text/plain; charset=us-ascii")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        if parsed.path.lower() == "/crossdomain.xml":
            body = b'<cross-domain-policy><allow-access-from domain="*" /></cross-domain-policy>'
            self.send_response(200)
            self.send_header("Content-Type", "text/x-cross-domain-policy")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return

        return super().do_GET()

    def do_POST(self):
        return self.do_GET()

if __name__ == "__main__":
    os.chdir(ROOT)

if __name__ == '__main__':
    os.chdir(ROOT)
    print('Akilli Cay Bardagi + OLLAMA + Veritabani Aktif!')
    ThreadingHTTPServer((HOST, PORT), Handler).serve_forever()






