"""ORIS Utils — Export portfolio ke XLSX."""
import io
import logging
from datetime import datetime

logger = logging.getLogger(__name__)


def generate_portfolio_xlsx(positions: list[dict]) -> bytes:
    """
    Terima list posisi (open maupun closed), return bytes file XLSX.
    """
    try:
        import openpyxl
        from openpyxl.styles import (
            Font, PatternFill, Alignment, Border, Side
        )
        from openpyxl.utils import get_column_letter
    except ImportError:
        raise RuntimeError("openpyxl belum terinstall. Jalankan: pip install openpyxl")

    wb = openpyxl.Workbook()

    # ── Sheet 1: Open Positions ───────────────────────────────────────────────
    ws_open = wb.active
    ws_open.title = "Open Positions"

    # ── Sheet 2: Trade History ────────────────────────────────────────────────
    ws_hist = wb.create_sheet("Trade History")

    # ── Style helpers ─────────────────────────────────────────────────────────
    header_fill  = PatternFill("solid", fgColor="1E3A5F")
    header_font  = Font(bold=True, color="FFFFFF", size=11)
    green_fill   = PatternFill("solid", fgColor="D6F5D6")
    red_fill     = PatternFill("solid", fgColor="FFD6D6")
    center       = Alignment(horizontal="center", vertical="center")
    right        = Alignment(horizontal="right")
    thin_border  = Border(
        left=Side(style="thin"), right=Side(style="thin"),
        top=Side(style="thin"), bottom=Side(style="thin")
    )

    def _style_header(ws, headers: list[str]):
        ws.append(headers)
        for col_idx, _ in enumerate(headers, 1):
            cell = ws.cell(row=1, column=col_idx)
            cell.fill   = header_fill
            cell.font   = header_font
            cell.alignment = center
            cell.border = thin_border
        ws.row_dimensions[1].height = 22

    def _fmt_rp(val) -> str:
        try:
            return f"Rp {float(val):,.0f}"
        except (TypeError, ValueError):
            return "-"

    def _fmt_date(val) -> str:
        if not val:
            return "-"
        try:
            dt = datetime.fromisoformat(str(val).replace("Z", "+00:00"))
            return dt.strftime("%d/%m/%Y %H:%M")
        except Exception:
            return str(val)[:16]

    # ── Open Positions headers ────────────────────────────────────────────────
    open_headers = ["Kode", "Entry (Rp)", "Lot", "SL (Rp)", "TP1 (Rp)", "TP2 (Rp)", "Tanggal Beli", "Notes"]
    _style_header(ws_open, open_headers)

    # ── History headers ───────────────────────────────────────────────────────
    hist_headers = [
        "Kode", "Status", "Entry (Rp)", "Exit (Rp)", "Lot",
        "PnL (Rp)", "SL (Rp)", "TP1 (Rp)", "Tanggal Beli", "Tanggal Tutup"
    ]
    _style_header(ws_hist, hist_headers)

    open_rows = 0
    hist_rows = 0

    for p in positions:
        status = p.get("status", "open")
        kode   = p.get("kode", "")
        entry  = p.get("entry_price", 0)
        qty    = p.get("quantity", 1)
        sl     = p.get("sl", 0)
        tp1    = p.get("tp1", 0)
        tp2    = p.get("tp2")
        notes  = p.get("notes", "")
        created_at = _fmt_date(p.get("created_at"))

        if status == "open":
            open_rows += 1
            row_idx = open_rows + 1
            ws_open.append([
                kode, _fmt_rp(entry), qty, _fmt_rp(sl),
                _fmt_rp(tp1), _fmt_rp(tp2) if tp2 else "-",
                created_at, notes or "-"
            ])
            # Style baris
            for col in range(1, len(open_headers) + 1):
                cell = ws_open.cell(row=row_idx, column=col)
                cell.border    = thin_border
                cell.alignment = center if col in (1, 3, 7, 8) else right

        else:
            hist_rows += 1
            row_idx  = hist_rows + 1
            exit_p   = p.get("exit_price", 0)
            pnl      = p.get("realized_pnl", 0)
            closed   = _fmt_date(p.get("closed_at"))

            status_label = {"tp_hit": "✅ TP Hit", "sl_hit": "🔴 SL Hit", "closed": "🔒 Closed"}.get(status, status)
            ws_hist.append([
                kode, status_label, _fmt_rp(entry), _fmt_rp(exit_p), qty,
                _fmt_rp(pnl), _fmt_rp(sl), _fmt_rp(tp1),
                created_at, closed,
            ])
            # Warnai baris berdasarkan profit/loss
            row_fill = green_fill if float(pnl or 0) >= 0 else red_fill
            for col in range(1, len(hist_headers) + 1):
                cell = ws_hist.cell(row=row_idx, column=col)
                cell.fill      = row_fill
                cell.border    = thin_border
                cell.alignment = center if col in (1, 2, 5, 9, 10) else right

    # ── Summary row di History sheet ──────────────────────────────────────────
    if hist_rows > 0:
        all_pnl = [p.get("realized_pnl", 0) or 0 for p in positions if p.get("status") != "open"]
        total_pnl = sum(float(x) for x in all_pnl)
        ws_hist.append([])  # blank row
        summary_row = hist_rows + 3
        ws_hist.cell(summary_row, 1, "TOTAL PnL").font = Font(bold=True)
        ws_hist.cell(summary_row, 6, f"Rp {total_pnl:,.0f}").font = Font(
            bold=True, color="2E7D32" if total_pnl >= 0 else "C62828"
        )

    # ── Auto-fit kolom ────────────────────────────────────────────────────────
    for ws in [ws_open, ws_hist]:
        for col in ws.columns:
            max_len = max((len(str(c.value or "")) for c in col), default=0)
            ws.column_dimensions[get_column_letter(col[0].column)].width = min(max_len + 4, 30)

    # ── Return bytes ──────────────────────────────────────────────────────────
    buffer = io.BytesIO()
    wb.save(buffer)
    buffer.seek(0)
    return buffer.read()
