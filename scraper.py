import os
import sys
import time
import html
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from playwright.sync_api import sync_playwright

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

GREEN_ID = os.getenv("GREEN_API_INSTANCE_ID")
GREEN_TOKEN = os.getenv("GREEN_API_TOKEN")
WHATSAPP_GROUP_ID = os.getenv("WHATSAPP_GROUP_ID")

FIYAT_DOSYASI_HAREM = "son_fiyat.txt"
FIYAT_DOSYASI_SOLIS = "son_fiyat_solis.txt"

# Altın sırası listesi
SIRA_LISTESI = {
    8: "Hediye",
    9: "Vildan",
    10: "Vildan",
    11: "Rızvan",
    12: "Sinem",
    1: "Giray",
    2: "Meliha",
    3: "Mehmet",
    4: "Hediye",
    5: "Dilek",
}

# Kişilere ait IBAN Bilgileri (Sonradan doldurabilirsin)
IBAN_LISTESI = {
    "Hediye": "TR...",
    "Vildan": "TR.222222..",
    "Rızvan": "TR.2233232..",
    "Sinem": "TR...",
    "Giray": "TR...",
    "Meliha": "TR...",
    "Mehmet": "TR...",
    "Dilek": "TR...",
}

AY_ISIMLERI = {
    1: "Ocak", 2: "Şubat", 3: "Mart", 4: "Nisan", 5: "Mayıs", 6: "Haziran",
    7: "Temmuz", 8: "Ağustos", 9: "Eylül", 10: "Ekim", 11: "Kasım", 12: "Aralık"
}


def log(msg):
    print(msg, flush=True)


def to_float(fiyat_str):
    if not fiyat_str:
        return None
    temiz = str(fiyat_str).strip()
    if "," in temiz and "." in temiz:
        temiz = temiz.replace(".", "").replace(",", ".")
    elif "," in temiz:
        temiz = temiz.replace(",", ".")
    try:
        return float(temiz)
    except ValueError:
        return None


def get_onceki_fiyat(dosya_yolu):
    if os.path.exists(dosya_yolu):
        try:
            with open(dosya_yolu, "r", encoding="utf-8") as f:
                return to_float(f.read().strip())
        except Exception:
            return None
    return None


def kaydet_guncel_fiyat(dosya_yolu, satis_str):
    try:
        with open(dosya_yolu, "w", encoding="utf-8") as f:
            f.write(str(satis_str).strip())
    except Exception as e:
        log(f"Fiyat kaydedilemedi ({dosya_yolu}): {e}")


def get_degisim_oku(guncel_str, dosya_yolu):
    if "Alınamadı" in str(guncel_str):
        return ""
    onceki = get_onceki_fiyat(dosya_yolu)
    guncel = to_float(guncel_str)
    if onceki is not None and guncel is not None:
        fark = guncel - onceki
        if fark > 0.05:
            return f" 🔺 (+{fark:.2f} TL)"
        elif fark < -0.05:
            return f" 🟢 🔽 ({fark:.2f} TL)"
        else:
            return " ➖ (Değişmedi)"
    return ""


def get_sira_bilgisi(dt):
    bu_ay = dt.month
    sonraki_ay = 1 if bu_ay == 12 else bu_ay + 1

    bu_ay_isim = AY_ISIMLERI.get(bu_ay, "")
    sonraki_ay_isim = AY_ISIMLERI.get(sonraki_ay, "")

    bu_ay_kisi = SIRA_LISTESI.get(bu_ay, "Tanımlı Değil")
    sonraki_ay_kisi = SIRA_LISTESI.get(sonraki_ay, "Tanımlı Değil")

    return (
        f"🎯 <b>Bu Ay Sıra Kimde? ({bu_ay_isim}):</b> <b>{html.escape(bu_ay_kisi)}</b>\n"
        f"⏭️ <i>Gelecek Ay ({sonraki_ay_isim}): {html.escape(sonraki_ay_kisi)}</i>"
    )


