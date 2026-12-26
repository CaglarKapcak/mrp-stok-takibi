"""StokNokta arayüzü."""
from datetime import date, datetime

from PySide6.QtCore import QDate, Qt
from PySide6.QtGui import QAction, QColor
from PySide6.QtWidgets import (QAbstractItemView, QApplication, QCheckBox, QComboBox, QDateEdit, QDialog, QDialogButtonBox,
                               QDoubleSpinBox, QFileDialog, QFormLayout, QHBoxLayout, QHeaderView, QLabel, QLineEdit,
                               QMainWindow, QMessageBox, QPlainTextEdit, QPushButton, QSpinBox, QTableWidget,
                               QTableWidgetItem, QTabWidget, QVBoxLayout, QWidget, QGroupBox)

from . import __version__, rapor
from .db import StokHatasi, TURLER, Veritabani, tarih_oku

STIL = """
QWidget { font-size: 13px; }
QPushButton { padding: 6px 14px; }
QPushButton#birincil { background: #15803d; color: white; border-radius: 4px; }
QPushButton#birincil:hover { background: #1c9a4b; }
QHeaderView::section { background: #14532d; color: white; padding: 5px; border: 0; font-weight: 600; }
QGroupBox { font-weight: 600; margin-top: 10px; }
QGroupBox::title { subcontrol-origin: margin; left: 10px; padding: 0 4px; }
"""
KIRMIZI, YESIL, SARI, GRI = QColor("#b3261e"), QColor("#1b7f3b"), QColor("#8a6100"), QColor("#777777")


def uygulama_olustur():
    app = QApplication.instance()
    if app is None:
        app = QApplication([]); app.setStyle("Fusion"); app.setStyleSheet(STIL)
    return app


def tablo_yap(sutunlar):
    t = QTableWidget(0, len(sutunlar)); t.setHorizontalHeaderLabels(sutunlar)
    t.verticalHeader().setVisible(False); t.setEditTriggers(QAbstractItemView.NoEditTriggers)
    t.setAlternatingRowColors(True); t.setSelectionBehavior(QAbstractItemView.SelectRows); t.setSelectionMode(QAbstractItemView.SingleSelection)
    t.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents); t.horizontalHeader().setStretchLastSection(True)
    return t


def hucre(m, sag=False, renk=None, kalin=False, veri=None):
    h = QTableWidgetItem(str(m))
    if sag:
        h.setTextAlignment(Qt.AlignRight | Qt.AlignVCenter)
    if renk:
        h.setForeground(renk)
    if kalin:
        f = h.font(); f.setBold(True); h.setFont(f)
    if veri is not None:
        h.setData(Qt.UserRole, veri)
    return h


def sayi(v):
    return f"{v:,.3f}".rstrip("0").rstrip(".").replace(",", " ") if v == v else "—"


def tarih_fmt(s):
    try:
        return tarih_oku(s).strftime("%d.%m.%Y")
    except (ValueError, TypeError):
        return s or ""


def sayi_spin(deger=1.0, alt=0.0, ust=1e9, ondalik=3):
    s = QDoubleSpinBox(); s.setDecimals(ondalik); s.setRange(alt, ust); s.setValue(deger); s.setGroupSeparatorShown(True)
    return s


def tarih_alan(gun_ekle=0):
    d = QDateEdit(QDate.currentDate().addDays(gun_ekle)); d.setCalendarPopup(True); d.setDisplayFormat("dd.MM.yyyy"); return d


def py_tarih(qd):
    return date(qd.year(), qd.month(), qd.day())


class FormDiyalogu(QDialog):
    def __init__(self, parent, baslik, alanlar, onay="Kaydet"):
        super().__init__(parent); self.setWindowTitle(baslik)
        form = QFormLayout()
        for etiket, w in alanlar:
            form.addRow(etiket, w)
        kutu = QDialogButtonBox(QDialogButtonBox.Ok | QDialogButtonBox.Cancel)
        kutu.button(QDialogButtonBox.Ok).setText(onay); kutu.button(QDialogButtonBox.Cancel).setText("Vazgeç")
        kutu.accepted.connect(self.accept); kutu.rejected.connect(self.reject)
        l = QVBoxLayout(self); l.addLayout(form); l.addWidget(kutu); self.setMinimumWidth(380)


