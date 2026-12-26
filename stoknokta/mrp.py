"""Zaman fazlı basit MRP (saf Python; veritabanından bağımsız, kolay test edilir).

Mantık: bağımsız talepler patlatılır; her malzeme için ihtiyaçlar tarih sırasıyla eldeki stok ve açık siparişlerle
karşılanır, emniyet stoğunun altına düşen kısım için parti katına yuvarlanmış planlı sipariş üretilir. Planlı siparişin
verilme tarihi (ihtiyaç tarihi − tedarik süresi) bileşenlerin bağımlı ihtiyaç tarihidir.
"""
import math
from collections import defaultdict
from dataclasses import dataclass
from datetime import date, timedelta


class DonguHatasi(ValueError):
    """Reçetede döngü varsa (A → B → A) fırlatılır."""


@dataclass
class Malzeme:
    id: int
    kod: str
    ad: str
    stok: float = 0.0
    emniyet: float = 0.0          # emniyet (minimum) stoğu
    tedarik_gun: int = 0
    parti: float = 1.0            # sipariş miktarı bu sayının katı olur
    min_parti: float = 0.0        # en az sipariş miktarı


@dataclass
class Oneri:
    malzeme_id: int
    kod: str
    ad: str
    miktar: float
    siparis_tarihi: date          # siparişin verilmesi gereken tarih
    ihtiyac_tarihi: date          # malzemenin eldeki olması gereken tarih
    gecikmis: bool = False        # sipariş tarihi bugünden önce mi


def yukari_yuvarla(net, parti, min_parti):
    parti = parti if parti and parti > 0 else 1.0
    m = math.ceil(net / parti - 1e-9) * parti
    return max(m, min_parti)


def seviye_sirasi(malzemeler, recete):
    """Düşük seviye kodu: bir malzeme, kendisini kullanan tüm üst malzemelerden sonra gelir. Döngüde DonguHatasi."""
    uste = defaultdict(list)                       # alt → üstler
    alta = defaultdict(list)
    for ust, alt, _ in recete:
        uste[alt].append(ust); alta[ust].append(alt)
    seviye, durum = {}, {}

    def derinlik(m, yol):
        if m in seviye:
            return seviye[m]
        if durum.get(m) == 1:
            raise DonguHatasi("Reçetede döngü var: " + " → ".join(map(str, yol + [m])))
        durum[m] = 1
        s = 0
        for u in uste[m]:
            s = max(s, derinlik(u, yol + [m]) + 1)
        durum[m] = 2
        seviye[m] = s
        return s

    for m in malzemeler:
        derinlik(m, [])
    return sorted(malzemeler, key=lambda m: seviye[m])


def mrp_calistir(malzemeler: dict, recete: list, talepler: list, siparisler: list, bugun: date | None = None):
    """malzemeler: {id: Malzeme}; recete: [(ust_id, alt_id, miktar)]; talepler: [(malzeme_id, miktar, tarih)];
    siparisler: açık siparişler [(malzeme_id, miktar, beklenen_tarih)].
    Döndürür: planlı sipariş önerileri (Oneri listesi), tarihe ve koda göre sıralı."""
    bugun = bugun or date.today()
    alt_listesi = defaultdict(list)
    for ust, alt, miktar in recete:
        alt_listesi[ust].append((alt, miktar))
    ihtiyac = defaultdict(list)                    # malzeme → [(tarih, miktar)]
    for mid, q, t in talepler:
        ihtiyac[mid].append((t, q))
    alacak = defaultdict(list)
    for mid, q, t in siparisler:
        alacak[mid].append((t, q))
    oneriler = []
    for mid in seviye_sirasi(list(malzemeler), recete):
        m = malzemeler[mid]
        stok = m.stok
        gelenler = sorted(alacak[mid])
        for t, q in sorted(ihtiyac[mid]):
            while gelenler and gelenler[0][0] <= t:
                stok += gelenler.pop(0)[1]
            stok -= q
            if stok < m.emniyet - 1e-9:
                miktar = yukari_yuvarla(m.emniyet - stok, m.parti, m.min_parti)
                stok += miktar
                siparis_t = t - timedelta(days=m.tedarik_gun)
                oneriler.append(Oneri(mid, m.kod, m.ad, miktar, siparis_t, t, siparis_t < bugun))
                for alt, bm in alt_listesi[mid]:    # bağımlı ihtiyaç: planlı siparişin verildiği tarihte bileşenler gerekir
                    ihtiyac[alt].append((siparis_t, miktar * bm))
    oneriler.sort(key=lambda o: (o.siparis_tarihi, o.kod))
    return oneriler
