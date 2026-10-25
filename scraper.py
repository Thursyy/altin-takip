import base64
import html
import logging
import os
import re
import socket
import time
from datetime import datetime, timedelta, timezone
from urllib.parse import quote

import requests
from playwright.sync_api import sync_playwright


# ----------------- AYARLAR -----------------

BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN", "")
CHAT_ID = os.getenv("TELEGRAM_CHAT_ID", "552020920")

BASE_DIR = os.path.dirname(os.path.abspath(__file__))

FIYAT_DOSYASI_HAREM = os.path.join(BASE_DIR, "son_fiyat.txt")
FIYAT_DOSYASI_SOLIS = os.path.join(BASE_DIR, "son_fiyat_solis.txt")

# GitHub Actions ortam değişkenleri
GITHUB_API_TOKEN = os.getenv("GITHUB_TOKEN", "")
GITHUB_REPOSITORY = os.getenv("GITHUB_REPOSITORY", "")
GITHUB_BRANCH = os.getenv("GITHUB_REF_NAME", "main")
GITHUB_WORKSPACE = os.getenv("GITHUB_WORKSPACE", BASE_DIR)

TURKIYE_SAATI = timezone(timedelta(hours=3))
YOK = "❌ Alınamadı"
TANIMSIZ = "Belirlenmedi"

USER_AGENT = (
    "Mozilla/5.0 (Windows NT 10.0; Win64; x64) "
    "AppleWebKit/537.36 (KHTML, like Gecko) "
    "Chrome/124.0.0.0 Safari/537.36"
)


# ----------------- BAĞLANTI -----------------

_orig_getaddrinfo = socket.getaddrinfo


def _ipv4_only_getaddrinfo(
    host, port, family=0, type=0, proto=0, flags=0
):
    return _orig_getaddrinfo(
        host, port, socket.AF_INET, type, proto, flags
    )


socket.getaddrinfo = _ipv4_only_getaddrinfo

session = requests.Session()


# ----------------- SIRA LİSTESİ -----------------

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
    "Vildan": "TR.09*809809..",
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


# ----------------- LOG -----------------

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(message)s",
    datefmt="%H:%M:%S",
)

log = logging.info


# ----------------- SAYI İŞLEMLERİ -----------------

def to_float(val):
    """Türkçe ve uluslararası sayı gösterimlerini dönüştürür."""
    if val is None:
        return None

    temiz = str(val).strip()
    temiz = temiz.replace("\u00a0", "").replace(" ", "")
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
        sayi = float(temiz)
        return sayi if sayi > 0 else None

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


# ----------------- GITHUB FİYAT GEÇMİŞİ -----------------

def github_gecmis_aktif():
    return bool(GITHUB_API_TOKEN and GITHUB_REPOSITORY)


def github_repo_yolu(dosya_yolu):
    """Yerel dosya yolunu depo içindeki göreli yola dönüştürür."""
    try:
        yol = os.path.relpath(
            dosya_yolu,
            GITHUB_WORKSPACE,
        )
    except ValueError:
        yol = os.path.basename(dosya_yolu)

    return yol.replace(os.sep, "/")