def hata(parent, e):
    QMessageBox.warning(parent, "Uyarı", str(e))


def malzeme_combo(db, bos=False):
    c = QComboBox()
    if bos:
        c.addItem("— tümü —", None)
    for m in db.malzemeler():
        c.addItem(f'{m["kod"]} — {m["ad"]}', m["id"])
    return c


# ================================================================ Stok sekmesi
class StokSekmesi(QWidget):
    def __init__(self, db, degisti):
        super().__init__(); self.db, self.degisti = db, degisti
        self.e_ara = QLineEdit(); self.e_ara.setPlaceholderText("Kod ya da ad ara…"); self.e_ara.textChanged.connect(self.yenile)
        self.k_kritik = QCheckBox("Yalnızca kritik / tükenen"); self.k_kritik.toggled.connect(self.yenile)
        b_ekle = QPushButton("Malzeme ekle"); b_ekle.setObjectName("birincil"); b_ekle.clicked.connect(self.ekle)
        b_duz = QPushButton("Düzenle"); b_duz.clicked.connect(self.duzenle)
        b_sil = QPushButton("Sil"); b_sil.clicked.connect(self.sil)
        b_giris = QPushButton("Stok girişi"); b_giris.clicked.connect(lambda: self.hareket("GIRIS"))
        b_cikis = QPushButton("Stok çıkışı"); b_cikis.clicked.connect(lambda: self.hareket("CIKIS"))
        b_sayim = QPushButton("Sayım düzeltme"); b_sayim.clicked.connect(lambda: self.hareket("SAYIM"))
        b_dis = QPushButton("Excel'e aktar…"); b_dis.clicked.connect(self.disari)
        ust = QHBoxLayout()
        for w in (self.e_ara, self.k_kritik, b_ekle, b_duz, b_sil, b_giris, b_cikis, b_sayim, b_dis):
            ust.addWidget(w)
        self.tablo = tablo_yap(["Kod", "Ad", "Tür", "Birim", "Stok", "Min. stok", "Tedarik (gün)", "Parti", "Durum"])
        self.tablo.doubleClicked.connect(lambda *_: self.duzenle())
        self.l_ozet = QLabel("")
        l = QVBoxLayout(self); l.addLayout(ust); l.addWidget(self.tablo, 1); l.addWidget(self.l_ozet)
        self.satirlar = []
        self.yenile()

    def secili(self):
        i = self.tablo.currentRow()
        it = self.tablo.item(i, 0) if i >= 0 else None
        return it.data(Qt.UserRole) if it else None

    def durum(self, m):
        if m["stok"] <= 0:
            return "Stok yok", KIRMIZI
        if m["stok"] < m["min_stok"]:
            return "Kritik", SARI
        return "Yeterli", YESIL

    def yenile(self):
        ara = self.e_ara.text().strip().lower()
        self.satirlar = []
        tum = self.db.malzemeler(); kritik = 0
        for m in tum:
            d, _ = self.durum(m)
            if d != "Yeterli":
                kritik += 1
            if ara and ara not in m["kod"].lower() and ara not in m["ad"].lower():
                continue
            if self.k_kritik.isChecked() and d == "Yeterli":
                continue
            self.satirlar.append(m)
        self.tablo.setRowCount(len(self.satirlar))
        for i, m in enumerate(self.satirlar):
            d, renk = self.durum(m)
            vs = [hucre(m["kod"], kalin=True, veri=m["id"]), hucre(m["ad"]), hucre(m["tur"]), hucre(m["birim"]),
                  hucre(sayi(m["stok"]), True, renk if d != "Yeterli" else None, True), hucre(sayi(m["min_stok"]), True),
                  hucre(m["tedarik_gun"], True), hucre(sayi(m["parti"]), True), hucre(d, False, renk, True)]
            for j, h in enumerate(vs):
                self.tablo.setItem(i, j, h)
        self.l_ozet.setText(f"{len(tum)} malzeme  ·  kritik/tükenen: {kritik}")

    def _malzeme_formu(self, m=None):
        e_kod, e_ad = QLineEdit(m["kod"] if m else ""), QLineEdit(m["ad"] if m else "")
        e_birim = QLineEdit(m["birim"] if m else "adet")
        c_tur = QComboBox(); c_tur.addItems(TURLER); c_tur.setCurrentText(m["tur"] if m else "Hammadde")
        s_min = sayi_spin(m["min_stok"] if m else 0); s_ted = QSpinBox(); s_ted.setRange(0, 3650); s_ted.setValue(m["tedarik_gun"] if m else 0)
        s_parti = sayi_spin(m["parti"] if m else 1, 0.001); s_mp = sayi_spin(m["min_parti"] if m else 0)
        d = FormDiyalogu(self, "Malzeme düzenle" if m else "Malzeme ekle",
                         [("Kod:", e_kod), ("Ad:", e_ad), ("Birim:", e_birim), ("Tür:", c_tur), ("Minimum (emniyet) stok:", s_min),
                          ("Tedarik süresi (gün):", s_ted), ("Parti katı:", s_parti), ("En az sipariş miktarı:", s_mp)])
        if d.exec() != QDialog.Accepted:
            return None
        return dict(kod=e_kod.text(), ad=e_ad.text(), birim=e_birim.text().strip() or "adet", tur=c_tur.currentText(), min_stok=s_min.value(),
                    tedarik_gun=s_ted.value(), parti=s_parti.value(), min_parti=s_mp.value())

    def ekle(self):
        v = self._malzeme_formu()
        if v:
            try:
                self.db.malzeme_kaydet(**v)
            except StokHatasi as e:
                return hata(self, e)
            self.degisti()

    def duzenle(self):
        mid = self.secili()
        if mid is None:
            return
        v = self._malzeme_formu(self.db.malzeme_getir(mid))
        if v:
            try:
                self.db.malzeme_kaydet(id=mid, **v)
            except StokHatasi as e:
                return hata(self, e)
            self.degisti()

    def sil(self):
        mid = self.secili()
        if mid is not None and QMessageBox.question(self, "Sil", "Malzeme; hareketleri, reçete satırları, talep ve siparişleriyle birlikte silinsin mi?") == QMessageBox.Yes:
            self.db.malzeme_sil(mid); self.degisti()

    def hareket(self, tur):
        mid = self.secili()
        if mid is None:
            return QMessageBox.information(self, "Seçim", "Önce tablodan bir malzeme seçin.")
        m = self.db.malzeme_getir(mid)
        s = sayi_spin(1 if tur != "SAYIM" else self.db.stok(mid), 0); e = QLineEdit(); d = tarih_alan()
        baslik = {"GIRIS": "Stok girişi", "CIKIS": "Stok çıkışı", "SAYIM": "Sayım düzeltme (sayılan toplam)"}[tur]
        dlg = FormDiyalogu(self, f"{baslik} — {m['kod']}", [("Miktar:", s), ("Tarih:", d), ("Açıklama:", e)], "İşle")
        if dlg.exec() == QDialog.Accepted:
            try:
                self.db.hareket_ekle(mid, tur, s.value(), e.text(), py_tarih(d.date()))
            except StokHatasi as ex:
                return hata(self, ex)
            self.degisti()

    def disari(self):
        yol, _ = QFileDialog.getSaveFileName(self, "Aktar", f"stok_{datetime.now():%Y%m%d}.xlsx", "Excel (*.xlsx);;CSV (*.csv)")
        if not yol:
            return
        baslik = ["Kod", "Ad", "Tür", "Birim", "Stok", "Min. stok", "Durum"]
        sat = [[m["kod"], m["ad"], m["tur"], m["birim"], m["stok"], m["min_stok"], self.durum(m)[0]] for m in self.satirlar]
        (rapor.excel_yaz(yol, "Stok", baslik, sat) if yol.endswith(".xlsx") else rapor.csv_yaz(yol, baslik, sat))


