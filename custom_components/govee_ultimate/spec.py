# SPDX-License-Identifier: GPL-3.0-or-later
"""Source strings for generated integration metadata."""

CONFIG_TEXT = {
    "en": (
        "Set up Govee Ultimate",
        "Add a hub for this Home Assistant installation.",
        "Govee Ultimate is already configured.",
    ),
    "tr": (
        "Govee Ultimate kurulumu",
        "Bu Home Assistant kurulumu için bir merkez ekle.",
        "Govee Ultimate zaten yapılandırılmış.",
    ),
}

DEVICE_TEXT = {
    "en": ("Active transport", "Last command result"),
    "tr": ("Etkin bağlantı yolu", "Son komut sonucu"),
}

# The H60A6's zone and ring segment lights; the effects' names come from presets.LABELS.
LIGHT_TEXT = {
    "en": {
        "zone_main": "Centre panel",
        "zone_background": "Ring",
        "segment": "Ring segment {number}",
        "section": "Section {number}",
    },
    "tr": {
        "zone_main": "Orta panel",
        "zone_background": "Halka",
        "segment": "Halka bölümü {number}",
        "section": "Bölüm {number}",
    },
}


CLOUD_TEXT = {
    "en": {
        "title": "Govee Platform API",
        "description": "Leave the key blank to keep the existing settings.",
        "key": "New API key",
        "remove": "Remove the saved key",
        "invalid": "The Govee API key is invalid.",
        "unavailable": "The Govee Platform API could not be reached.",
        "missing_title": "Govee Platform API key needed",
        "missing_description": "The requested cloud feature needs an API key. Add one in Govee Ultimate options. Local light controls are available.",
        "issue_title": "Govee Platform API key rejected",
        "issue_description": "Open Govee Ultimate options to replace or remove the saved API key.",
    },
    "tr": {
        "title": "Govee Platform API",
        "description": "Mevcut ayarları korumak için anahtar alanını boş bırakın.",
        "key": "Yeni API anahtarı",
        "remove": "Kayıtlı anahtarı kaldır",
        "invalid": "Govee API anahtarı geçersiz.",
        "unavailable": "Govee Platform API hizmetine ulaşılamadı.",
        "missing_title": "Govee Platform API anahtarı gerekiyor",
        "missing_description": "İstediğiniz bulut özelliği API anahtarı gerektirir. Anahtarı Govee Ultimate seçeneklerinden ekleyebilirsiniz. Yerel ışık kontrolleri kullanılabilir.",
        "issue_title": "Govee Platform API anahtarı reddedildi",
        "issue_description": "Kayıtlı anahtarı değiştirmek veya kaldırmak için Govee Ultimate seçeneklerini açın.",
    },
}
