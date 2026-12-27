<!-- coderabbit-ai-generated:v1 -->

<!-- coderabbit-ai-generated-section:v1:91c4e0a466da11a1dab2c64ad961943e86d88f1386d4928e04bd57a5532f1834 -->

# Akıllı Çay Bardağı — Yerel Ollama Sunucusu

Akıllı Çay Bardağı’nın Flash istemcisi için Python sunucusu. Soruları ve
tahminleri bilgisayarınızda çalışan Ollama üretir. Python tarafı yalnızca
standart kütüphaneyi kullanır.

## Kurulum

1. Python 3.10 veya üstünü ve Ollama’yı kurun. Ollama’yı yerelde çalıştırın
   ve varsayılan modeli indirin: `ollama pull gemma4:12b`. Başka bir
   kurulu model kullanmak için sunucuyu başlatmadan önce `OLLAMA_MODEL`
   ortam değişkenini ayarlayın.
2. `server.py` ile `veritabani.py` aynı klasörde kalmalı. Elinizdeki özgün
   istemci dosyalarını aynı klasöre, özgün adlarıyla yerleştirin:

   ```text
   server.py
   veritabani.py
   Main.swf
   data.xml
   videos/
     030.flv
     036.flv
     055.flv
     064.flv
     123.flv
   ```

3. `python server.py` komutunu çalıştırın (sisteminizde komut `python3`
   olabilir).
4. Ruffle tarayıcı uzantısı etkin olan tarayıcıda
   [http://localhost:8000/](http://localhost:8000/) adresini açın.
   `/t` aynı oyun sayfasını açar. Sunucu Ruffle’ı kendisi yüklemez.

## Çalışma biçimi

- Sunucu yalnızca bu bilgisayardan, `127.0.0.1:8000` üzerinden erişilebilir.
  İstemciyi sunucunun sunduğu sayfadan açın. Oyun ve veritabanı için başka
  web kökenlerinden erişim desteklenmez. Statik erişim oyun varlıklarıyla
  sınırlıdır; klasörler listelenmez.
- `/default.aspx`, eski istemcinin `servertime=…##…` yanıt biçimini kullanır.
  Metin ASCII’ye sadeleştirilir (örneğin `çay` → `cay`); alan ayırıcıları
  temizlenir. Onaltılık ve dokuzun tümleyeni, bir güvenlik katmanı sağlamaz.
  Tahminler sunucuda izlenir; istemci yanıtındaki `guess=0` korunur.
- Ollama isteği `http://127.0.0.1:11434/api/generate` adresine gider. Ağ
  işlemleri için 30 saniyelik zaman aşımı uygulanır. Ollama erişilemezse
  veya geçerli yanıt vermezse oyun uygun bir yedek soru kullanır. Son turda
  geçerli tahmin üretilemezse oyun biter.
- Aynı istemci IP’si bir oyun oturumu paylaşır; farklı tarayıcı sekmeleri
  bağımsız oyunlar açmaz. Oturum, 30 dakika hareketsizlikten sonra silinir.
- Tamamlanan oyunlar `acb_veritabani.json` dosyasına yazılır. Yeni kayıtlarda
  yalnızca oyuncunun doğruladığı tahminler öğrenilmiş nesne olarak saklanır.
  `/db` oyun kayıtlarını JSON olarak gösterir. Veritabanı için 16 MiB sınır
  vardır; bozuk veya sınırı aşan dosya otomatik olarak silinmez ya da
  üzerine yazılmaz. Böyle bir durumda dosyanın yedeğini alın ve sunucuyu
  durdurup dosyayı onarın veya arşivleyin.

## Telif hakkı

Bu proje ticari olmayan bir hayran çalışmasıdır. Akıllı Çay Bardağı markası,
oyun karakterleri ve özgün oyun varlıkları Lipton / Unilever’e aittir.
Özgün SWF, XML ve medya dosyaları bu depoda dağıtılmaz.


<!-- /coderabbit-ai-generated:v1 -->
