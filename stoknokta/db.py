"""SQLite veri katmanı: malzeme, stok hareketi, reçete, talep, sipariş."""
import sqlite3
import threading
from datetime import date, datetime

from . import mrp

TURLER = ["Hammadde", "Yarı mamul", "Mamul", "Ticari mal"]

SEMA = """
CREATE TABLE IF NOT EXISTS malzeme (
    id INTEGER PRIMARY KEY AUTOINCREMENT, kod TEXT NOT NULL UNIQUE, ad TEXT NOT NULL, birim TEXT NOT NULL DEFAULT 'adet',
    tur TEXT NOT NULL DEFAULT 'Hammadde', min_stok REAL NOT NULL DEFAULT 0, tedarik_gun INTEGER NOT NULL DEFAULT 0,
    parti REAL NOT NULL DEFAULT 1, min_parti REAL NOT NULL DEFAULT 0, notlar TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS hareket (
    id INTEGER PRIMARY KEY AUTOINCREMENT, malzeme_id INTEGER NOT NULL REFERENCES malzeme(id) ON DELETE CASCADE,
    tarih TEXT NOT NULL, tur TEXT NOT NULL CHECK (tur IN ('GIRIS','CIKIS','SAYIM')), miktar REAL NOT NULL,
    fark REAL NOT NULL, aciklama TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS recete (
    ust_id INTEGER NOT NULL REFERENCES malzeme(id) ON DELETE CASCADE, alt_id INTEGER NOT NULL REFERENCES malzeme(id) ON DELETE CASCADE,
    miktar REAL NOT NULL CHECK (miktar > 0), PRIMARY KEY (ust_id, alt_id));
CREATE TABLE IF NOT EXISTS talep (
    id INTEGER PRIMARY KEY AUTOINCREMENT, malzeme_id INTEGER NOT NULL REFERENCES malzeme(id) ON DELETE CASCADE,
    miktar REAL NOT NULL CHECK (miktar > 0), tarih TEXT NOT NULL, aciklama TEXT DEFAULT '');
CREATE TABLE IF NOT EXISTS siparis (
    id INTEGER PRIMARY KEY AUTOINCREMENT, malzeme_id INTEGER NOT NULL REFERENCES malzeme(id) ON DELETE CASCADE,
    miktar REAL NOT NULL CHECK (miktar > 0), beklenen_tarih TEXT NOT NULL, durum TEXT NOT NULL DEFAULT 'ACIK',
    siparis_tarihi TEXT, aciklama TEXT DEFAULT '');
"""


class StokHatasi(ValueError):
    pass


def tarih_yaz(d):
    return d.isoformat() if isinstance(d, date) else str(d)


def tarih_oku(s):
    return datetime.strptime(s, "%Y-%m-%d").date()


