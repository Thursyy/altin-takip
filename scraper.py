import os
import sys
import time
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
      f"Bu Ay Sıra Kimde? ({bu_ay_isim}): *{bu_ay_kisi}*\n"
      f"Gelecek Ay ({sonraki_ay_isim}): _{sonraki_ay_kisi}_"
  )


def get_all_prices():
  harem_data = {"alis": "Alınamadı", "satis": "Alınamadı"}
  solis_data = {"alis": "Alınamadı", "satis": "Alınamadı"}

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

    # 1. HAREM ALTIN (Ana kaynak)
    page1 = context.new_page()
    try:
      log("[2/3] Harem Altın çekiliyor...")
      page1.goto("https://www.haremaltin.com/grafik?tip=altin&birim=KULCEALTIN", timeout=40000)
      page1.wait_for_selector("#priceSatis", state="attached", timeout=20000)
      time.sleep(2)
      harem_data["satis"] = page1.locator("#priceSatis").inner_text().strip()
      harem_data["alis"] = page1.locator("#priceAlis").inner_text().strip()
      log(f"[OK] Harem: Alış={harem_data['alis']}, Satış={harem_data['satis']}")
    except Exception as e:
      log(f"[HATA] Harem Altın çekilemedi: {e}")
    finally:
      page1.close()

    # 2. SOLİS DÖVİZ (Hata verirse Harem'i ve Telegram'ı ASLA engellemez)
    page2 = context.new_page()
    try:
      log("[3/3] Solis Döviz çekiliyor...")
      page2.goto("https://solisdoviz.com.tr/", wait_until="domcontentloaded", timeout=25000)
      time.sleep(2)

      # ID seçicilerini dene, bulamazsa XPath / Text üzerinden 24 Ayar satırını yakala
      satis_el = page2.locator("#ss9Kx-24Ayar")
      alis_el = page2.locator("#sa9Kx-24Ayar")

      if satis_el.count() > 0 and satis_el.first.inner_text().strip():
        solis_data["satis"] = satis_el.first.inner_text().strip()
        solis_data["alis"] = alis_el.first.inner_text().strip()
      else:
        # Alternatif satır tarayıcı
        row = page2.locator("tr:has-text('24 Ayar')")
        if row.count() > 0:
          tds = row.first.locator("td")
          solis_data["alis"] = tds.nth(1).inner_text().strip()
          solis_data["satis"] = tds.nth(2).inner_text().strip()

      log(f"[OK] Solis: Alış={solis_data['alis']}, Satış={solis_data['satis']}")
    except Exception as e:
      log(f"[UYARI] Solis Döviz çekilemedi (Telegram mesajı yine de gönderilecek): {e}")
    finally:
      page2.close()

    browser.close()
    return harem_data, solis_data


def send_whatsapp_group(metin):
  if not GREEN_ID or not GREEN_TOKEN or not WHATSAPP_GROUP_ID:
    return
  try:
    url = f"https://api.green-api.com/waInstance{GREEN_ID}/sendMessage/{GREEN_TOKEN}"
    requests.post(url, json={"chatId": WHATSAPP_GROUP_ID, "message": metin}, timeout=15)
  except Exception as e:
    log(f"[WhatsApp Hatası]: {e}")


def send_notifications(harem, solis):
  log("Bildirimler gönderiliyor...")

  if not BOT_TOKEN or not CHAT_ID:
    raise ValueError("TELEGRAM_BOT_TOKEN veya TELEGRAM_CHAT_ID eksik!")

  simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
  suan_str = simdi.strftime("%d.%m.%Y %H:%M")
  sira_metni_raw = get_sira_bilgisi(simdi)

  degisim_harem = get_degisim_oku(harem["satis"], FIYAT_DOSYASI_HAREM)
  degisim_solis = get_degisim_oku(solis["satis"], FIYAT_DOSYASI_SOLIS)

  # Telegram (HTML)
  sira_tg = sira_metni_raw.replace("*", "<b>").replace("_", "<i>")
  mesaj_tg = (
      f"🔔 <b>CANLI ALTIN FİYATLARI</b>\n\n"
      f"🏛 <b>Harem Altın (Külçe Gram):</b>\n"
      f"Satış: <b>{harem['satis']} TL</b>{degisim_harem}\n"
      f"Alış: <b>{harem['alis']} TL</b>\n\n"
      f"🪙 <b>Solis Döviz (24 Ayar):</b>\n"
      f"Satış: <b>{solis['satis']} TL</b>{degisim_solis}\n"
      f"Alış: <b>{solis['alis']} TL</b>\n\n"
      f"{sira_tg}\n\n"
      f"🕒 Zaman: <b>{suan_str}</b>"
  )

  url_tg = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
  res_tg = requests.post(url_tg, json={"chat_id": CHAT_ID, "text": mesaj_tg, "parse_mode": "HTML"}, timeout=15)
  log(f"Telegram Yanıt Kodu: {res_tg.status_code}")

  # WhatsApp
  mesaj_wa = (
      f"🔔 *CANLI ALTIN FİYATLARI*\n\n"
      f"🏛 *Harem Altın (Külçe Gram):*\n"
      f"Satış: *{harem['satis']} TL*{degisim_harem}\n"
      f"Alış: *{harem['alis']} TL*\n\n"
      f"🪙 *Solis Döviz (24 Ayar):*\n"
      f"Satış: *{solis['satis']} TL*{degisim_solis}\n"
      f"Alış: *{solis['alis']} TL*\n\n"
      f"{sira_metni_raw}\n\n"
      f"🕒 Zaman: *{suan_str}*"
  )
  send_whatsapp_group(mesaj_wa)

  # Başarılı olan fiyatları kaydet
  if harem["satis"] not in ["Alınamadı", ""]:
    kaydet_guncel_fiyat(FIYAT_DOSYASI_HAREM, harem["satis"])
  if solis["satis"] not in ["Alınamadı", ""]:
    kaydet_guncel_fiyat(FIYAT_DOSYASI_SOLIS, solis["satis"])


if __name__ == "__main__":
  try:
    harem, solis = get_all_prices()
    send_notifications(harem, solis)
  except Exception as e:
    log(f"CRITICAL ERROR: {type(e).__name__} - {e}")
    sys.exit(1)
