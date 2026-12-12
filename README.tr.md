# Local Docs RAG Assistant

[English](README.md) | **Türkçe**

PDF, Word veya PowerPoint dosyanızı yükleyin ve belge hakkında soru sorun. Her cevap, alındığı sayfayı kaynak gösterir. Cevap belgede yoksa asistan tahmin etmez, bulamadığını söyler.

![Demo: soru sorma, kaynağı açma ve belgede olmayan bir soru](docs/demo.gif)

Bu bir **RAG (retrieval-augmented generation)** uygulamasıdır: anlam ve anahtar kelime araması ilgili bölümleri bulur, Groq üzerindeki bir dil modeli yalnızca bu bölümlere bakarak cevap yazar.

## Özellikler

- **Sayfa numaralı kaynaklar:** cevabın dayandığı metni tek tıkla açabilirsiniz.
- **Taranmış PDF desteği:** metin içermeyen sayfalar OCR ile okunur.
- **Güncel model menüsü:** Groq'ta o an çalışan modeller listelenir. Seçilen model kaldırılır veya limiti dolarsa başka bir model cevap verir ve bu ekranda belirtilir.
- **İki dil:** arayüz Türkçe ve İngilizcedir. Cevap, belgenin değil sorunun dilinde gelir.
- **Kalıcı sohbet geçmişi** ve Docker ile kurulum.

## Kurulum

Python 3.11 ve ücretsiz bir [Groq API anahtarı](https://console.groq.com/keys) gerekir.

```bash
git clone https://github.com/HasretIrmak/local-docs-rag-assistant.git
cd local-docs-rag-assistant
python -m venv .venv
source .venv/Scripts/activate    # Windows Git Bash; Linux ve macOS: source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env             # sonra Groq API anahtarınızı .env dosyasına yazın
python main.py
```

Tarayıcıda `http://127.0.0.1:8000` açılır. Terminal açık kaldığı sürece uygulama çalışır. İlk açılışta arama modeli indirildiği için süre uzar.

### Docker ile

```bash
cp .env.example .env             # sonra Groq API anahtarınızı .env dosyasına yazın
docker compose up --build
```

İmaj 3,5 GB'tır, ilk kurulum birkaç dakika sürer. `docker compose down` uygulamayı durdurur, verileriniz `rag_data` alanında kalır.

## Örnek belgeler

[`demo/`](demo) klasöründeki üç kurgusal belge uygulamada hazır görünür: çalışan el kitabı, ürün kılavuzu ve taranmış kira sözleşmesi. Denenecek sorular [`demo/README.md`](demo/README.md) dosyasındadır.

## Gizlilik ve sınırlar

- Belgeler, arama indeksi ve sohbetler uygulamanın çalıştığı bilgisayarda kalır. Sorunuz, ilgili belge parçaları ve son mesajlar cevap üretmek için Groq'a gönderilir.
- Uygulamada giriş ekranı yoktur. İnternete açacaksanız önüne HTTPS ve parola koruması olan bir ara sunucu koyun.
- Her sohbet tek bir belgeyle çalışır.

Bütün ayarlar, mimari şema ve geliştirme notları [İngilizce README](README.md) dosyasındadır.