# ============================================================= Hareketler sekmesi
class HareketSekmesi(QWidget):
    def __init__(self, db):
        super().__init__(); self.db = db
        self.c_mal = malzeme_combo(db, True); self.c_mal.currentIndexChanged.connect(self.yenile)
        ust = QHBoxLayout(); ust.addWidget(QLabel("Malzeme:")); ust.addWidget(self.c_mal, 1); ust.addStretch()
        self.tablo = tablo_yap(["Tarih", "Kod", "Ad", "Tür", "Miktar", "Stok etkisi", "Açıklama"])
        l = QVBoxLayout(self); l.addLayout(ust); l.addWidget(self.tablo, 1); self.yenile()

    def malzemeleri_yenile(self):
        simdi = self.c_mal.currentData(); self.c_mal.blockSignals(True); self.c_mal.clear(); self.c_mal.addItem("— tümü —", None)
        for m in self.db.malzemeler():
            self.c_mal.addItem(f'{m["kod"]} — {m["ad"]}', m["id"])
        i = self.c_mal.findData(simdi); self.c_mal.setCurrentIndex(max(0, i)); self.c_mal.blockSignals(False)

    def yenile(self):
        satirlar = self.db.hareketler(self.c_mal.currentData())
        self.tablo.setRowCount(len(satirlar))
        etiket = {"GIRIS": "Giriş", "CIKIS": "Çıkış", "SAYIM": "Sayım"}
        for i, h in enumerate(satirlar):
            renk = YESIL if h["fark"] > 0 else (KIRMIZI if h["fark"] < 0 else GRI)
            for j, x in enumerate((hucre(tarih_fmt(h["tarih"])), hucre(h["kod"], kalin=True), hucre(h["ad"]), hucre(etiket[h["tur"]]),
                                   hucre(sayi(h["miktar"]), True), hucre(f'{h["fark"]:+g}', True, renk, True), hucre(h["aciklama"]))):
                self.tablo.setItem(i, j, x)


