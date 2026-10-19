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
      f"🎯 <b>Bu Ay Sıra Kimde? ({bu_ay_isim}):</b> <b>{bu_ay_kisi}</b>\n"
      f"⏭️ <i>Gelecek Ay ({sonraki_ay_isim}): {sonraki_ay_kisi}</i>"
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
  """Solis Döviz fiyatlarını HTML üzerinden hızlıca ayrıştırır."""
  data = {"alis": "Alınamadı", "satis": "Alınamadı"}
  log("[2/3] Solis Döviz çekiliyor...")
  headers = {
      "User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
  }
  try:
    res = requests.get("https://solisdoviz.com.tr/", headers=headers, timeout=10)
    html = res.text
    if 'id="ss9Kx-24Ayar"' in html:
      satis = html.split('id="ss9Kx-24Ayar">')[1].split("<")[0].strip()
      alis = html.split('id="sa9Kx-24Ayar">')[1].split("<")[0].strip()
      data["satis"] = satis
      data["alis"] = alis
      log(f"[OK] Solis: Alış={data['alis']}, Satış={data['satis']}")
    else:
      log("[UYARI] Solis HTML içinde 24 Ayar ID bulunamadı.")
  except Exception as e:
    log(f"[UYARI] Solis Döviz isteği başarısız: {e}")
  return data


def send_whatsapp_group(metin):
  if not GREEN_ID or not GREEN_TOKEN or not WHATSAPP_GROUP_ID:
    return
  try:
    url = f"https://api.green-api.com/waInstance{GREEN_ID}/sendMessage/{GREEN_TOKEN}"
    requests.post(url, json={"chatId": WHATSAPP_GROUP_ID, "message": metin}, timeout=15)
  except Exception as e:
    log(f"[WhatsApp Hatası]: {e}")


def send_notifications(harem, solis):
  log("[3/3] Bildirimler gönderiliyor...")

  if not BOT_TOKEN or not CHAT_ID:
    raise ValueError("TELEGRAM_BOT_TOKEN veya TELEGRAM_CHAT_ID eksik!")

  simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
  suan_str = simdi.strftime("%d.%m.%Y %H:%M")
  sira_tg = get_sira_bilgisi(simdi)

  degisim_harem = get_degisim_oku(harem["satis"], FIYAT_DOSYASI_HAREM)
  degisim_solis = get_degisim_oku(solis["satis"], FIYAT_DOSYASI_SOLIS)

  # Telegram (HTML)
  mesaj_tg = (
      "🔔 <b>CANLI ALTIN FIYATLARI</b>\n\n"
      "🏛 <b>Harem Altın (Külçe Gram):</b>\n"
      f"Satış: <b>{harem['satis']} TL</b>{deg
