import os, sys
from datetime import date, timedelta
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import pytest
from stoknokta import mrp
from stoknokta.db import StokHatasi, Veritabani

BUGUN = date(2026, 12, 26)


@pytest.fixture
def db():
    d = Veritabani()
    ids = {}
    ids["bisiklet"] = d.malzeme_kaydet("BSK", "Bisiklet", "adet", "Mamul", tedarik_gun=2)
    ids["cerceve"] = d.malzeme_kaydet("CRC", "Çerçeve", "adet", "Yarı mamul", tedarik_gun=5)
    ids["tekerlek"] = d.malzeme_kaydet("TKR", "Tekerlek", "adet", "Yarı mamul", tedarik_gun=3)
    ids["jant"] = d.malzeme_kaydet("JNT", "Jant", "adet", "Hammadde", tedarik_gun=10, parti=10)
    ids["teli"] = d.malzeme_kaydet("TEL", "Teli", "adet", "Hammadde", tedarik_gun=7, parti=100, min_parti=200)
    d.ids = ids
    d.recete_ekle(ids["bisiklet"], ids["cerceve"], 1); d.recete_ekle(ids["bisiklet"], ids["tekerlek"], 2)
    d.recete_ekle(ids["tekerlek"], ids["jant"], 1); d.recete_ekle(ids["tekerlek"], ids["teli"], 36)
    return d


def test_stok_hareketleri(db):
    j = db.ids["jant"]
    db.hareket_ekle(j, "GIRIS", 50); db.hareket_ekle(j, "CIKIS", 20)
    assert db.stok(j) == 30
    with pytest.raises(StokHatasi):
        db.hareket_ekle(j, "CIKIS", 31)                                 # negatif stok engellenir
    db.hareket_ekle(j, "SAYIM", 28)
    assert db.stok(j) == 28 and db.hareketler(j)[0]["fark"] == -2
    for kotu in (("GIRIS", 0), ("GIRIS", -5), ("CIKIS", 0)):
        with pytest.raises(StokHatasi):
            db.hareket_ekle(j, *kotu)
    assert {m["kod"]: m["stok"] for m in db.malzemeler()}["JNT"] == 28

def test_malzeme_dogrulama(db):
    with pytest.raises(StokHatasi):
        db.malzeme_kaydet("JNT", "Tekrar")                              # aynı kod
    with pytest.raises(StokHatasi):
        db.malzeme_kaydet("", "Adsız"); 
    with pytest.raises(StokHatasi):
        db.malzeme_kaydet("X1", "x", parti=0)

def test_recete_dongu_engeli(db):
    i = db.ids
    with pytest.raises(StokHatasi):
        db.recete_ekle(i["jant"], i["bisiklet"], 1)                      # jant → bisiklet → … → jant
    with pytest.raises(StokHatasi):
        db.recete_ekle(i["jant"], i["jant"], 1)

def test_patlatma(db):
    i = db.ids
    liste = db.malzeme_ihtiyaci(i["bisiklet"], 10)
    q = {k: v for _, _, k, _, _, v in liste}
    assert q == {"CRC": 10, "TKR": 20, "JNT": 20, "TEL": 720}
    assert [s for s, *_ in liste] == [1, 1, 2, 2]

def test_mrp_stoksuz(db):
    i = db.ids
    db.talep_ekle(i["bisiklet"], 10, BUGUN + timedelta(days=30))
    o = {x.kod: x for x in db.mrp_hesapla(BUGUN)}
    assert o["BSK"].miktar == 10 and o["BSK"].siparis_tarihi == BUGUN + timedelta(days=28)
    assert o["CRC"].miktar == 10 and o["CRC"].ihtiyac_tarihi == BUGUN + timedelta(days=28)
    assert o["TKR"].miktar == 20 and o["TKR"].siparis_tarihi == BUGUN + timedelta(days=25)
    assert o["JNT"].miktar == 20 and o["JNT"].siparis_tarihi == BUGUN + timedelta(days=15)      # parti 10'un katı
    assert o["TEL"].miktar == 800 and o["TEL"].siparis_tarihi == BUGUN + timedelta(days=18)      # 720 → 100'ün katı = 800

