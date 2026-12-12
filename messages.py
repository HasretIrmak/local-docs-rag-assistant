"""User-facing server messages in the language of the UI."""
from contextvars import ContextVar

DEFAULT_LANGUAGE = "en"
# Set per request from the X-UI-Language header (see server.py).
ui_language: ContextVar[str] = ContextVar("ui_language", default=DEFAULT_LANGUAGE)

MESSAGES = {
    "en": {
        "key_missing": "No GROQ_API_KEY found. Add your key to the .env file.",
        "key_invalid": "The Groq API key is invalid. Check the .env file.",
        "models_unavailable": "Could not load the model list from Groq. Showing the last known list.",
        "rate_limited": "The Groq usage limit is reached. Wait a minute and try again.",
        "all_models_failed": "No model could answer. Pick another model from the menu and try again.",
        "model_retired": "The selected model is no longer available on Groq.",
        "model_unreachable": "The selected model could not be reached or hit its limit.",
        "chat_not_found": "Chat not found.",
        "document_not_found": "The selected document was not found.",
        "document_gone": "\"{name}\" is not in the library. Upload it and start a new chat.",
        "empty_question": "The question is empty.",
        "upload_type": "Only PDF, DOCX and PPTX files can be uploaded.",
        "upload_size": "The file is too large (limit: {limit} MB).",
        "upload_empty": "The file is empty.",
        "unsupported_format": "Unsupported file format: {name}",
        "unreadable": "The file could not be read. It may be damaged or password-protected.",
        "no_text": "No readable text was found in this document.",
        "no_text_no_ocr": "This document looks scanned, and OCR is not available on this system.",
        "index_failed": "The document could not be indexed. See the server log for details.",
        "model_context": "{size}K context",
        "model_price": "per 1M tokens: ${input:.2f} in / ${output:.2f} out",
        "badge_multilingual": "🌟 MULTILINGUAL",
        "badge_reasoning": "🧠 REASONING",
        "badge_fast": "🚀 FAST / LIGHT",
        "desc_multilingual": "Multilingual model with reasoning.",
        "desc_reasoning": "Large open-weight model for complex questions and long analyses.",
        "desc_fast": "Light, fast model with low latency.",
    },
    "tr": {
        "key_missing": "GROQ_API_KEY bulunamadı. Anahtarınızı .env dosyasına ekleyin.",
        "key_invalid": "Groq API anahtarı geçersiz. .env dosyasını kontrol edin.",
        "models_unavailable": "Groq model listesi alınamadı, son bilinen liste gösteriliyor.",
        "rate_limited": "Groq kullanım limiti doldu. Bir dakika bekleyip tekrar deneyin.",
        "all_models_failed": "Hiçbir model cevap veremedi. Menüden başka bir model seçip tekrar deneyin.",
        "model_retired": "Seçilen model artık Groq'ta bulunmuyor.",
        "model_unreachable": "Seçilen modele ulaşılamadı veya limiti doldu.",
        "chat_not_found": "Sohbet bulunamadı.",
        "document_not_found": "Seçilen belge bulunamadı.",
        "document_gone": "\"{name}\" kütüphanede yok. Belgeyi yükleyip yeni bir sohbet açın.",
        "empty_question": "Soru boş olamaz.",
        "upload_type": "Yalnızca PDF, DOCX ve PPTX dosyaları yüklenebilir.",
        "upload_size": "Dosya çok büyük (en fazla {limit} MB).",
        "upload_empty": "Dosya boş.",
        "unsupported_format": "Desteklenmeyen dosya formatı: {name}",
        "unreadable": "Dosya okunamadı. Bozuk veya parola korumalı olabilir.",
        "no_text": "Bu belgede okunabilir metin bulunamadı.",
        "no_text_no_ocr": "Belge taranmış görünüyor ve bu sistemde OCR desteği yok.",
        "index_failed": "Belge indekslenemedi. Ayrıntılar sunucu günlüğünde.",
        "model_context": "{size}K bağlam",
        "model_price": "1M token: ${input:.2f} giriş / ${output:.2f} çıkış",
        "badge_multilingual": "🌟 ÇOK DİLLİ",
        "badge_reasoning": "🧠 MUHAKEME",
        "badge_fast": "🚀 HIZLI / HAFİF",
        "desc_multilingual": "Çok dilli, akıl yürütebilen model.",
        "desc_reasoning": "Büyük açık ağırlıklı model. Karmaşık sorular ve uzun analizler için.",
        "desc_fast": "Düşük gecikmeli, hafif ve hızlı model.",
    },
}


def t(key: str, **values) -> str:
    """Message for the current request's UI language."""
    return MESSAGES.get(ui_language.get(), MESSAGES[DEFAULT_LANGUAGE])[key].format(**values)
