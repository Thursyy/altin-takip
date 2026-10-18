import os
import time
import requests
from playwright.sync_api import sync_playwright

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")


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


def send_telegram(alis, satis):
  url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"
  mesaj = (
      f"🔔 <b>Harem Altın - Külçe Gram Fiyatı</b>\n\n"
      f"Satış Fiyatı: <b>{satis} TL</b>\n"
      f"Alış Fiyatı: <b>{alis} TL</b>"
  )
  payload = {"chat_id": CHAT_ID, "text": mesaj, "parse_mode": "HTML"}
  requests.post(url, json=payload, timeout=10)


if __name__ == "__main__":
  alis, satis = get_harem_prices()
  send_telegram(alis, satis)