def test_mrp_stok_ve_acik_siparis(db):
    i = db.ids
    db.hareket_ekle(i["cerceve"], "GIRIS", 4); db.hareket_ekle(i["tekerlek"], "GIRIS", 5)
    db.talep_ekle(i["bisiklet"], 10, BUGUN + timedelta(days=30))
    db.siparis_ekle(i["jant"], 8, BUGUN + timedelta(days=10))
    o = {x.kod: x for x in db.mrp_hesapla(BUGUN)}
    assert o["CRC"].miktar == 6                                          # 10 − stok 4
    assert o["TKR"].miktar == 15                                         # 20 − stok 5
    assert o["JNT"].miktar == 10                                         # 15 − açık sipariş 8 = 7 → parti 10
    assert o["TEL"].miktar == 600                                        # 15 × 36 = 540 → 600

def test_mrp_stok_yeterliyse_oneri_yok(db):
    i = db.ids
    db.hareket_ekle(i["bisiklet"], "GIRIS", 12)
    db.talep_ekle(i["bisiklet"], 10, BUGUN + timedelta(days=5))
    assert db.mrp_hesapla(BUGUN) == []

def test_mrp_emniyet_stogu(db):
    j = db.ids["jant"]
    db.malzeme_kaydet("JNT", "Jant", "adet", "Hammadde", min_stok=15, tedarik_gun=10, parti=10, id=j)
    db.hareket_ekle(j, "GIRIS", 30)
    db.talep_ekle(j, 20, BUGUN + timedelta(days=20))                      # 30−20=10 < 15 → 5 eksik → parti 10
    o = db.mrp_hesapla(BUGUN)
    assert len(o) == 1 and o[0].miktar == 10

def test_mrp_gecikmis_siparis_isareti(db):
    i = db.ids
    db.talep_ekle(i["bisiklet"], 1, BUGUN + timedelta(days=3))
    o = {x.kod: x for x in db.mrp_hesapla(BUGUN)}
    assert o["CRC"].gecikmis and o["JNT"].gecikmis and not o["BSK"].gecikmis    # BSK: 1 gün sonra, CRC: −4 gün

def test_mrp_cok_talep_tarih_sirasi(db):
    j = db.ids["jant"]
    db.talep_ekle(j, 10, BUGUN + timedelta(days=30)); db.talep_ekle(j, 10, BUGUN + timedelta(days=20))
    db.hareket_ekle(j, "GIRIS", 10)
    o = db.mrp_hesapla(BUGUN)
    assert len(o) == 1 and o[0].ihtiyac_tarihi == BUGUN + timedelta(days=30) and o[0].miktar == 10   # ilk 10 stoktan, ikincisi sipariş

def test_siparis_teslim_alma(db):
    j = db.ids["jant"]
    s = db.siparis_ekle(j, 25, BUGUN)
    db.siparis_teslim_al(s)
    assert db.stok(j) == 25 and db.siparisler() == []
    with pytest.raises(StokHatasi):
        db.siparis_teslim_al(s)                                          # iki kez teslim alınamaz

def test_malzeme_silinince_iliskili_kayitlar_gider(db):
    i = db.ids
    db.malzeme_sil(i["jant"])
    assert all(r["kod"] != "JNT" for r in db.recete(i["tekerlek"]))

def test_kullanildigi_yerler(db):
    assert [r["kod"] for r in db.kullanildigi_yerler(db.ids["jant"])] == ["TKR"]

def test_seviye_sirasi_dongu():
    with pytest.raises(mrp.DonguHatasi):
        mrp.seviye_sirasi([1, 2, 3], [(1, 2, 1), (2, 3, 1), (3, 1, 1)])
