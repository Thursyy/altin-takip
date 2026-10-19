import os
import sys
import time
from datetime import datetime
from zoneinfo import ZoneInfo
import requests
from playwright.sync_api import sync_playwright

# Telegram Değişkenleri
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID")

# WhatsApp (Green API) Değişkenleri
GREEN_ID = os.getenv("GREEN_API_INSTANCE_ID")
GREEN_TOKEN = os.getenv("GREEN_API_TOKEN")
WHATSAPP_GROUP_ID = os.getenv("WHATSAPP_GROUP_ID")

# Fiyat Kayıt Dosyaları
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
    log("[1/4] Chromium başlatılıyor...")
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

    # --- 1. Harem Altın ---
    try:
      log("[2/4] Harem Altın sayfasına gidiliyor...")
      page.goto(
          "
