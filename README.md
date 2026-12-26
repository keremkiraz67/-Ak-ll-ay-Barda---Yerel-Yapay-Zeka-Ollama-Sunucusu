# -Ak-ll-ay-Barda---Yerel-Yapay-Zeka-Ollama-Sunucusu
Bir dönemin efsanevi tarayıcı oyunu Akıllı Çay Bardağı, orijinal sunucuları kapandığı için yıllardır oynanamıyordu. Bu proje, oyunun orijinal istemcisiyle (Flash / Ruffle) uyumlu çalışan özel bir Python arka uç (backend) sunucusu oluşturarak efsaneyi yerel yapay zeka (Ollama) gücüyle yeniden hayata döndürür.

🚀 Özellikler

• Tam Yerel Yapay Zeka: Harici bir API anahtarına veya internet bağlantısına ihtiyaç duymadan, kendi bilgisayarınızdaki/cihazınızdaki Ollama modelleriyle çalışır.
• Orijinal Protokol Uyumu: Oyunun şifreleme algoritmasını ve sunucu yanıt yapısını birebir taklit eder.
• Ruffle Desteği: Modern tarayıcılarda Flash Player olmadan Ruffle emülatörü üzerinden sorunsuz oynanabilir.
• Tek Dosya Kurulum: Sadece Python standart kütüphanelerini kullanır, ekstra paket kurulumu gerektirmez.
1. Bilgisayarınıza veya cihazınıza Ollama kurun ve uygun bir Türkçe destekli model indirin (Örn: ollama run gemma4:12b veya cihazınıza uygun daha hafif bir model).
2. Bu depodaki ollama_server.py dosyasını indirin.
3. Oyunun orijinal oyun dosyalarını (.swf ve video klasörleri) ilgili dizine yerleştirin.
4. Sunucuyu başlatın:bash
python ollama_server.py
Use code with caution.
5. Tarayıcınızdan http://localhost:8000 adresine giderek oynamaya başlayın! 
 Yasal Uyarı ve Telif Hakkı Bildirimi (Disclaimer)
• Bu proje tamamen ticari olmayan, hayran yapımı (fan-made) bir arşivleme ve yazılım geliştirme çalışmasıdır.
• "Akıllı Çay Bardağı" markası, karakter tasarımları, görselleri, sesleri ve orijinal oyun dosyaları Lipton / Unilever şirketine aittir.
• Telif haklarına saygı gereği bu depoda yalnızca tarafımca yazılan açık kaynaklı Python sunucu kodları yer almaktadır; orijinal .swf ve .flv medya dosyaları paylaşılmamıştır.
