"""Başlatma:  python -m stoknokta [--db dosya.db] [--ornek-veri]"""
import argparse
import os
import sys
from datetime import date, timedelta
from pathlib import Path

from PySide6.QtGui import QIcon

from .arayuz import AnaPencere, uygulama_olustur
from .db import Veritabani


def varsayilan_yol():
    k = Path(os.environ.get("STOKNOKTA_VERI") or Path.home() / "StokNokta"); k.mkdir(parents=True, exist_ok=True)
    return str(k / "stok.db")


def ornek_veri(db):
    """Bisiklet örneği: reçete, stok, talep ve açık sipariş."""
    if db.malzemeler():
        return
    b = db.malzeme_kaydet("BSK-01", "Şehir bisikleti", "adet", "Mamul", tedarik_gun=2)
    c = db.malzeme_kaydet("CRC-10", "Çelik çerçeve", "adet", "Yarı mamul", min_stok=2, tedarik_gun=5)
    t = db.malzeme_kaydet("TKR-20", "Tekerlek takımı", "adet", "Yarı mamul", tedarik_gun=3)
    j = db.malzeme_kaydet("JNT-26", "26'' jant", "adet", "Hammadde", min_stok=10, tedarik_gun=10, parti=10)
    s = db.malzeme_kaydet("TEL-02", "Jant teli", "adet", "Hammadde", tedarik_gun=7, parti=100, min_parti=200)
    g = db.malzeme_kaydet("GRS-05", "Gres 400 g", "adet", "Ticari mal", min_stok=5, tedarik_gun=4)
    db.recete_ekle(b, c, 1); db.recete_ekle(b, t, 2); db.recete_ekle(t, j, 1); db.recete_ekle(t, s, 36)
    for mid, q in ((c, 4), (t, 5), (j, 12), (s, 500), (g, 3)):
        db.hareket_ekle(mid, "GIRIS", q, "Açılış stoğu")
    db.talep_ekle(b, 10, date.today() + timedelta(days=30), "Bayi siparişi")
    db.talep_ekle(b, 6, date.today() + timedelta(days=45), "Bayi siparişi 2")
    db.siparis_ekle(j, 20, date.today() + timedelta(days=12), aciklama="Tedarikçi siparişi")


def main(argv=None):
    p = argparse.ArgumentParser(prog="stoknokta"); p.add_argument("--db"); p.add_argument("--ornek-veri", action="store_true")
    a = p.parse_args(argv)
    app = uygulama_olustur()
    ikon = Path(__file__).resolve().parent.parent / "assets" / "icon.png"
    if ikon.exists():
        app.setWindowIcon(QIcon(str(ikon)))
    db = Veritabani(a.db or varsayilan_yol())
    if a.ornek_veri:
        ornek_veri(db)
    w = AnaPencere(db); w.show()
    return app.exec()


if __name__ == "__main__":
    sys.exit(main())
