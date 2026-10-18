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
  """
  Fiyat metnini (örn: '6676.7', '6.676,70', '6676,7') 
  hatasız şekilde ondalıklı float sayıya çevirir.
  """
  if not fiyat_str:
    return None
  temiz = str(fiyat_str).strip()
  if "," in temiz and "." in temiz:
    # 6.676,70 formatı
    temiz = temiz.replace(".", "").replace(",", ".")
  elif "," in temiz:
    # 6676,7 formatı
    temiz = temiz.replace(",", ".")
  # 6676.7 formatında zaten nokta ondalıktır, dokunulmaz
  return float(temiz)


def get_harem_prices():
  with sync_playwright() as p:
    browser = p.chromium.launch(headless=True)
    page = browser.new_page()

    page.goto(
        "https://www.haremaltin.com/grafik?tip=altin&birim=KULCEALTIN",
        timeout=60000,
    )
    page.wait_for_selector(
        "#priceSatis:not(:empty)", state="visible", timeout=20000
    )
    time.sleep(2)

    satis = page.locator("#priceSatis").inner_text().strip()
    alis = page.locator("#priceAlis").inner_text().strip()

    browser.close()
    return alis, satis


def get_onceki_fiyat():
  if os.path.exists(FIYAT_DOSYASI):
    try:
      with open(FIYAT_DOSYASI, "r", encoding="utf-8") as f:
        icerik = f.read().strip()
        return to_float(icerik)
    except Exception:
      return None
  return None


def kaydet_guncel_fiyat(satis_str):
  with open(FIYAT_DOSYASI, "w", encoding="utf-8") as f:
    f.write(satis_str.strip())


def send_telegram(alis, satis):
  suan = datetime.now(ZoneInfo("Europe/Istanbul")).strftime("%d.%m.%Y %H:%M")

  # Fiyat değişim analizi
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
    degisim_oku = ""

  url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
  mesaj = (
      f"🔔 <b>Harem Altın - Külçe Gram Fiyatı</b>\n\n"
      f"Satış Fiyatı: <b>{satis} TL</b>{degisim_oku}\n"
      f"Alış Fiyatı: <b>{alis} TL</b>\n\n"
      f"🕒 Zaman: <b>{suan}</b>\n"
      f"👤 <b>Giray Akkuş</b>"
  )
  payload = {"chat_id": CHAT_ID, "text": mesaj, "parse_mode": "HTML"}

  response = requests.post(url, json=payload, timeout=10)
  if response.status_code != 200:
    print(f"Telegram Gönderim Hatası: {response.text}")
  else:
    print("Mesaj başarıyla iletildi.")

  # Yeni satış fiyatını ham haliyle dosyaya yaz
  kaydet_guncel_fiyat(satis)


if __name__ == "__main__":
  alis, satis = get_harem_prices()
  send_telegram(alis, satis)
