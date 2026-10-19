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
      f"🎯 <b>Bu Ay Sıra Kimde? ({bu_ay_isim}):</b> <b>{html.escape(bu_ay_kisi)}</b>\n"
      f"⏭️ <i>Gelecek Ay ({sonraki_ay_isim}): {html.escape(sonraki_ay_kisi)}</i>"
  )


def get_harem_prices():
  data = {"alis": "Alınamadı", "satis": "Alınamadı"}
  try:
    with sync_playwright() as p:
      log("[1/3] Harem Altın için Chromium başlatılıyor...")
      browser = p.chromium.launch(
          headless=True,
          args=["--no-sandbox", "--disable-dev-shm-usage", "--disable-gpu"],
      )
      context = browser.new_context(
          user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
      )
      page = context.new_page()
      page.goto(
          "https://www.haremaltin.com/grafik?tip=altin&birim=KULCEALTIN",
          timeout=35000,
      )
      page.wait_for_selector("#priceSatis", state="attached", timeout=20000)
      time.sleep(2)
      data["satis"] = page.locator("#priceSatis").inner_text().strip()
      data["alis"] = page.locator("#priceAlis").inner_text().strip()
      browser.close()
      log(f"[OK] Harem: Alış={data['alis']}, Satış={data['satis']}")
  except Exception as e:
    log(f"[UYARI] Harem Altın çekilemedi: {e}")
  return data


def get_solis_prices():
  data = {"alis": "Alınamadı", "satis": "Alınamadı"}
  log("[2/3] Solis Döviz çekiliyor...")
  headers = {
      "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
      "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8",
      "Accept-Language": "tr-TR,tr;q=0.9,en-US;q=0.8,en;q=0.7",
  }
  try:
    res = requests.get("https://solisdoviz.com.tr/", headers=headers, timeout=12)
    if res.status_code == 200:
      icerik = res.text
      if 'id="ss9Kx-24Ayar"' in icerik and 'id="sa9Kx-24Ayar"' in icerik:
        satis = icerik.split('id="ss9Kx-24Ayar">')[1].split("<")[0].strip()
        alis = icerik.split('id="sa9Kx-24Ayar">')[1].split("<")[0].strip()
        data["satis"] = satis
        data["alis"] = alis
        log(f"[OK] Solis: Alış={alis}, Satış={satis}")
      else:
        log("[UYARI] Solis HTML elemanları bulunamadı.")
    else:
      log(f"[UYARI] Solis HTTP {res.status_code} döndü.")
  except Exception as e:
    log(f"[UYARI] Solis isteği başarısız: {e}")
  return data


def send_whatsapp_group(metin):
  if not GREEN_ID or not GREEN_TOKEN or not WHATSAPP_GROUP_ID:
    log("[WhatsApp] Green API Secrets eksik, atlanıyor.")
    return
  try:
    url = f"https://api.green-api.com/waInstance{GREEN_ID}/sendMessage/{GREEN_TOKEN}"
    res = requests.post(url, json={"chatId": WHATSAPP_GROUP_ID, "message": metin}, timeout=15)
    log(f"[WhatsApp] Yanıt: {res.status_code}")
  except Exception as e:
    log(f"[WhatsApp Hatası]: {e}")


def send_notifications(harem, solis):
  log("[3/3] Bildirimler gönderiliyor...")

  if not BOT_TOKEN or not CHAT_ID:
    log("[HATA] TELEGRAM_BOT_TOKEN veya TELEGRAM_CHAT_ID GitHub Secrets içinde bulunamadı!")
    return

  simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
  suan_str = simdi.strftime("%d.%m.%Y %H:%M")
  sira_tg = get_sira_bilgisi(simdi)

  degisim_harem = get_degisim_oku(harem["satis"], FIYAT_DOSYASI_HAREM)
  degisim_solis = get_degisim_oku(solis["satis"], FIYAT_DOSYASI_SOLIS)

  # Telegram (HTML)
  mesaj_tg = (
      "🔔 <b>CANLI ALTIN FİYATLARI</b>\n\n"
      "🏛 <b>Harem Altın (Külçe Gram):</b>\n"
      f"Satış: <b>{html.escape(harem['satis'])} TL</b>{degisim_harem}\n"
      f"Alış: <b>{html.escape(harem['alis'])} TL</b>\n\n"
      "🪙 <b>Solis Döviz (24 Ayar):</b>\n"
      f"Satış: <b>{html.escape(solis['satis'])} TL</b>{degisim_solis}\n"
      f"Alış: <b>{html.escape(solis['alis'])} TL</b>\n\n"
      f"{sira_tg}\n\n"
      f"🕒 Zaman: <b>{suan_str}</b>"
  )

  try:
    url_tg = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
    res_tg = requests.post(url_tg, json={"chat_id": CHAT_ID, "text": mesaj_tg, "parse_mode": "HTML"}, timeout=15)
    log(f"Telegram API Yanıtı: {res_tg.status_code} - {res_tg.text}")
  except Exception as e:
    log(f"[Telegram Hatası]: {e}")

  # WhatsApp
  sira_wa = (
      f"Bu Ay Sıra Kimde?: *{SIRA_LISTESI.get(simdi.month, 'Tanımlı Değil')}*\n"
      f"Gelecek Ay: _{SIRA_LISTESI.get(1 if simdi.month == 12 else simdi.month + 1, 'Tanımlı Değil')}_"
  )
  mesaj_wa = (
      "🔔 *CANLI ALTIN FİYATLARI*\n\n"
      "🏛 *Harem Altın (Külçe Gram):*\n"
      f"Satış: *{harem['satis']} TL*{degisim_harem}\n"
      f"Alış: *{harem['alis']} TL*\n\n"
      "🪙 *Solis Döviz (24 Ayar):*\n"
      f"Satış: *{solis['satis']} TL*{degisim_solis}\n"
      f"Alış: *{solis['alis']} TL*\n\n"
      f"{sira_wa}\n\n"
      f"🕒 Zaman: *{suan_str}*"
  )
  send_whatsapp_group(mesaj_wa)

  if harem["satis"] != "Alınamadı":
    kaydet_guncel_fiyat(FIYAT_DOSYASI_HAREM, harem["satis"])
  if solis["satis"] != "Alınamadı":
    kaydet_guncel_fiyat(FIYAT_DOSYASI_SOLIS, solis["satis"])


if __name__ == "__main__":
  try:
    harem = get_harem_prices()
    solis = get_solis_prices()
    send_notifications(harem, solis)
  except Exception as e:
    log(f"Ana akış uyarısı: {e}")