# ================================================================ Reçete sekmesi
class ReceteSekmesi(QWidget):
    def __init__(self, db, degisti):
        super().__init__(); self.db, self.degisti = db, degisti
        self.c_ust = malzeme_combo(db); self.c_ust.currentIndexChanged.connect(self.yenile)
        self.c_alt = malzeme_combo(db); self.s_mik = sayi_spin(1, 0.001)
        b_ekle = QPushButton("Bileşen ekle / güncelle"); b_ekle.setObjectName("birincil"); b_ekle.clicked.connect(self.ekle)
        b_sil = QPushButton("Seçili bileşeni sil"); b_sil.clicked.connect(self.sil)
        ust = QHBoxLayout(); ust.addWidget(QLabel("Ürün / yarı mamul:")); ust.addWidget(self.c_ust, 1)
        ekle = QHBoxLayout()
        for w in (QLabel("Bileşen:"), self.c_alt, QLabel("Miktar:"), self.s_mik, b_ekle, b_sil):
            ekle.addWidget(w)
        self.tablo = tablo_yap(["Bileşen kodu", "Ad", "Miktar", "Birim", "Eldeki stok"])
        self.s_adet = sayi_spin(10, 0.001); b_patlat = QPushButton("Malzeme ihtiyacını hesapla"); b_patlat.clicked.connect(self.patlat)
        self.agac = tablo_yap(["Seviye", "Kod", "Ad", "Gereken miktar", "Birim", "Eldeki stok", "Eksik"])
        pat = QHBoxLayout(); pat.addWidget(QLabel("Üretilecek adet:")); pat.addWidget(self.s_adet); pat.addWidget(b_patlat); pat.addStretch()
        self.l_kul = QLabel("")
        l = QVBoxLayout(self); l.addLayout(ust); l.addLayout(ekle); l.addWidget(self.tablo, 1); l.addWidget(self.l_kul)
        g = QGroupBox("Çok seviyeli malzeme ihtiyacı (patlatma)"); gl = QVBoxLayout(g); gl.addLayout(pat); gl.addWidget(self.agac); l.addWidget(g, 2)
        self.yenile()

    def malzemeleri_yenile(self):
        for c in (self.c_ust, self.c_alt):
            simdi = c.currentData(); c.blockSignals(True); c.clear()
            for m in self.db.malzemeler():
                c.addItem(f'{m["kod"]} — {m["ad"]}', m["id"])
            c.setCurrentIndex(max(0, c.findData(simdi))); c.blockSignals(False)
        self.yenile()

    def yenile(self):
        ust = self.c_ust.currentData()
        if ust is None:
            self.tablo.setRowCount(0); return
        satirlar = self.db.recete(ust)
        self.tablo.setRowCount(len(satirlar))
        for i, r in enumerate(satirlar):
            for j, x in enumerate((hucre(r["kod"], kalin=True, veri=r["alt_id"]), hucre(r["ad"]), hucre(sayi(r["miktar"]), True), hucre(r["birim"]),
                                   hucre(sayi(self.db.stok(r["alt_id"])), True))):
                self.tablo.setItem(i, j, x)
        kul = self.db.kullanildigi_yerler(ust)
        self.l_kul.setText("Kullanıldığı yerler: " + (", ".join(f'{k["kod"]} (×{k["miktar"]:g})' for k in kul) if kul else "—"))

    def ekle(self):
        try:
            self.db.recete_ekle(self.c_ust.currentData(), self.c_alt.currentData(), self.s_mik.value())
        except StokHatasi as e:
            return hata(self, e)
        self.degisti()

    def sil(self):
        i = self.tablo.currentRow()
        if i >= 0:
            self.db.recete_sil(self.c_ust.currentData(), self.tablo.item(i, 0).data(Qt.UserRole)); self.degisti()

    def patlat(self):
        try:
            liste = self.db.malzeme_ihtiyaci(self.c_ust.currentData(), self.s_adet.value())
        except StokHatasi as e:
            return hata(self, e)
        self.agac.setRowCount(len(liste))
        for i, (sev, mid, kod, ad, birim, q) in enumerate(liste):
            stok = self.db.stok(mid); eksik = max(0, q - stok)
            for j, x in enumerate((hucre(sev, True), hucre("   " * (sev - 1) + kod, kalin=True), hucre(ad), hucre(sayi(q), True), hucre(birim),
                                   hucre(sayi(stok), True), hucre(sayi(eksik), True, KIRMIZI if eksik else YESIL, True))):
                self.agac.setItem(i, j, x)


