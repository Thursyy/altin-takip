import os
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from playwright.sync_api import sync_playwright

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
FIYAT_DOSYASI = "son_fiyat.txt"

# Altın günü sıra listesi (Ay Numarası: İsim)
SIRA_LISTESI = {
    8: "Hediye",   # Ağustos
    9: "Vildan",   # Eylül
    10: "Vildan",  # Ekim
    11: "Rızvan",  # Kasım
    12: "Sinem",   # Aralık
    1: "Giray",    # Ocak
    2: "Meliha",   # Şubat
    3: "Mehmet",   # Mart
    4: "Hediye",   # Nisan
    5: "Dilek",    # Mayıs
}

AY_ISIMLERI = {
    1: "Ocak",
    2: "Şubat",
    3: "Mart",
    4: "Nisan",
    5: "Mayıs",
    6: "Haziran",
    7: "Temmuz",
    8: "Ağustos",
    9: "Eylül",
    10: "Ekim",
    11: "Kasım",
    12: "Aralık",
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


def get_onceki_fiyat():
  if os.path.exists(FIYAT_DOSYASI):
    try:
      with open(FIYAT_DOSYASI, "r", encoding="utf-8") as f:
        return to_float(f.read().strip())
    except Exception:
      return None
  return None


def kaydet_guncel_fiyat(satis_str):
  try:
    with open(FIYAT_DOSYASI, "w", encoding="utf-8") as f:
      f.write(str(satis_str).strip())
  except Exception as e:
    log(f"Fiyat kaydedilemedi: {e}")


def get_sira_bilgisi(dt):
  bu_ay = dt.month
  sonraki_ay = 1 if bu_ay == 12 else bu_ay + 1

  bu_ay_isim = AY_ISIMLERI.get(bu_ay, "")
  sonraki_ay_isim = AY_ISIMLERI.get(sonraki_ay, "")

  bu_ay_kisi = SIRA_LISTESI.get(bu_ay, "Tanımlı Değil")
  sonraki_ay_kisi = SIRA_LISTESI.get(sonraki_ay, "Tanımlı Değil")

  bilgi = (
      f"🎯 <b>Bu Ay Sıra Kimde? ({bu_ay_isim}):</b> <b>{bu_ay_kisi}</b>\n"
      f"⏭️ <i>Gelecek Ay ({sonraki_ay_isim}): {sonraki_ay_kisi}</i>"
  )
  return bilgi


def get_harem_prices():
  with sync_playwright() as p:
    log("[1/3] Chromium baslatiliyor...")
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
    page = context.new_page()

    log("[2/3] Harem Altin sayfasina gidiliyor...")
    page.goto(
        "https://www.haremaltin.com/grafik?tip=altin&birim=KULCEALTIN",
        timeout=60000,
    )

    page.wait_for_selector("#priceSatis", state="attached", timeout=30000)
    time.sleep(3)

    satis = page.locator("#priceSatis").inner_text().strip()
    alis = page.locator("#priceAlis").inner_text().strip()

    log(f"[OK] Okunan Fiyatlar: Alis = {alis}, Satis = {satis}")
    browser.close()
    return alis, satis


def send_telegram(alis, satis):
  log("[3/3] Telegram mesaji hazirlaniyor...")

  if not BOT_TOKEN or not CHAT_ID:
    raise ValueError("TELEGRAM_BOT_TOKEN veya TELEGRAM_CHAT_ID tanimli degil!")

  simdi = datetime.now(ZoneInfo("Europe/Istanbul"))
  suan_str = simdi.strftime("%d.%m.%Y %H:%M")

  sira_metni = get_sira_bilgisi(simdi)
  onceki_fiyat = get_onceki_fiyat()
  degisim_oku = ""

  try:
    guncel_satis = to_float(satis)
    if onceki_fiyat is not None and guncel_satis is not None:
      fark = guncel_satis - onceki_fiyat
      if fark > 0.05:
        degisim_oku = f" 🔺 (+{fark:.2f} TL)"
      elif fark < -0.05:
        degisim_oku = f" 🟢 🔽 ({fark:.2f} TL)"
      else:
        degisim_oku = " ➖ (Degismedi)"
  except Exception as e:
    log(f"Fark hesaplama hatasi: {e}")

  url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
  mesaj = (
      f"🔔 <b>Harem Altın - Külçe Gram Fiyatı</b>\n\n"
      f"Satış Fiyatı: <b>{satis} TL</b>{degisim_oku}\n"
      f"Alış Fiyatı: <b>{alis} TL</b>\n\n"
      f"{sira_metni}\n\n"
      f"🕒 Zaman: <b>{suan_str}</b>"
  )
  payload = {"chat_id": CHAT_ID, "text": mesaj, "parse_mode": "HTML"}

  res = requests.post(url, json=payload, timeout=15)
  log(f"Telegram API Yaniti: {res.status_code} - {res.text}")

  if res.status_code == 200:
    kaydet_guncel_fiyat(satis)
  else:
    raise RuntimeError(f"Telegram API Hatasi: {res.text}")


if __name__ == "__main__":
  try:
    alis, satis = get_harem_prices()
    send_telegram(alis, satis)
  except Exception as e:
    log(f"\nCRITICAL ERROR: {type(e).__name__} - {e}")
    sys.exit(1)