def format_fiyat_satiri(etiket, deger, degisim_oku=""):
    if "Alınamadı" in deger:
        return f"{etiket}: <i>{deger}</i>\n"
    return f"{etiket}: <b>{html.escape(deger)} TL</b>{degisim_oku}\n"


def get_all_prices():
    harem_data = {"alis": "❌ Alınamadı", "satis": "❌ Alınamadı"}
    solis_data = {"alis": "❌ Alınamadı", "satis": "❌ Alınamadı"}

    with sync_playwright() as p:
        log("[1/3] Chromium başlatılıyor...")
        browser = p.chromium.launch(
            headless=True,
            args=[
                "--no-sandbox",
                "--disable-setuid-sandbox",
                "--disable-dev-shm-usage",
                "--disable-gpu",
            ],
        )
        context = browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
        )

        # 1. HAREM ALTIN
        page1 = context.new_page()
        try:
            log("[2/3] Harem Altın çekiliyor...")
            page1.goto("https://www.haremaltin.com/grafik?tip=altin&birim=KULCEALTIN", timeout=35000)
            page1.wait_for_selector("#priceSatis", state="attached", timeout=20000)
            time.sleep(2)
            harem_data["satis"] = page1.locator("#priceSatis").inner_text().strip()
            harem_data["alis"] = page1.locator("#priceAlis").inner_text().strip()
            log(f"[OK] Harem: Alış={harem_data['alis']}, Satış={harem_data['satis']}")
        except Exception as e:
            log(f"[UYARI] Harem Altın çekilemedi: {e}")
        finally:
            page1.close()

        # 2. SOLİS DÖVİZ
        page2 = context.new_page()
        try:
            log("[3/3] Solis Döviz çekiliyor...")
            page2.goto("https://solisdoviz.com.tr/", wait_until="domcontentloaded", timeout=30000)

            try:
                page2.wait_for_function(
                    "() => { const el = document.querySelector('#ss9Kx-24Ayar'); return el && el.innerText.trim().length > 3; }",
                    timeout=15000
                )
            except Exception:
                pass

            satis_val = page2.locator("#ss9Kx-24Ayar").first.inner_text().strip()
            alis_val = page2.locator("#sa9Kx-24Ayar").first.inner_text().strip()

            if satis_val and len(satis_val) > 2:
                solis_data["satis"] = satis_val
                solis_data["alis"] = alis_val
                log(f"[OK] Solis: Alış={alis_val}, Satış={satis_val}")
            else:
                row = page2.locator("tr:has-text('24 Ayar')")
                if row.count() > 0:
                    tds = row.first.locator("td")
                    solis_data["alis"] = tds.nth(1).inner_text().strip()
                    solis_data["satis"] = tds.nth(2).inner_text().strip()
                    log(f"[OK-Alternatif] Solis: Alış={solis_data['alis']}, Satış={solis_data['satis']}")
        except Exception as e:
            log(f"[UYARI] Solis Döviz çekilemedi: {e}")
        finally:
            page2.close()

        browser.close()

    return harem_data, solis_data


def send_whatsapp_message(metin):
    if not GREEN_ID or not GREEN_TOKEN or not WHATSAPP_GROUP_ID:
        return
    try:
        url = f"https://api.green-api.com/waInstance{GREEN_ID}/sendMessage/{GREEN_TOKEN}"
        requests.post(url, json={"chatId": WHATSAPP_GROUP_ID, "message": metin}, timeout=15)
    except Exception as e:
        log(f"[WhatsApp Hatası]: {e}")


def send_telegram_message(metin):
    if not BOT_TOKEN or not CHAT_ID:
        return
    try:
        url_tg = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
        requests.post(url_tg, json={"chat_id": CHAT_ID, "text": metin, "parse_mode": "HTML"}, timeout=15)
    except Exception as e:
        log(f"[Telegram Hatası]: {e}")


