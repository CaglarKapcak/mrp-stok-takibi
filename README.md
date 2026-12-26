<p align="center"><img src="assets/logo.png" width="120" alt="StokNokta"></p>

# StokNokta — Stok Takibi ve Basit MRP

Küçük atölye ve üretim işletmeleri için stok, reçete (BOM) ve malzeme ihtiyaç planlaması (MRP) uygulaması.
Python + PySide6 + SQLite.

![MRP](docs/mrp.png)

## Özellikler
- **Stok:** malzeme kartı (tür, birim, minimum stok, tedarik süresi, parti katı), giriş / çıkış / sayım düzeltme,
  negatif stok engeli, kritik ve tükenen stok uyarısı, Excel/CSV dışa aktarma
- **Hareketler:** tüm giriş/çıkış geçmişi, malzemeye göre süzme
- **Reçete:** çok seviyeli ürün ağacı, "kullanıldığı yerler", döngü engeli, çok seviyeli malzeme ihtiyacı (patlatma) ve eksik miktar
- **Talep ve siparişler:** bağımsız talepler, açık siparişler, teslim alınca otomatik stok girişi
- **MRP:** zaman fazlı planlama — eldeki stok, açık siparişler, emniyet stoğu, parti katı/en az sipariş ve tedarik süresiyle
  planlı sipariş önerileri; tedarik süresi yetmeyenler "gecikmiş" işaretlenir; öneriler tek tıkla siparişe dönüştürülür

## Kurulum
    python -m pip install -r requirements.txt
    python -m stoknokta --ornek-veri      # bisiklet örneğiyle aç
Veritabanı: `%USERPROFILE%\StokNokta\stok.db` (`STOKNOKTA_VERI` ortam değişkeni ya da `--db` ile değişir).

## MRP mantığı
Bağımsız talepler reçete boyunca patlatılır. Her malzeme için ihtiyaçlar tarih sırasıyla eldeki stok ve açık siparişlerle karşılanır;
emniyet stoğunun altına düşen miktar parti katına yuvarlanarak planlı siparişe çevrilir. Siparişin verilme tarihi
(ihtiyaç − tedarik süresi) bileşenlerin ihtiyaç tarihidir.

## Test
    python -m pip install pytest
    python -m pytest tests -q
Bisiklet örneği elle hesaplanmış sonuçlarla sınanır (stoksuz, stoklu, açık siparişli, emniyet stoklu, gecikmeli, parti yuvarlamalı), döngü engeli ve arayüz akışı dahil.