# ============================================================ Talep / sipariş sekmesi
class TalepSiparisSekmesi(QWidget):
    def __init__(self, db, degisti):
        super().__init__(); self.db, self.degisti = db, degisti
        # talep
        self.c_mal = malzeme_combo(db); self.s_mik = sayi_spin(10, 0.001); self.d_tarih = tarih_alan(30); self.e_acik = QLineEdit()
        self.e_acik.setPlaceholderText("Açıklama (örn. müşteri siparişi)")
        b_t = QPushButton("Talep ekle"); b_t.setObjectName("birincil"); b_t.clicked.connect(self.talep_ekle)
        b_ts = QPushButton("Seçili talebi sil"); b_ts.clicked.connect(self.talep_sil)
        satir = QHBoxLayout()
        for w in (self.c_mal, QLabel("Miktar:"), self.s_mik, QLabel("Tarih:"), self.d_tarih, self.e_acik, b_t, b_ts):
            satir.addWidget(w)
        self.t_talep = tablo_yap(["Kod", "Ad", "Miktar", "İhtiyaç tarihi", "Açıklama"])
        g1 = QGroupBox("Bağımsız talepler (müşteri siparişi, satış tahmini)"); l1 = QVBoxLayout(g1); l1.addLayout(satir); l1.addWidget(self.t_talep)
        # sipariş
        self.t_sip = tablo_yap(["No", "Kod", "Ad", "Miktar", "Sipariş tarihi", "Beklenen tarih", "Açıklama"])
        b_al = QPushButton("Teslim al (stoğa gir)"); b_al.setObjectName("birincil"); b_al.clicked.connect(self.teslim_al)
        b_ip = QPushButton("İptal et"); b_ip.clicked.connect(self.iptal)
        b_ye = QPushButton("Elle sipariş ekle"); b_ye.clicked.connect(self.siparis_ekle)
        h = QHBoxLayout(); h.addWidget(b_ye); h.addWidget(b_al); h.addWidget(b_ip); h.addStretch()
        g2 = QGroupBox("Açık siparişler (tedarik / iş emri)"); l2 = QVBoxLayout(g2); l2.addLayout(h); l2.addWidget(self.t_sip)
        l = QVBoxLayout(self); l.addWidget(g1); l.addWidget(g2)
        self.yenile()

    def malzemeleri_yenile(self):
        simdi = self.c_mal.currentData(); self.c_mal.clear()
        for m in self.db.malzemeler():
            self.c_mal.addItem(f'{m["kod"]} — {m["ad"]}', m["id"])
        self.c_mal.setCurrentIndex(max(0, self.c_mal.findData(simdi)))

    def yenile(self):
        tl = self.db.talepler(); self.t_talep.setRowCount(len(tl))
        for i, t in enumerate(tl):
            for j, x in enumerate((hucre(t["kod"], kalin=True, veri=t["id"]), hucre(t["ad"]), hucre(f'{sayi(t["miktar"])} {t["birim"]}', True),
                                   hucre(tarih_fmt(t["tarih"])), hucre(t["aciklama"]))):
                self.t_talep.setItem(i, j, x)
        sl = self.db.siparisler(); self.t_sip.setRowCount(len(sl))
        for i, s in enumerate(sl):
            gec = s["beklenen_tarih"] < date.today().isoformat()
            for j, x in enumerate((hucre(s["id"], True, veri=s["id"]), hucre(s["kod"], kalin=True), hucre(s["ad"]), hucre(f'{sayi(s["miktar"])} {s["birim"]}', True),
                                   hucre(tarih_fmt(s["siparis_tarihi"])), hucre(tarih_fmt(s["beklenen_tarih"]), False, KIRMIZI if gec else None, gec), hucre(s["aciklama"]))):
                self.t_sip.setItem(i, j, x)

    def talep_ekle(self):
        try:
            self.db.talep_ekle(self.c_mal.currentData(), self.s_mik.value(), py_tarih(self.d_tarih.date()), self.e_acik.text())
        except StokHatasi as e:
            return hata(self, e)
        self.e_acik.clear(); self.degisti()

    def talep_sil(self):
        i = self.t_talep.currentRow()
        if i >= 0:
            self.db.talep_sil(self.t_talep.item(i, 0).data(Qt.UserRole)); self.degisti()

    def siparis_ekle(self):
        c = malzeme_combo(self.db); s = sayi_spin(1, 0.001); d = tarih_alan(7)
        dlg = FormDiyalogu(self, "Sipariş ekle", [("Malzeme:", c), ("Miktar:", s), ("Beklenen tarih:", d)], "Ekle")
        if dlg.exec() == QDialog.Accepted:
            try:
                self.db.siparis_ekle(c.currentData(), s.value(), py_tarih(d.date()))
            except StokHatasi as e:
                return hata(self, e)
            self.degisti()

    def _secili_siparis(self):
        i = self.t_sip.currentRow()
        return self.t_sip.item(i, 0).data(Qt.UserRole) if i >= 0 else None

    def teslim_al(self):
        sid = self._secili_siparis()
        if sid is not None:
            try:
                self.db.siparis_teslim_al(sid)
            except StokHatasi as e:
                return hata(self, e)
            self.degisti()

    def iptal(self):
        sid = self._secili_siparis()
        if sid is not None:
            self.db.siparis_iptal(sid); self.degisti()