def send_notifications(harem, solis):
    log("Bildirimler hazırlanıyor ve gönderiliyor...")

    simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
    suan_str = simdi.strftime("%d.%m.%Y %H:%M")
    bu_ay_kisi = SIRA_LISTESI.get(simdi.month, "Tanımlı Değil")
    sira_tg = get_sira_bilgisi(simdi)

    degisim_harem = get_degisim_oku(harem["satis"], FIYAT_DOSYASI_HAREM)
    degisim_solis = get_degisim_oku(solis["satis"], FIYAT_DOSYASI_SOLIS)

    harem_satis_tg = format_fiyat_satiri("Satış", harem["satis"], degisim_harem)
    harem_alis_tg = format_fiyat_satiri("Alış", harem["alis"])

    solis_satis_tg = format_fiyat_satiri("Satış", solis["satis"], degisim_solis)
    solis_alis_tg = format_fiyat_satiri("Alış", solis["alis"])

    # 1. BİRİNCİ MESAJ (Fiyatlar ve Sıra Bilgisi)
    mesaj_tg_1 = (
        "🔔 <b>CANLI ALTIN FİYATLARI</b>\n\n"
        "🏛 <b>Harem Altın (Külçe Gram):</b>\n"
        f"{harem_satis_tg}"
        f"{harem_alis_tg}\n"
        "🪙 <b>Solis Döviz (24 Ayar):</b>\n"
        f"{solis_satis_tg}"
        f"{solis_alis_tg}\n"
        f"{sira_tg}\n\n"
        f"🕒 Zaman: <b>{suan_str}</b>"
    )

    sira_wa = (
        f"Bu Ay Sıra Kimde?: *{bu_ay_kisi}*\n"
        f"Gelecek Ay: _{SIRA_LISTESI.get(1 if simdi.month == 12 else simdi.month + 1, 'Tanımlı Değil')}_"
    )
    mesaj_wa_1 = (
        "🔔 *CANLI ALTIN FİYATLARI*\n\n"
        "🏛 *Harem Altın (Külçe Gram):*\n"
        f"Satış: {harem['satis']}{degisim_harem}\n"
        f"Alış: {harem['alis']}\n\n"
        "🪙 *Solis Döviz (24 Ayar):*\n"
        f"Satış: {solis['satis']}{degisim_solis}\n"
        f"Alış: {solis['alis']}\n\n"
        f"{sira_wa}\n\n"
        f"🕒 Zaman: *{suan_str}*"
    )

    # 1. Mesajları ilet
    send_telegram_message(mesaj_tg_1)
    send_whatsapp_message(mesaj_wa_1)

    # 2. İKİNCİ MESAJ (Tek tıkla kopyalanabilir bağımsız IBAN mesajı)
    iban_degeri = IBAN_LISTESI.get(bu_ay_kisi, "").strip()
    if iban_degeri and iban_degeri != "TR...":
        time.sleep(2)  # Mesajların ardışık ve düzgün sırada gitmesi için kısa bekleme
        
        mesaj_iban_tg = f"<code>{html.escape(iban_degeri)}</code>"
        mesaj_iban_wa = f"{iban_degeri}"

        send_telegram_message(mesaj_iban_tg)
        send_whatsapp_message(mesaj_iban_wa)
        log(f"[OK] {bu_ay_kisi} kişisine ait IBAN mesajı iletildi.")

    # Dosya Güncellemeleri
    if "Alınamadı" not in harem["satis"]:
        kaydet_guncel_fiyat(FIYAT_DOSYASI_HAREM, harem["satis"])
    if "Alınamadı" not in solis["satis"]:
        kaydet_guncel_fiyat(FIYAT_DOSYASI_SOLIS, solis["satis"])


if __name__ == "__main__":
    try:
        harem, solis = get_all_prices()
        send_notifications(harem, solis)
    except Exception as e:
        log(f"Genel Akış Hatası: {e}")
