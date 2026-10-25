import base64
import html
import logging
import os
import re
import socket
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import pyautogui
import pyperclip
import requests
from playwright.sync_api import sync_playwright

# ----------------- AYARLAR -----------------
BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "8949967164:AAEsxxl54q-S-P2Jc20K8fPHpm7ai7f-eTE")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "552020920")

# WhatsApp Desktop üzerinden mesajın gideceği telefon numarası
GIRAY_TEL_NO = "905333692511"

# Fiyat dosyaları Python dosyasının bulunduğu klasörde tutulur.
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
FIYAT_DOSYASI_HAREM = os.path.join(BASE_DIR, "son_fiyat.txt")
FIYAT_DOSYASI_SOLIS = os.path.join(BASE_DIR, "son_fiyat_solis.txt")

# GitHub Actions üzerinde kalıcı fiyat geçmişi için
GITHUB_API_TOKEN = os.getenv("GITHUB_TOKEN", "")
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "")
GITHUB_BRANCH = os.getenv("GITHUB_REF_NAME", "main")
GITHUB_WORKSPACE = os.getenv("GITHUB_WORKSPACE", BASE_DIR)

TURKIYE_SAATI = timezone(timedelta(hours=3))
YOK = "❌ Alınamadı"
TANIMSIZ = "Belirlenmedi"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 "
    "(KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36"
)

# IPv4 kullanımı
_orig_getaddrinfo = socket.getaddrinfo


def _ipv4_only_getaddrinfo(
    host, port, family=0, type=0, proto=0, flags=0
):
    return _orig_getaddrinfo(
        host, port, socket.AF_INET, type, proto, flags
    )


socket.getaddrinfo = _ipv4_only_getaddrinfo

session = requests.Session()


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
    6: "Ara Verildi",
    7: "Ara Verildi",
}


IBAN_LISTESI = {
    "Hediye": "TR...",
    "Vildan": "TR...",
    "Rızvan": "TR...",
    "Sinem": "TR...",
    "Giray": "TR...",
    "Meliha": "TR...",
    "Mehmet": "TR...",
    "Dilek": "TR...",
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


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    datefmt="%H:%M:%S",
)

log = logging.info


# ----------------------------- YARDIMCILAR -----------------------------

def to_float(val):
    """Türkçe ve uluslararası sayı gösterimlerini sayıya dönüştürür."""
    if val is None:
        return None

    temiz = str(val).strip().replace("\u00a0", "").replace(" ", "")
    temiz = re.sub(r"[^0-9,.-]", "", temiz)

    if not temiz or temiz in {"-", ".", ","}:
        return None

    if "," in temiz and "." in temiz:
        temiz = temiz.replace(".", "").replace(",", ".")

    elif "," in temiz:
        temiz = temiz.replace(",", ".")

    elif temiz.count(".") > 1:
        temiz = temiz.replace(".", "")

    elif "." in temiz:
        sol, sag = temiz.split(".", 1)

        if len(sag) == 3 and 1 <= len(sol.lstrip("-")) <= 3:
            temiz = sol + sag

    try:
        f = float(temiz)
        return f if f > 0 else None

    except ValueError:
        return None


