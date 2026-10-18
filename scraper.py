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
    print(f"Fiyat kaydedilemedi: {e}")


def get_harem_prices():
  with sync_playwright() as p:
    print("[1/3] Chromium başlatılıyor...")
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

    print("[2/3] Sayfa yükleniyor...")
    page.goto(
        "https://www.haremaltin.com/grafik?tip=altin&birim=KULCEALTIN",
        timeout=45000,
    )

    page.wait_for_selector("#priceSatis", state="attached", timeout=25000)
    time.sleep(3)

    satis = page.locator("#priceSatis").inner_text().strip()
    alis = page.locator("#priceAlis").inner_text().strip()

    print(f"[OK] Okunan Değerler: Alış = '{alis}', Satış = '{satis}'")
    browser.close()
    return alis, satis


def send_telegram(alis, satis):
  print("[3/3] Telegram gönderimi hazırlanıyor...")
  suan = datetime.now(ZoneInfo("Europe/Istanbul")).strftime("%d.%m.%Y %H:%M")
  onceki_fiyat = get_onceki_fiyat()
  degisim_oku = ""

  try:
    guncel_satis = to_float(satis)
    if onceki_fiyat is not None and guncel_satis is not None:
      fark = guncel_satis - onceki_fiyat
      if fark > 0.05:
        # Fiyat arttı: Kırmızı yukarı ok
        degisim_oku = f" 🔺 (+{fark:.2f} TL)"
      elif fark < -0.05:
        # Fiyat düştü: Yeşil aşağı gösterge
        degisim_oku = f" 🟢 🔽 ({fark:.2f} TL)"
      else:
        degisim_oku = " ➖ (Değişmedi)"
  except Exception as e:
    print(f"Fark hesaplama uyarısı: {e}")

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
  print(f"Telegram Sonucu: {res.status_code} - {res.text}")

  if res.status_code != 200:
    raise RuntimeError(f"Telegram API Hatası: {res.text}")

  kaydet_guncel_fiyat(satis)


if __name__ == "__main__":
  alis, satis = get_harem_prices()
  send_telegram(alis, satis)
