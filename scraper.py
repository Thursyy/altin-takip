if onceki_fiyat is not None and guncel_satis is not None:
      fark = guncel_satis - onceki_fiyat
      if fark > 0.05:
        # Fiyat arttığında: Kırmızı yukarı ok
        degisim_oku = f" 🔺 (+{fark:.2f} TL)"
      elif fark < -0.05:
        # Fiyat düştüğünde: Yeşil aşağı gösterge
        degisim_oku = f" 🟢 🔽 ({fark:.2f} TL)"
      else:
        degisim_oku = " ➖ (Değişmedi)"