def github_headers():
    return {
        "Authorization": f"Bearer {GITHUB_API_TOKEN}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def github_dosya_url(dosya_yolu):
    repo_yolu = github_repo_yolu(dosya_yolu)

    return (
        f"https://api.github.com/repos/"
        f"{GITHUB_REPOSITORY}/contents/"
        f"{quote(repo_yolu, safe='/')}"
    )


def github_fiyat_oku(dosya_yolu):
    """
    Her çalıştırmada fiyat geçmişini GitHub'daki son sürümden okur.

    Başarı durumunda (fiyat, True),
    dosya henüz yoksa (None, True),
    bağlantı veya yetki hatasında (None, False) döndürür.
    """
    if not github_gecmis_aktif():
        return None, False

    url = github_dosya_url(dosya_yolu)
    repo_yolu = github_repo_yolu(dosya_yolu)

    try:
        response = session.get(
            url,
            headers=github_headers(),
            params={"ref": GITHUB_BRANCH},
            timeout=15,
        )

        if response.status_code == 404:
            log(
                f"[GEÇMİŞ] GitHub'da henüz {repo_yolu} yok; "
                "ilk fiyat kaydedilecek."
            )
            return None, True

        if response.status_code != 200:
            log(
                f"[GITHUB OKUMA HATASI] {repo_yolu}: "
                f"HTTP {response.status_code} - "
                f"{response.text[:300]}"
            )
            return None, False

        content = base64.b64decode(
            response.json().get("content", "")
        ).decode("utf-8").strip()

        fiyat = to_float(content)

        if fiyat is None:
            log(
                f"[GEÇMİŞ UYARISI] GitHub dosyasında geçerli "
                f"fiyat bulunamadı: {repo_yolu}"
            )
            return None, True

        log(
            f"[GEÇMİŞ] GitHub'daki SON satış fiyatı okundu: "
            f"{tr_format(fiyat)} TL "
            f"({repo_yolu}, dal={GITHUB_BRANCH})"
        )

        return fiyat, True

    except Exception as e:
        log(f"[GITHUB OKUMA HATASI] {repo_yolu}: {e}")
        return None, False


def github_fiyat_yaz(dosya_yolu, fiyat):
    """
    Güncel fiyatı GitHub deposuna doğrudan kaydeder.
    Sonraki çalıştırma bu yeni fiyatı okuyacaktır.
    """
    if not github_gecmis_aktif():
        log(
            "[GITHUB KAYIT HATASI] GITHUB_TOKEN veya "
            "GITHUB_REPOSITORY eksik."
        )
        return False

    url = github_dosya_url(dosya_yolu)
    repo_yolu = github_repo_yolu(dosya_yolu)

    try:
        # Güncel dosya SHA değerini al.
        mevcut = session.get(
            url,
            headers=github_headers(),
            params={"ref": GITHUB_BRANCH},
            timeout=15,
        )

        sha = None

        if mevcut.status_code == 200:
            sha = mevcut.json().get("sha")

        elif mevcut.status_code != 404:
            log(
                f"[GITHUB KAYIT HATASI] SHA alınamadı: "
                f"{repo_yolu}, HTTP {mevcut.status_code} - "
                f"{mevcut.text[:300]}"
            )
            return False

        payload = {
            "message": f"Son altın satış fiyatı güncellendi: {repo_yolu}",
            "content": base64.b64encode(
                str(fiyat).encode("utf-8")
            ).decode("ascii"),
            "branch": GITHUB_BRANCH,
        }

        # Dosya varsa mevcut SHA gereklidir.
        if sha:
            payload["sha"] = sha

        response = session.put(
            url,
            headers=github_headers(),
            json=payload,
            timeout=15,
        )

        if response.status_code in (200, 201):
            log(
                f"[GEÇMİŞ OK] GitHub'a kaydedildi: "
                f"{repo_yolu} = {tr_format(fiyat)} TL"
            )
            return True

        log(
            f"[GITHUB KAYIT HATASI] {repo_yolu}: "
            f"HTTP {response.status_code} - "
            f"{response.text[:500]}"
        )
        return False

    except Exception as e:
        log(f"[GITHUB KAYIT HATASI] {repo_yolu}: {e}")
        return False


def yerel_fiyat_oku(dosya_yolu):
    """Yerel dosyayı yedek olarak okur."""
    if not os.path.exists(dosya_yolu):
        return None

    try:
        with open(dosya_yolu, "r", encoding="utf-8") as dosya:
            return to_float(dosya.read().strip())

    except OSError as e:
        log(f"[GEÇMİŞ HATASI] Yerel fiyat okunamadı: {e}")
        return None


def onceki_fiyat_oku(dosya_yolu):
    """
    Öncelikle GitHub'daki son fiyatı okur.
    GitHub erişilemezse yerel dosyayı yedek olarak kullanır.
    """
    if github_gecmis_aktif():
        fiyat, basarili = github_fiyat_oku(dosya_yolu)

        if fiyat is not None:
            return fiyat

        if not basarili:
            log(
                "[GEÇMİŞ UYARISI] GitHub'dan okunamadı; "
                "yerel dosya yedeği deneniyor."
            )

    return yerel_fiyat_oku(dosya_yolu)


def fiyat_kaydet(dosya_yolu, satis_str):
    """
    Geçerli son satış fiyatını yerel dosyaya ve GitHub'a kaydeder.
    Geçersiz fiyat, önceki geçerli kaydı silmez.
    """
    fiyat = to_float(satis_str)

    if fiyat is None:
        log(
            "[GEÇMİŞ] Geçersiz fiyat nedeniyle önceki kayıt "
            f"korunuyor: {satis_str}"
        )
        return

    # Yerel kopya.
    try:
        with open(dosya_yolu, "w", encoding="utf-8") as dosya:
            dosya.write(str(fiyat))

        log(
            f"[GEÇMİŞ] Yerel son fiyat kaydedildi: "
            f"{tr_format(fiyat)} TL"
        )

    except OSError as e:
        log(f"[GEÇMİŞ HATASI] Yerel dosyaya yazılamadı: {e}")

    # Kalıcı ve asıl kayıt.
    if github_gecmis_aktif():
        github_fiyat_yaz(dosya_yolu, fiyat)


# ----------------- FİYAT KARŞILAŞTIRMA -----------------

def degisim_oku(guncel_satis_str, dosya_yolu, kaynak=""):
    """Yalnızca güncel ve önceki SATIŞ fiyatını karşılaştırır."""
    guncel = to_float(guncel_satis_str)

    if guncel is None:
        log(
            f"[FİYAT KARŞILAŞTIRMA] {kaynak}: "
            "Güncel satış fiyatı geçersiz; karşılaştırma yapılmadı."
        )
        return ""

    onceki = onceki_fiyat_oku(dosya_yolu)

    if onceki is None:
        log(
            f"[FİYAT KARŞILAŞTIRMA] {kaynak}: "
            "Önceki fiyat bulunamadı; başlangıç fiyatı oluşturulacak."
        )
        return ""

    fark = round(guncel - onceki, 2)

    fark_sayi = (
        f"{abs(fark):,.2f}"
        .replace(",", "X")
        .replace(".", ",")
        .replace("X", ".")
    )

    fark_log = f"-{fark_sayi}" if fark < 0 else f"+{fark_sayi}"

    log(
        f"[FİYAT KARŞILAŞTIRMA] {kaynak}: "
        f"Önceki satış={tr_format(onceki)} TL, "
        f"güncel satış={tr_format(guncel)} TL, "
        f"fark={fark_log} TL"
    )

    if fark > 0.05:
        return f" 🔺 (+{tr_format(fark)} TL)"

    if fark < -0.05:
        return f" 🔻 (-{tr_format(abs(fark))} TL)"

    return " ➖ (Değişmedi)"


# ----------------- SIRA BİLGİSİ -----------------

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


# ----------------- HAREM ALTIN VERİSİ -----------------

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
                        f"[OK] Harem: Alış={alis}, Satış={satis}"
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


# ----------------- SOLİS DÖVİZ VERİSİ -----------------

def solis_fiyatlari():
    log("[2/2] Solis Döviz verisi çekiliyor...")

    data = {"alis": YOK, "satis": YOK}
    browser = None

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

            val_alis = to_float(alis_txt)
            val_satis = to_float(satis_txt)

            if (
                val_alis is not None
                and val_satis is not None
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
        log(f"[UYARI] Solis fiyat çekme hatası: {e}")

    finally:
        if browser is not None:
            try:
                browser.close()
            except Exception:
                pass

    return data


# ----------------- TELEGRAM GÖNDERİMİ -----------------

def telegram_gonder(metin):
    if not BOT_TOKEN or not CHAT_ID:
        log("[Telegram] Token veya Chat ID bulunamadı!")
        return False

    try:
        url = f"https://api.telegram.org/bot{BOT_TOKEN}/sendMessage"

        res = session.post(
            url,
            json={
                "chat_id": CHAT_ID,
                "text": metin,
                "parse_mode": "HTML",
            },
            timeout=10,
        )

        if res.status_code == 200 and res.json().get("ok") is True:
            log("[Telegram] Mesaj başarıyla gönderildi.")
            return True

        log(
            f"[Telegram Hatası]: "
            f"{res.status_code} - {res.text[:500]}"
        )
        return False

    except Exception as e:
        log(f"[Telegram İstek Hatası]: {e}")
        return False


# ----------------- ALIŞ/SATIŞ SIRASINI DÜZELT -----------------

def sirayi_duzelt(veri, kaynak):
    alis = to_float(veri["alis"])
    satis = to_float(veri["satis"])

    if alis is not None and satis is not None and alis > satis:
        log(
            f"[DÜZELTME] {kaynak}: Alış/satış ters tespit edildi; "
            "değerler yer değiştiriliyor."
        )

        veri["alis"], veri["satis"] = veri["satis"], veri["alis"]

    return veri


# ----------------- BİLDİRİM HAZIRLA -----------------

def bildirimleri_gonder(harem, solis):
    log("Bildirimler hazırlanıyor...")

    harem = sirayi_duzelt(harem, "Harem")
    solis = sirayi_duzelt(solis, "Solis")

    simdi = datetime.now(TURKIYE_SAATI)
    zaman = simdi.strftime("%d.%m.%Y %H:%M")
    sira = sira_bilgisi(simdi)

    # Önce GitHub'daki son kayıt okunup karşılaştırılır.
    # Yeni fiyatlar, karşılaştırma tamamlandıktan sonra kaydedilir.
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

    # Gerçek IBAN tanımlanmışsa ayrıca Telegram'a gönder.
    iban = IBAN_LISTESI.get(sira["bu_ay_kisi"], "").strip()

    if iban and iban != "TR...":
        time.sleep(1)
        telegram_gonder(f"<code>{html.escape(iban)}</code>")
        log(
            f"[OK] {sira['bu_ay_kisi']} için "
            "IBAN Telegram üzerinden gönderildi."
        )

    # Son geçerli SATIŞ fiyatları bir sonraki çalıştırma için kaydedilir.
    fiyat_kaydet(FIYAT_DOSYASI_HAREM, harem["satis"])
    fiyat_kaydet(FIYAT_DOSYASI_SOLIS, solis["satis"])

    log("[TAMAMLANDI]")


# ----------------- ÇALIŞTIR -----------------

if __name__ == "__main__":
    harem = harem_fiyatlari()
    solis = solis_fiyatlari()
    bildirimleri_gonder(harem, solis)