# ===================================================================== MRP sekmesi
class MrpSekmesi(QWidget):
    def __init__(self, db, degisti):
        super().__init__(); self.db, self.degisti = db, degisti
        b = QPushButton("MRP hesapla"); b.setObjectName("birincil"); b.clicked.connect(self.hesapla)
        b_sip = QPushButton("Önerileri siparişe dönüştür"); b_sip.clicked.connect(self.siparise_donustur)
        b_dis = QPushButton("Excel'e aktar…"); b_dis.clicked.connect(self.disari)
        ust = QHBoxLayout()
        for w in (b, b_sip, b_dis):
            ust.addWidget(w)
        ust.addStretch()
        self.tablo = tablo_yap(["Kod", "Ad", "Sipariş miktarı", "Birim", "Sipariş verilecek tarih", "İhtiyaç tarihi", "Durum"])
        self.l_bilgi = QLabel("Talepleri girin, 'MRP hesapla'ya basın. Hesap; eldeki stok, açık siparişler, emniyet stoğu, parti katı ve tedarik süresini dikkate alır.")
        self.l_bilgi.setWordWrap(True); self.l_bilgi.setStyleSheet("color:#555")
        l = QVBoxLayout(self); l.addLayout(ust); l.addWidget(self.l_bilgi); l.addWidget(self.tablo, 1)
        self.oneriler = []

    def hesapla(self):
        try:
            self.oneriler = self.db.mrp_hesapla()
        except Exception as e:
            return hata(self, e)
        malz = {m["id"]: m for m in self.db.malzemeler()}
        self.tablo.setRowCount(len(self.oneriler))
        for i, o in enumerate(self.oneriler):
            d = "⚠ Gecikmiş: tedarik süresi yetmiyor" if o.gecikmis else "Zamanında"
            for j, x in enumerate((hucre(o.kod, kalin=True), hucre(o.ad), hucre(sayi(o.miktar), True, None, True), hucre(malz[o.malzeme_id]["birim"]),
                                   hucre(o.siparis_tarihi.strftime("%d.%m.%Y")), hucre(o.ihtiyac_tarihi.strftime("%d.%m.%Y")),
                                   hucre(d, False, KIRMIZI if o.gecikmis else YESIL, o.gecikmis))):
                self.tablo.setItem(i, j, x)
        self.l_bilgi.setText(f"{len(self.oneriler)} planlı sipariş önerisi." if self.oneriler else "Ek sipariş gerekmiyor: talepler eldeki stok ve açık siparişlerle karşılanıyor.")

    def siparise_donustur(self):
        if not self.oneriler:
            return QMessageBox.information(self, "Öneri yok", "Önce MRP hesaplayın.")
        if QMessageBox.question(self, "Siparişe dönüştür", f"{len(self.oneriler)} öneri açık sipariş olarak kaydedilsin mi?") != QMessageBox.Yes:
            return
        for o in self.oneriler:
            self.db.siparis_ekle(o.malzeme_id, o.miktar, o.ihtiyac_tarihi, o.siparis_tarihi, "MRP önerisi")
        self.oneriler = []; self.degisti(); self.hesapla()

    def disari(self):
        if not self.oneriler:
            return
        yol, _ = QFileDialog.getSaveFileName(self, "Aktar", f"mrp_{datetime.now():%Y%m%d}.xlsx", "Excel (*.xlsx);;CSV (*.csv)")
        if yol:
            b = ["Kod", "Ad", "Miktar", "Sipariş tarihi", "İhtiyaç tarihi", "Gecikmiş"]
            s = [[o.kod, o.ad, o.miktar, o.siparis_tarihi.isoformat(), o.ihtiyac_tarihi.isoformat(), "evet" if o.gecikmis else "hayır"] for o in self.oneriler]
            (rapor.excel_yaz(yol, "MRP", b, s) if yol.endswith(".xlsx") else rapor.csv_yaz(yol, b, s))


class AnaPencere(QMainWindow):
    def __init__(self, db: Veritabani):
        super().__init__(); self.db = db
        self.setWindowTitle(f"StokNokta — Stok Takibi ve MRP  v{__version__}"); self.resize(1250, 740)
        self.stok = StokSekmesi(db, self.yenile); self.hareket = HareketSekmesi(db); self.recete = ReceteSekmesi(db, self.yenile)
        self.talep = TalepSiparisSekmesi(db, self.yenile); self.mrp = MrpSekmesi(db, self.yenile)
        t = QTabWidget()
        for w, ad in ((self.stok, "Stok"), (self.hareket, "Hareketler"), (self.recete, "Reçete"), (self.talep, "Talep ve siparişler"), (self.mrp, "MRP")):
            t.addTab(w, ad)
        self.setCentralWidget(t)
        m = self.menuBar().addMenu("&Dosya"); a = QAction("Çıkış", self); a.triggered.connect(self.close); m.addAction(a)

    def yenile(self):
        self.stok.yenile(); self.hareket.malzemeleri_yenile(); self.hareket.yenile(); self.recete.malzemeleri_yenile()
        self.talep.malzemeleri_yenile(); self.talep.yenile()