class Veritabani:
    def __init__(self, yol=":memory:"):
        self.baglanti = sqlite3.connect(yol, check_same_thread=False)
        self.baglanti.row_factory = sqlite3.Row
        self.baglanti.execute("PRAGMA foreign_keys = ON")
        self.baglanti.executescript(SEMA)
        self.kilit = threading.RLock()

    def _calistir(self, sql, args=()):
        with self.kilit:
            c = self.baglanti.execute(sql, args); self.baglanti.commit(); return c

    def _sorgu(self, sql, args=()):
        with self.kilit:
            return self.baglanti.execute(sql, args).fetchall()

    # ---------------------------------------------------------------- malzeme
    def malzeme_kaydet(self, kod, ad, birim="adet", tur="Hammadde", min_stok=0, tedarik_gun=0, parti=1, min_parti=0, notlar="", id=None):
        kod, ad = kod.strip(), ad.strip()
        if not kod or not ad:
            raise StokHatasi("Malzeme kodu ve adı boş olamaz.")
        if min_stok < 0 or tedarik_gun < 0 or parti <= 0 or min_parti < 0:
            raise StokHatasi("Minimum stok, tedarik süresi ve parti negatif olamaz; parti 0'dan büyük olmalı.")
        try:
            if id is None:
                return self._calistir("INSERT INTO malzeme(kod,ad,birim,tur,min_stok,tedarik_gun,parti,min_parti,notlar) VALUES(?,?,?,?,?,?,?,?,?)",
                                      (kod, ad, birim, tur, min_stok, tedarik_gun, parti, min_parti, notlar)).lastrowid
            self._calistir("UPDATE malzeme SET kod=?,ad=?,birim=?,tur=?,min_stok=?,tedarik_gun=?,parti=?,min_parti=?,notlar=? WHERE id=?",
                           (kod, ad, birim, tur, min_stok, tedarik_gun, parti, min_parti, notlar, id))
            return id
        except sqlite3.IntegrityError:
            raise StokHatasi(f"'{kod}' kodlu malzeme zaten var.")

    def malzeme_sil(self, id):
        self._calistir("DELETE FROM malzeme WHERE id=?", (id,))

    def malzeme_getir(self, id):
        r = self._sorgu("SELECT * FROM malzeme WHERE id=?", (id,))
        return r[0] if r else None

    def malzemeler(self):
        """Stok miktarı ve durumuyla birlikte."""
        return self._sorgu("""SELECT m.*, COALESCE((SELECT SUM(fark) FROM hareket h WHERE h.malzeme_id=m.id),0) AS stok
                              FROM malzeme m ORDER BY m.kod""")

    def stok(self, id):
        return self._sorgu("SELECT COALESCE(SUM(fark),0) s FROM hareket WHERE malzeme_id=?", (id,))[0]["s"]

    # --------------------------------------------------------------- hareket
    def hareket_ekle(self, malzeme_id, tur, miktar, aciklama="", tarih=None):
        """tur: GIRIS | CIKIS | SAYIM (sayımda miktar = sayılan toplam)."""
        if miktar < 0 or (tur != "SAYIM" and miktar == 0):
            raise StokHatasi("Miktar pozitif olmalı.")
        with self.kilit:
            mevcut = self.stok(malzeme_id)
            if tur == "GIRIS":
                fark = miktar
            elif tur == "CIKIS":
                if miktar > mevcut + 1e-9:
                    raise StokHatasi(f"Yetersiz stok: eldeki {mevcut:g}, çıkış {miktar:g}.")
                fark = -miktar
            elif tur == "SAYIM":
                fark = miktar - mevcut
            else:
                raise StokHatasi("Geçersiz hareket türü.")
            return self._calistir("INSERT INTO hareket(malzeme_id,tarih,tur,miktar,fark,aciklama) VALUES(?,?,?,?,?,?)",
                                  (malzeme_id, tarih_yaz(tarih or date.today()), tur, miktar, fark, aciklama)).lastrowid

    def hareketler(self, malzeme_id=None, limit=1000):
        s = "SELECT h.*, m.kod, m.ad, m.birim FROM hareket h JOIN malzeme m ON m.id=h.malzeme_id"
        a = []
        if malzeme_id:
            s += " WHERE h.malzeme_id=?"; a.append(malzeme_id)
        return self._sorgu(s + " ORDER BY h.tarih DESC, h.id DESC LIMIT ?", a + [limit])

    # ----------------------------------------------------------------- reçete
    def recete_ekle(self, ust_id, alt_id, miktar):
        if ust_id == alt_id:
            raise StokHatasi("Bir malzeme kendi reçetesinde bileşen olamaz.")
        if miktar <= 0:
            raise StokHatasi("Bileşen miktarı 0'dan büyük olmalı.")
        mevcut = [(r["ust_id"], r["alt_id"], r["miktar"]) for r in self._sorgu("SELECT * FROM recete")]
        ids = [m["id"] for m in self._sorgu("SELECT id FROM malzeme")]
        yeni = [r for r in mevcut if (r[0], r[1]) != (ust_id, alt_id)] + [(ust_id, alt_id, miktar)]
        try:
            mrp.seviye_sirasi(ids, yeni)
        except mrp.DonguHatasi as e:
            raise StokHatasi(str(e))
        self._calistir("INSERT OR REPLACE INTO recete(ust_id,alt_id,miktar) VALUES(?,?,?)", (ust_id, alt_id, miktar))

    def recete_sil(self, ust_id, alt_id):
        self._calistir("DELETE FROM recete WHERE ust_id=? AND alt_id=?", (ust_id, alt_id))

    def recete(self, ust_id):
        return self._sorgu("""SELECT r.*, m.kod, m.ad, m.birim FROM recete r JOIN malzeme m ON m.id=r.alt_id
                              WHERE r.ust_id=? ORDER BY m.kod""", (ust_id,))

    def kullanildigi_yerler(self, alt_id):
        return self._sorgu("""SELECT r.*, m.kod, m.ad FROM recete r JOIN malzeme m ON m.id=r.ust_id WHERE r.alt_id=? ORDER BY m.kod""", (alt_id,))

    def malzeme_ihtiyaci(self, ust_id, adet, seviye=0, yol=None):
        """Çok seviyeli patlatma: [(seviye, malzeme_id, kod, ad, birim, toplam_miktar)] (ağaç sırasıyla)."""
        yol = (yol or []) + [ust_id]
        out = []
        for r in self.recete(ust_id):
            if r["alt_id"] in yol:
                raise StokHatasi("Reçetede döngü var.")
            q = adet * r["miktar"]
            out.append((seviye + 1, r["alt_id"], r["kod"], r["ad"], r["birim"], q))
            out += self.malzeme_ihtiyaci(r["alt_id"], q, seviye + 1, yol)
        return out

    # --------------------------------------------------------- talep / sipariş
    def talep_ekle(self, malzeme_id, miktar, tarih, aciklama=""):
        if miktar <= 0:
            raise StokHatasi("Talep miktarı 0'dan büyük olmalı.")
        return self._calistir("INSERT INTO talep(malzeme_id,miktar,tarih,aciklama) VALUES(?,?,?,?)", (malzeme_id, miktar, tarih_yaz(tarih), aciklama)).lastrowid

    def talep_sil(self, id):
        self._calistir("DELETE FROM talep WHERE id=?", (id,))

    def talepler(self):
        return self._sorgu("SELECT t.*, m.kod, m.ad, m.birim FROM talep t JOIN malzeme m ON m.id=t.malzeme_id ORDER BY t.tarih, m.kod")

    def siparis_ekle(self, malzeme_id, miktar, beklenen_tarih, siparis_tarihi=None, aciklama=""):
        if miktar <= 0:
            raise StokHatasi("Sipariş miktarı 0'dan büyük olmalı.")
        return self._calistir("INSERT INTO siparis(malzeme_id,miktar,beklenen_tarih,siparis_tarihi,aciklama) VALUES(?,?,?,?,?)",
                              (malzeme_id, miktar, tarih_yaz(beklenen_tarih), tarih_yaz(siparis_tarihi or date.today()), aciklama)).lastrowid

    def siparisler(self, sadece_acik=True):
        s = "SELECT s.*, m.kod, m.ad, m.birim FROM siparis s JOIN malzeme m ON m.id=s.malzeme_id"
        if sadece_acik:
            s += " WHERE s.durum='ACIK'"
        return self._sorgu(s + " ORDER BY s.beklenen_tarih, m.kod")

    def siparis_teslim_al(self, id, tarih=None):
        """Siparişi kapatır ve miktarı stoğa GIRIS olarak işler."""
        with self.kilit:
            r = self._sorgu("SELECT * FROM siparis WHERE id=? AND durum='ACIK'", (id,))
            if not r:
                raise StokHatasi("Açık sipariş bulunamadı.")
            self.hareket_ekle(r[0]["malzeme_id"], "GIRIS", r[0]["miktar"], f"Sipariş #{id} teslim alındı", tarih)
            self._calistir("UPDATE siparis SET durum='KAPALI' WHERE id=?", (id,))

    def siparis_iptal(self, id):
        self._calistir("UPDATE siparis SET durum='IPTAL' WHERE id=? AND durum='ACIK'", (id,))

    # -------------------------------------------------------------------- mrp
    def mrp_hesapla(self, bugun=None):
        mal = {m["id"]: mrp.Malzeme(m["id"], m["kod"], m["ad"], m["stok"], m["min_stok"], m["tedarik_gun"], m["parti"], m["min_parti"])
               for m in self.malzemeler()}
        recete = [(r["ust_id"], r["alt_id"], r["miktar"]) for r in self._sorgu("SELECT * FROM recete")]
        talepler = [(t["malzeme_id"], t["miktar"], tarih_oku(t["tarih"])) for t in self._sorgu("SELECT * FROM talep")]
        sip = [(s["malzeme_id"], s["miktar"], tarih_oku(s["beklenen_tarih"])) for s in self._sorgu("SELECT * FROM siparis WHERE durum='ACIK'")]
        return mrp.mrp_calistir(mal, recete, talepler, sip, bugun)