def tr_format(deger):
    sayi = to_float(deger)

    if sayi is None:
        return None

    return (
        f"{sayi:,.2f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )


def gecerli(fiyat_str):
    return to_float(fiyat_str) is not None


# ----------------------------- GITHUB GEÇMİŞİ -----------------------------

def github_gecmis_aktif():
    return bool(GITHUB_API_TOKEN and GITHUB_REPOSITORY)


def github_dosya_yolu(dosya_yolu):
    try:
        rel = os.path.relpath(dosya_yolu, GITHUB_WORKSPACE)
    except ValueError:
        rel = os.path.basename(dosya_yolu)

    return rel.replace(os.sep, "/")


def github_basliklari():
    return {
        "Authorization": f"Bearer {GITHUB_API_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def github_dosya_oku(dosya_yolu):
    """GitHub deposundan kayıtlı fiyatı okur."""
    if not github_gecmis_aktif():
        return None, False

    repo_yolu = github_dosya_yolu(dosya_yolu)

    url = (
        f"https://api.github.com/repos/{GITHUB_REPOSITORY}/contents/"
        f"{quote(repo_yolu, safe='/')}"
    )

    try:
        r = session.get(
            url,
            headers=github_basliklari(),
            params={"ref": GITHUB_BRANCH},
            timeout=10,
        )

        if r.status_code == 404:
            log(f"[GEÇMİŞ] GitHub deposunda henüz {repo_yolu} bulunamadı.")
            return None, True

        if r.status_code != 200:
            log(
                f"[GEÇMİŞ HATASI] GitHub dosyası okunamadı "
                f"({r.status_code}): {r.text[:250]}"
            )
            return None, False

        icerik = base64.b64decode(
            r.json().get("content", "")
        ).decode("utf-8").strip()

        return icerik, True

    except Exception as e:
        log(f"[GEÇMİŞ HATASI] GitHub dosyası okunamadı: {e}")
        return None, False


def github_dosya_yaz(dosya_yolu, icerik):
    """Fiyat geçmişini GitHub deposuna kaydeder."""
    if not github_gecmis_aktif():
        log(
            "[GEÇMİŞ UYARISI] GITHUB_TOKEN veya GITHUB_REPOSITORY yok; "
            "GitHub'a kalıcı kayıt yapılamadı."
        )
        return False

    repo_yolu = github_dosya_yolu(dosya_yolu)

    url = (
        f"https://api.github.com/repos/{GITHUB_REPOSITORY}/contents/"
        f"{quote(repo_yolu, safe='/')}"
    )

    headers = github_basliklari()

    try:
        mevcut = session.get(
            url,
            headers=headers,
            params={"ref": GITHUB_BRANCH},
            timeout=10,
        )

        sha = None

        if mevcut.status_code == 200:
            sha = mevcut.json().get("sha")

        elif mevcut.status_code != 404:
            log(
                f"[GEÇMİŞ HATASI] GitHub dosya bilgisi alınamadı "
                f"({mevcut.status_code}): {mevcut.text[:250]}"
            )
            return False

        payload = {
            "message": (
                "Altın satış fiyatı geçmişini güncelle: "
                f"{os.path.basename(repo_yolu)}"
            ),
            "content": base64.b64encode(
                str(icerik).encode("utf-8")
            ).decode("ascii"),
            "branch": GITHUB_BRANCH,
        }

        if sha:
            payload["sha"] = sha

        r = session.put(
            url,
            headers=headers,
            json=payload,
            timeout=10,
        )

        if r.status_code in (200, 201):
            log(
                f"[GEÇMİŞ] {repo_yolu} GitHub'a kaydedildi "
                f"({icerik} TL)."
            )
            return True

        log(
            f"[GEÇMİŞ HATASI] GitHub'a kayıt başarısız "
            f"({r.status_code}): {r.text[:300]}"
        )
        return False

    except Exception as e:
        log(f"[GEÇMİŞ HATASI] GitHub'a kayıt sırasında hata: {e}")
        return False


def yerel_fiyat_oku(dosya_yolu):
    if not os.path.exists(dosya_yolu):
        return None

    try:
        with open(dosya_yolu, "r", encoding="utf-8") as f:
            return to_float(f.read().strip())

    except OSError as e:
        log(f"Yerel fiyat dosyası okunamadı ({dosya_yolu}): {e}")
        return None


def onceki_fiyat_oku(dosya_yolu):
    """Önce GitHub'daki kalıcı fiyatı, ardından yerel kaydı kontrol eder."""
    if github_gecmis_aktif():
        icerik, istek_basarili = github_dosya_oku(dosya_yolu)

        if icerik is not None:
            onceki = to_float(icerik)

            if onceki is not None:
                log(
                    "[GEÇMİŞ] Önceki satış fiyatı GitHub'dan okundu: "
                    f"{tr_format(onceki)} TL"
                )
                return onceki

            log(
                f"[GEÇMİŞ UYARISI] GitHub'daki "
                f"{os.path.basename(dosya_yolu)} geçerli fiyat içermiyor."
            )

        elif istek_basarili:
            return yerel_fiyat_oku(dosya_yolu)

        else:
            log(
                "[GEÇMİŞ UYARISI] GitHub'dan geçmiş okunamadı; "
                "yerel dosyaya geri dönülüyor."
            )

    return yerel_fiyat_oku(dosya_yolu)


def fiyat_kaydet(dosya_yolu, satis_str):
    """Geçerli yeni satış fiyatını yerel dosyaya ve GitHub'a kaydeder."""
    val = to_float(satis_str)

    if val is None:
        log(
            f"[GEÇMİŞ] Geçersiz fiyat nedeniyle kayıt korunuyor: "
            f"{satis_str}"
        )
        return

    try:
        with open(dosya_yolu, "w", encoding="utf-8") as f:
            f.write(str(val))

        log(f"[GEÇMİŞ] Yerel fiyat kaydedildi: {tr_format(val)} TL")

    except OSError as e:
        log(f"Fiyat kaydedilemedi ({dosya_yolu}): {e}")

    if github_gecmis_aktif():
        github_dosya_yaz(dosya_yolu, str(val))


# ----------------------------- FİYAT KARŞILAŞTIRMA -----------------------------

def degisim_oku(guncel_satis_str, dosya_yolu, kaynak=""):
    """
    Güncel SATIŞ fiyatını önceki taramada kayıtlı SATIŞ fiyatıyla karşılaştırır.
    Alış fiyatı karşılaştırmada kullanılmaz.
    """
    guncel_satis = to_float(guncel_satis_str)

    if guncel_satis is None:
        log(
            f"[FİYAT KARŞILAŞTIRMA] {kaynak}: Güncel satış fiyatı geçersiz; "
            "karşılaştırma yapılmadı."
        )
        return ""

    onceki_satis = onceki_fiyat_oku(dosya_yolu)

    if onceki_satis is None:
        log(
            f"[FİYAT KARŞILAŞTIRMA] {kaynak}: Önceki kayıt bulunamadı. "
            "Başlangıç fiyatı kaydedilecek; değişim işareti gösterilmeyecek."
        )
        return ""

    fark = round(guncel_satis - onceki_satis, 2)
    fark_metni = tr_format(abs(fark)) or "0,00"

    if fark < 0:
        fark_metni = "-" + fark_metni

    log(
        f"[FİYAT KARŞILAŞTIRMA] {kaynak}: "
        f"Önceki satış={tr_format(onceki_satis)} TL, "
        f"güncel satış={tr_format(guncel_satis)} TL, "
        f"fark={fark_metni} TL"
    )

    if fark > 0.05:
        return f" 🔺 (+{tr_format(fark)} TL)"

    if fark < -0.05:
        return f" 🔻 (-{tr_format(abs(fark))} TL)"

    return " ➖ (Değişmedi)"


def sira_bilgisi(dt):
    bu_ay = dt.month
    sonraki = 1 if bu_ay == 12 else bu_ay + 1

    return {
        "bu_ay_isim": AY_ISIMLERI[bu_ay],
        "bu_ay_kisi": SIRA_LISTESI.get(bu_ay, TANIMSIZ),
        "sonraki_isim": AY_ISIMLERI[sonraki],
        "sonraki_kisi": SIRA_LISTESI.get(sonraki, TANIMSIZ),
    }


def fiyat_satiri_tg(etiket, deger, degisim=""):
    if not gecerli(deger):
        return f"{etiket}: <i>{YOK}</i>\n"

    return (
        f"{etiket}: <b>{html.escape(str(deger))} TL</b>"
        f"{degisim}\n"
    )


# ----------------------------- VERİ ÇEKME -----------------------------

def harem_fiyatlari():
    log("[1/2] Harem Altın verisi çekiliyor...")

    headers = {
        "User-Agent": USER_AGENT,
        "X-Requested-With": "XMLHttpRequest",
        "Referer": "https://www.haremaltin.com/",
        "Origin": "https://www.haremaltin.com",
    }

    simdi = datetime.now(TURKIYE_SAATI)

    form = {
        "tarih1": (simdi - timedelta(days=2)).strftime("%Y-%m-%d"),
        "tarih2": simdi.strftime("%Y-%m-%d"),
        "miktar": "100",
        "kod": "KULCEALTIN",
        "gun_sonu": "0",
    }

    try:
        r = session.post(
            "https://www.haremaltin.com/ajax/kur_degisim",
            data=form,
            headers=headers,
            timeout=5,
        )

        if r.status_code == 200:
            kayitlar = r.json().get("data", {}).get("data", [])

            if kayitlar:
                son = kayitlar[-1]
                alis = tr_format(son.get("alis"))
                satis = tr_format(son.get("satis"))

                if alis and satis:
                    log(
                        f"[OK] Harem (kur_degisim): "
                        f"Alış={alis}, Satış={satis}"
                    )
                    return {"alis": alis, "satis": satis}

    except Exception as e:
        log(f"[UYARI] Harem kur_degisim hatası: {e}")

    try:
        r = session.post(
            "https://www.haremaltin.com/dashboard/ajax/doviz",
            headers=headers,
            timeout=5,
        )

        if r.status_code == 200:
            kulce = r.json().get("data", {}).get("KULCEALTIN", {})
            alis = tr_format(kulce.get("alis"))
            satis = tr_format(kulce.get("satis"))

            if alis and satis:
                log(
                    f"[OK] Harem dashboard: "
                    f"Alış={alis}, Satış={satis}"
                )
                return {"alis": alis, "satis": satis}

    except Exception as e:
        log(f"[UYARI] Harem dashboard hatası: {e}")

    return {"alis": YOK, "satis": YOK}


def solis_fiyatlari():
    log("[2/2] Solis Döviz verisi çekiliyor...")

    data = {"alis": YOK, "satis": YOK}

    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(
                headless=True,
                args=[
                    "--no-sandbox",
                    "--disable-gpu",
                    "--blink-settings=imagesEnabled=false",
                ],
            )

            context = browser.new_context(user_agent=USER_AGENT)
            page = context.new_page()

            page.goto(
                "https://solisdoviz.com.tr/",
                timeout=12000,
                wait_until="domcontentloaded",
            )

            try:
                page.wait_for_selector(
                    "#ss9Kx-24Ayar, #sa9Kx-24Ayar, "
                    "tr:has-text('24 Ayar')",
                    timeout=6000,
                )
            except Exception:
                pass

            satis_el = page.locator("#ss9Kx-24Ayar").first
            alis_el = page.locator("#sa9Kx-24Ayar").first

            alis_txt = (
                alis_el.inner_text().strip()
                if alis_el.count() > 0
                else ""
            )

            satis_txt = (
                satis_el.inner_text().strip()
                if satis_el.count() > 0
                else ""
            )

            if (
                not gecerli(alis_txt)
                or (to_float(alis_txt) or 0) < 500
            ):
                row = page.locator("tr:has-text('24 Ayar')").first

                if row.count() > 0:
                    tds = row.locator("td")

                    if tds.count() >= 3:
                        alis_txt = tds.nth(1).inner_text().strip()
                        satis_txt = tds.nth(2).inner_text().strip()

            browser.close()

            val_alis = to_float(alis_txt)
            val_satis = to_float(satis_txt)

            if (
                val_alis
                and val_satis
                and val_alis > 500
                and val_satis > 500
            ):
                data["alis"] = tr_format(val_alis)
                data["satis"] = tr_format(val_satis)

                log(
                    f"[OK] Solis 24 Ayar: "
                    f"Alış={data['alis']}, Satış={data['satis']}"
                )

                return data

    except Exception as e:
        log(f"[UYARI] Solis çekme hatası: {e}")

    return data


# ----------------------------- GÖNDERİM FONKSİYONLARI -----------------------------

def telegram_gonder(metin):
    if not BOT_TOKEN or not CHAT_ID:
        log("[Telegram] Token veya Chat ID bulunamadı!")
        return

    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

        res = session.post(
            url,
            json={
                "chat_id": CHAT_ID,
                "text": metin,
                "parse_mode": "HTML",
            },
            timeout=5,
        )

        if res.status_code == 200:
            log("[Telegram] Mesaj başarıyla iletildi.")
        else:
            log(f"[Telegram Hatası]: {res.status_code} - {res.text}")

    except Exception as e:
        log(f"[Telegram İstek Hatası]: {e}")


def whatsapp_masaustu_gonder(telefon, metin):
    """Açık Windows WhatsApp uygulamasına mesaj gönderir."""
    if not telefon or "x" in telefon.lower():
        log("[WhatsApp] Geçerli telefon numarası olmadığı için atlandı.")
        return

    try:
        pyperclip.copy(metin)

        os.system(f"start whatsapp://send?phone={telefon}")

        time.sleep(2.5)

        pyautogui.hotkey("ctrl", "v")
        time.sleep(0.3)
        pyautogui.press("enter")

        log(
            f"[OK] WhatsApp Masaüstü üzerinden mesaj gönderildi: {telefon}"
        )

    except Exception as e:
        log(f"[HATA] WhatsApp GUI otomasyon hatası: {e}")


def sirayi_duzelt(veri, kaynak):
    a, s = to_float(veri["alis"]), to_float(veri["satis"])

    if a is not None and s is not None and a > s:
        log(
            f"[DÜZELTME] {kaynak}: Alış/satış ters tespit edildi, "
            "değerler yer değiştiriliyor."
        )

        veri["alis"], veri["satis"] = veri["satis"], veri["alis"]

    return veri


def bildirimleri_gonder(harem, solis):
    log("Bildirimler hazırlanıyor...")

    harem = sirayi_duzelt(harem, "Harem")
    solis = sirayi_duzelt(solis, "Solis")

    simdi = datetime.now(TURKIYE_SAATI)
    zaman = simdi.strftime("%d.%m.%Y %H:%M")
    sira = sira_bilgisi(simdi)

    # Değişim yalnızca satış fiyatına göre hesaplanır.
    d_harem = degisim_oku(
        harem["satis"],
        FIYAT_DOSYASI_HAREM,
        "Harem Altın",
    )

    d_solis = degisim_oku(
        solis["satis"],
        FIYAT_DOSYASI_SOLIS,
        "Solis Döviz",
    )

    # 1. Telegram mesajı
    mesaj_tg = (
        "🔔 <b>CANLI ALTIN FİYATLARI</b>\n\n"
        "🏛 <b>Harem Altın (Külçe Gram):</b>\n"
        f"{fiyat_satiri_tg('Satış', harem['satis'], d_harem)}"
        f"{fiyat_satiri_tg('Alış', harem['alis'])}\n"
        "🪙 <b>Solis Döviz (24 Ayar):</b>\n"
        f"{fiyat_satiri_tg('Satış', solis['satis'], d_solis)}"
        f"{fiyat_satiri_tg('Alış', solis['alis'])}\n"
        f"🎯 <b>Bu Ay Sıra Kimde? ({sira['bu_ay_isim']}):</b> "
        f"<b>{html.escape(sira['bu_ay_kisi'])}</b>\n"
        f"⏭️ <i>Gelecek Ay ({sira['sonraki_isim']}): "
        f"{html.escape(sira['sonraki_kisi'])}</i>\n\n"
        f"🕒 Zaman: <b>{zaman}</b>"
    )

    telegram_gonder(mesaj_tg)

    # 2. WhatsApp mesajı
    mesaj_wa = (
        "🔔 *CANLI ALTIN FİYATLARI*\n\n"
        "🏛 *Harem Altın (Külçe Gram):*\n"
        f"Satış: {harem['satis']} TL{d_harem}\n"
        f"Alış: {harem['alis']} TL\n\n"
        "🪙 *Solis Döviz (24 Ayar):*\n"
        f"Satış: {solis['satis']} TL{d_solis}\n"
        f"Alış: {solis['alis']} TL\n\n"
        f"🎯 *Bu Ay Sıra Kimde? ({sira['bu_ay_isim']}):* "
        f"*{sira['bu_ay_kisi']}*\n"
        f"⏭️ _Gelecek Ay ({sira['sonraki_isim']}): "
        f"{sira['sonraki_kisi']}_\n\n"
        f"🕒 Zaman: *{zaman}*"
    )

    whatsapp_masaustu_gonder(GIRAY_TEL_NO, mesaj_wa)

    # 3. IBAN gönderimi
    iban = IBAN_LISTESI.get(sira["bu_ay_kisi"], "").strip()

    if iban and iban != "TR...":
        time.sleep(1)
        telegram_gonder(f"<code>{html.escape(iban)}</code>")
        whatsapp_masaustu_gonder(GIRAY_TEL_NO, iban)

        log(f"[OK] {sira['bu_ay_kisi']} için IBAN iletildi.")

    # Karşılaştırma tamamlandıktan sonra yeni fiyatları kaydet.
    fiyat_kaydet(FIYAT_DOSYASI_HAREM, harem["satis"])
    fiyat_kaydet(FIYAT_DOSYASI_SOLIS, solis["satis"])

    log("[TAMAMLANDI]")


if __name__ == "__main__":
    harem = harem_fiyatlari()
    solis = solis_fiyatlari()
    bildirimleri_gonder(harem, solis)
