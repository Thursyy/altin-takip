import os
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
    # Sayfa render yükünü azaltan argümanlarla Chromium'u başlat
    browser = p.chromium.launch(
        headless=True,
        args=[
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--blink-settings=imagesEnabled=false",  # Görselleri devre dışı bırak
        ],
    )
    context = browser.new_context(
        viewport={"width": 800, "height": 600},
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    )
    page = context.new_page()

    # Resim, font ve stil yüklemelerini engelleyerek sayfa açılışını 3 kat hızlandır
    def route_filter(route):
      if route.request.resource_type in ["image", "font", "media"]:
        route.abort()
      else:
        route.continue_()

    page.route("**/*", route_filter)

    # Tam yükleme yerine DOM ağacı kurulur kurulmaz devam et
    page.goto(
        "https://www.haremaltin.com/grafik?tip=altin&birim=KULCEALTIN",
        wait_until="domcontentloaded",
        timeout=30000,
    )

    # priceSatis alanının boş olmamasını bekle
    satis_el = page.locator("#priceSatis")
    alis_el = page.locator("#priceAlis")

    satis_el.wait_for(state="visible", timeout=15000)

    # Soketin fiyatı yazmasını bekle (içerik boşluktan çıktığı an alır, sabit uyku süresi beklemez)
    page.wait_for_function(
        "document.querySelector('#priceSatis') && document.querySelector('#priceSatis').innerText.trim().length > 0",
        timeout=10000,
    )

    satis = satis_el.inner_text().strip()
    alis = alis_el.inner_text().strip()

    browser.close()
    return alis, satis


def send_telegram(alis, satis):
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

  response = requests.post(url, json=payload, timeout=10)
  if response.status_code != 200:
    print(f"Telegram Hatası: {response.text}")

  kaydet_guncel_fiyat(satis)


if __name__ == "__main__":
  alis, satis = get_harem_prices()
  send_telegram(alis, satis)
