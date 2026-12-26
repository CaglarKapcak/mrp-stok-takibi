"""CSV ve Excel dışa aktarma (tablo satırları: başlık listesi + satır listeleri)."""
import csv


def csv_yaz(yol, baslik, satirlar):
    with open(yol, "w", newline="", encoding="utf-8-sig") as f:
        w = csv.writer(f, delimiter=";"); w.writerow(baslik); w.writerows(satirlar)


def excel_yaz(yol, sayfa, baslik, satirlar):
    from openpyxl import Workbook
    from openpyxl.styles import Font, PatternFill
    wb = Workbook(); ws = wb.active; ws.title = sayfa[:31]
    ws.append(list(baslik))
    for c in ws[1]:
        c.font = Font(bold=True, color="FFFFFF"); c.fill = PatternFill("solid", fgColor="15803D")
    for s in satirlar:
        ws.append(list(s))
    ws.freeze_panes = "A2"
    for col in ws.columns:
        ws.column_dimensions[col[0].column_letter].width = max(12, min(40, max(len(str(c.value or "")) for c in col) + 2))
    wb.save(yol)
