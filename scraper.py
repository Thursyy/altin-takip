import os
import time
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from playwright.sync_api import sync_playwright

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")
FIYAT_DOSYASI = "son_fiyat.txt"


def to_float(fiyat_str):
  if not fiyat_str:
    return None
  temiz = str(fiyat_str).strip()
  if "," in temiz and "." in temiz:
    temiz = temiz.replace(".", "").replace(",", ".")
  elif "," in temiz:
    temiz = temiz.replace(",", ".")
  return float(temiz)


def get_onceki_fiyat():
  if os.path.exists(FIYAT_DOSYASI):
    try:
      with open(FIYAT_DOSYASI, "r", encoding="utf-8") as f:
        return to_float(f.read().strip())
    except Exception:
      return None
  return None


def kaydet_guncel_fiyat(satis_str):
  with open(FIYAT_DOSYASI, "w", encoding="utf-8") as f:
    f.write(satis_str.strip())


def get_harem_prices():
  with sync_playwright() as p:
    print("[1/4] Tarayıcı başlatılıyor...")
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

    print("[2/4] Harem Altın sayfasına gidiliyor...")
    page.goto(
        "https://www.haremaltin.com/grafik?tip=altin&birim=KULCEALTIN",
        timeout=60000,
    )

    print("[3/4] Fiyat alanının dolması bekleniyor...")
    page.wait_for_selector(
        "#priceSatis:not(:empty)", state="visible", timeout=25000
    )
    time.sleep(2)

    satis = page.locator("#priceSatis").inner_text().strip()
    alis = page.locator("#priceAlis").inner_text().strip()

    print(f"[OK] Okunan Fiyatlar -> Alış: {alis}, Satış: {satis}")
    browser.close()
    return alis, satis


def send_telegram(alis, satis):
  print("[4/4] Telegram'a mesaj gönderiliyor...")
  suan = datetime.now(ZoneInfo("Europe/Istanbul")).strftime("%d.%m.%Y %H:%M")
  onceki_fiyat = get_onceki_fiyat()
  degisim_oku = ""

  try:
    guncel_satis = to_float(satis)
    if onceki_fiyat is not None and guncel_satis is not None:
      fark = guncel_satis - onceki_fiyat
      if fark > 0.05:
        degisim_oku = f" 🔺 (+{fark:.2f} TL)"
      elif fark < -0.05:
        degisim_oku = f" 🔻 ({fark:.2f} TL)"
      else:
        degisim_oku = " ➖ (Değişmedi)"
  except Exception as e:
    print(f"Fark hesaplama hatası: {e}")

  url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
  mesaj = (
      f"🔔 <b>Harem Altın - Külçe Gram Fiyatı</b>\n\n"
      f"Satış Fiyatı: <b>{satis} TL</b>{degisim_oku}\n"
      f"Alış Fiyatı: <b>{alis} TL</b>\n\n"
      f"🕒 Zaman: <b>{suan}</b>\n"
      f"👤 <b>Giray Akkuş</b>"
  )
  payload = {"chat_id": CHAT_ID, "text": mesaj, "parse_mode": "HTML"}

  res = requests.post(url, json=payload, timeout=15)
  print(f"Telegram API Yanıtı: {res.status_code} - {res.text}")

  if res.status_code == 200:
    kaydet_guncel_fiyat(satis)
  else:
    raise Exception(f"Telegram mesajı reddetti: {res.text}")


if __name__ == "__main__":
  try:
    alis, satis = get_harem_prices()
    send_telegram(alis, satis)
  except Exception as e:
    print(f"HATA OLUŞTU: {e}")
    # Hata durumunda Telegram'a hata bilgisini de yollamayı dene
    try:
      requests.post(
          f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage",
          json={"chat_id": CHAT_ID, "text": f"❌ Fiyat botu hata verdi:\n{e}"},
          timeout=10,
      )
    except Exception:
      pass
    raise e
