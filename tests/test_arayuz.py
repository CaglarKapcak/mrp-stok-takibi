import os, sys
os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); sys.path.insert(0, ROOT)
import pytest
pytest.importorskip("PySide6")
from PySide6.QtWidgets import QFileDialog, QMessageBox
from stoknokta.__main__ import ornek_veri
from stoknokta.arayuz import AnaPencere, uygulama_olustur
from stoknokta.db import Veritabani


@pytest.fixture
def pencere():
    app = uygulama_olustur(); db = Veritabani(); ornek_veri(db); p = AnaPencere(db); p.show()
    yield p
    p.close(); app.processEvents()


def test_ornek_veri_ve_tablolar(pencere):
    assert pencere.stok.tablo.rowCount() == 6
    assert "kritik" in pencere.stok.l_ozet.text()
    pencere.stok.e_ara.setText("jant"); assert pencere.stok.tablo.rowCount() == 2
    pencere.stok.e_ara.setText(""); pencere.stok.k_kritik.setChecked(True)
    assert 0 < pencere.stok.tablo.rowCount() < 6


def test_mrp_akisi(pencere, monkeypatch):
    m = pencere.mrp; m.hesapla()
    kodlar = {m.tablo.item(i, 0).text() for i in range(m.tablo.rowCount())}
    assert {"BSK-01", "CRC-10", "TKR-20", "JNT-26", "TEL-02"} <= kodlar
    monkeypatch.setattr(QMessageBox, "question", lambda *a, **k: QMessageBox.Yes)
    n = len(m.oneriler); m.siparise_donustur()
    assert pencere.talep.t_sip.rowCount() >= n
    assert m.tablo.rowCount() == 0                                   # siparişler açık olarak sayıldığı için yeni öneri çıkmaz
    # teslim al → stok artar
    pencere.talep.t_sip.selectRow(0); sid = pencere.talep._secili_siparis(); pencere.talep.teslim_al()
    assert all(s["id"] != sid for s in pencere.db.siparisler())


def test_recete_patlatma_ve_dongu_uyarisi(pencere, monkeypatch):
    r = pencere.recete
    r.c_ust.setCurrentIndex(r.c_ust.findText("BSK-01 — Şehir bisikleti")); r.s_adet.setValue(10); r.patlat()
    assert r.agac.rowCount() == 4
    uyar = []; monkeypatch.setattr(QMessageBox, "warning", lambda *a, **k: uyar.append(a[2]))
    r.c_ust.setCurrentIndex(r.c_ust.findText("JNT-26 — 26'' jant")); r.c_alt.setCurrentIndex(r.c_alt.findText("BSK-01 — Şehir bisikleti")); r.ekle()
    assert uyar and "döngü" in uyar[0].lower()


def test_disari_aktarma(pencere, tmp_path, monkeypatch):
    y = str(tmp_path / "s.xlsx"); monkeypatch.setattr(QFileDialog, "getSaveFileName", lambda *a, **k: (y, ""))
    pencere.stok.disari(); assert os.path.getsize(y) > 0
    from openpyxl import load_workbook
    assert load_workbook(y).active.max_row == 7
