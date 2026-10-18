def get_harem_prices():
  with sync_playwright() as p:
    # Makinede hazır bulunan Google Chrome'u doğrudan başlatır
    browser = p.chromium.launch(
        channel="chrome",
        headless=True,
        args=[
            "--disable-gpu",
            "--disable-dev-shm-usage",
            "--no-sandbox",
            "--blink-settings=imagesEnabled=false",
        ],
    )
    context = browser.new_context(
        viewport={"width": 800, "height": 600},
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0.0.0 Safari/537.36",
    )
    page = context.new_page()

    # Resim, font ve stilleri engelle
    page.route(
        "**/*",
        lambda route: (
            route.abort()
            if route.request.resource_type in ["image", "font", "media"]
            else route.continue_()
        ),
    )

    page.goto(
        "https://www.haremaltin.com/grafik?tip=altin&birim=KULCEALTIN",
        wait_until="domcontentloaded",
        timeout=30000,
    )

    satis_el = page.locator("#priceSatis")
    alis_el = page.locator("#priceAlis")

    satis_el.wait_for(state="visible", timeout=15000)

    # Değer dolduğu an beklemeden çek
    page.wait_for_function(
        "document.querySelector('#priceSatis') && document.querySelector('#priceSatis').innerText.trim().length > 0",
        timeout=10000,
    )

    satis = satis_el.inner_text().strip()
    alis = alis_el.inner_text().strip()

    browser.close()
    return alis, satis
