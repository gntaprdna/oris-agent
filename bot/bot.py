"""
ORIS — Orion Insight | Telegram Bot
Jalankan lokal : python bot/telegram.py  (atau python -m bot.telegram)
Deploy Render  : startCommand = python bot/telegram.py
"""
import asyncio
import io
import logging
import os
import re
import threading
from datetime import datetime

from dotenv import load_dotenv
from flask import Flask
from telegram import Update, InlineKeyboardMarkup, InlineKeyboardButton
from telegram.ext import (
    Application, CommandHandler, MessageHandler,
    CallbackQueryHandler, ContextTypes, filters,
)

# Import dari modul baru (orion-brain structure)
from agent.core.executor import run_with_fallback
from agent.core.planner import needs_writer
from workflows.analisa_flow import run_analisa, run_quick_research
from utils.pdf_maker import generate_pdf_report
from config.settings import PORT
from tools.portfolio import (
    save_position, get_portfolio, get_open_positions,
    get_trade_history, close_position, update_position,
    get_portfolio_summary, calc_pnl, get_equity_summary,
    get_modal, set_user_pref,
)
from utils.export_xlsx import generate_portfolio_xlsx


load_dotenv()

logging.basicConfig(
    format="%(asctime)s [ORIS] %(levelname)s: %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

# ── Flask keep-alive (wajib untuk Render free tier) ───────────────────────────
flask_app = Flask(__name__)

@flask_app.route("/")
def home():
    return "ORIS — Orion Insight is running! 🌟", 200

@flask_app.route("/health")
def health():
    return {"status": "ok", "service": "ORIS Orion Insight v2"}, 200

def run_flask():
    flask_app.run(host="0.0.0.0", port=PORT)


# ── Helpers ───────────────────────────────────────────────────────────────────
def escape_md(text: str) -> str:
    """Strip Markdown formatting → plain text untuk Telegram."""
    text = re.sub(r'\*{1,3}(.*?)\*{1,3}', r'\1', text)
    text = re.sub(r'_{1,2}(.*?)_{1,2}', r'\1', text)
    text = re.sub(r'`{1,3}(.*?)`{1,3}', r'\1', text, flags=re.DOTALL)
    text = re.sub(r'\[(.*?)\]\(.*?\)', r'\1', text)
    return text.strip()


def split_message(text: str, limit: int = 4000) -> list[str]:
    return [text[i:i+limit] for i in range(0, len(text), limit)]


async def send_long(update: Update, text: str):
    """Kirim teks panjang sebagai plain text (anti parse_mode error)."""
    clean = escape_md(text)
    for chunk in split_message(clean):
        await update.message.reply_text(chunk)


async def process_and_send(update: Update, text: str):
    """Handle [REQUEST_PDF] tag + kirim teks."""
    if "[REQUEST_PDF]" in text:
        text     = text.replace("[REQUEST_PDF]", "")
        pdf_path = "/tmp/oris_report.pdf"
        try:
            generate_pdf_report(text, pdf_path)
            await send_long(update, text)
            await update.message.reply_document(
                document=open(pdf_path, "rb"),
                filename="ORIS_Insight_Report.pdf",
            )
            os.remove(pdf_path)
            return
        except Exception as e:
            logger.error(f"Gagal generate PDF: {e}")
            await update.message.reply_text("⚠️ Gagal membuat file PDF laporan.")

    await send_long(update, text)


# ── Command Handlers ──────────────────────────────────────────────────────────
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = (
        "*🌟 ORIS — Orion Insight v2*\n"
        "Multi-agent AI riset saham Indonesia (IDX/BEI)\n\n"
        "*Commands:*\n"
        "`/analisa BBCA` — laporan lengkap\n"
        "`/riset BBCA` — riset cepat\n"
        "`/banding BBCA,BMRI,BBRI` — bandingkan saham\n"
        "`/sektor perbankan` — rekomendasi per sektor\n"
        "`/beli` `/posisi` `/jual` — manage portfolio\n"
        "`/myid` — lihat Chat ID kamu\n"
        "`/help` — daftar perintah"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


async def cmd_myid(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Tampilkan Chat ID user — berguna untuk setup TELEGRAM_NOTIFY_CHAT_ID."""
    uid  = update.effective_user.id
    name = update.effective_user.first_name or "User"
    await update.message.reply_text(
        f"👤 *{name}*\n"
        f"Chat ID kamu: `{uid}`\n\n"
        f"Salin angka ini ke `.env` sebagai:\n"
        f"`TELEGRAM_NOTIFY_CHAT_ID={uid}`",
        parse_mode="Markdown",
    )


async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = (
        "*📋 ORIS Command List*\n\n"
        "*📊 Analisa Saham*\n"
        "`/analisa [KODE]` — laporan Researcher + Writer\n"
        "  contoh: `/analisa BBCA`\n\n"
        "`/riset [KODE]` — data fundamental + teknikal\n"
        "  contoh: `/riset TLKM`\n\n"
        "`/banding [KODE1,KODE2,...]` — bandingkan saham\n"
        "  contoh: `/banding BBCA,BMRI,BBRI`\n\n"
        "`/sektor [NAMA]` — rekomendasi per sektor\n"
        "  pilihan: perbankan, consumer, energi, tambang,\n"
        "  infrastruktur, properti, kesehatan, teknologi\n\n"
        "*💼 Portfolio Management*\n"
        "`/beli KODE QTY ENTRY SL TP1 [TP2]` — catat posisi baru\n"
        "  contoh: `/beli BBCA 100 9500 9000 10500`\n\n"
        "`/posisi` — lihat semua posisi open + harga terkini\n\n"
        "`/jual KODE` — tutup posisi\n"
        "  contoh: `/jual BBCA`"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


async def cmd_analisa(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text("⚠️ Contoh: `/analisa BBCA`", parse_mode="Markdown")
        return
    kode = ctx.args[0].upper()
    await update.message.reply_text(f"🔍 ORIS Researcher menganalisa *{kode}*...", parse_mode="Markdown")
    try:
        _, writer_out = await run_analisa(kode)
        await update.message.reply_text("✍️ ORIS Writer menyusun laporan...")
        await process_and_send(update, writer_out)
    except Exception as e:
        logger.error(f"Error analisa {kode}: {e}")
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_riset(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text("⚠️ Contoh: `/riset BBCA`", parse_mode="Markdown")
        return
    kode = ctx.args[0].upper()
    await update.message.reply_text(f"🔍 Mencari data *{kode}*...", parse_mode="Markdown")
    try:
        result = await run_quick_research(
            f"Ambil data fundamental dan teknikal lengkap untuk {kode}. Gunakan semua tools."
        )
        await process_and_send(update, result)
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_banding(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text("⚠️ Contoh: `/banding BBCA,BMRI,BBRI`", parse_mode="Markdown")
        return
    kode_list = ctx.args[0].upper()
    await update.message.reply_text(f"🔍 Membandingkan *{kode_list}*...", parse_mode="Markdown")
    try:
        result = await run_quick_research(
            f"Bandingkan saham berikut dan tentukan yang paling menarik: {kode_list}"
        )
        await process_and_send(update, result)
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_sektor(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text("⚠️ Contoh: `/sektor perbankan`", parse_mode="Markdown")
        return
    sektor = " ".join(ctx.args)
    await update.message.reply_text(f"🔍 Mencari saham terbaik di sektor *{sektor}*...", parse_mode="Markdown")
    try:
        result = await run_quick_research(
            f"Rekomendasikan 2-3 saham terbaik di sektor {sektor} "
            "saat ini beserta alasan dan data teknikalnya."
        )
        await process_and_send(update, result)
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_chat(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Handle pesan teks biasa tanpa command."""
    text = update.message.text
    if not text or not text.strip():
        return

    await update.message.chat.send_action("typing")
    await update.message.reply_text("🔍 ORIS sedang menganalisa...")

    try:
        res = await run_with_fallback(text.strip(), agent_type="researcher")

        # Writer hanya dipanggil kalau:
        # 1. Planner classify sebagai intent "analisa"
        # 2. Query mengandung kode saham spesifik (bukan IHSG/market umum)
        if needs_writer(text) and _has_stock_code(text):
            await update.message.reply_text("✍️ ORIS Writer menyusun laporan...")
            report = await run_with_fallback(
                f"Tulis laporan analisa saham profesional berdasarkan data riset berikut ini.\n"
                f"PENTING: Gunakan HANYA data yang ada di bawah ini. Jangan karang data apapun.\n\n"
                f"=== DATA RISET ===\n{res.final_output}\n=== END DATA ===",
                agent_type="writer",
            )
            await process_and_send(update, report.final_output)
        else:
            await process_and_send(update, res.final_output)

    except Exception as e:
        logger.error(f"Error chat: {e}")
        await update.message.reply_text(f"❌ Error: {e}")


def _has_stock_code(text: str) -> bool:
    """
    Cek apakah query mengandung kode saham IDX spesifik (2-4 huruf kapital).
    Return False untuk query IHSG/pasar umum.
    """
    _MARKET_GENERAL = {"ihsg", "jkse", "idx", "pasar", "bursa", "market"}
    words = text.upper().split()

    # Exclude query yang hanya tentang market umum
    text_lower = text.lower()
    if any(kw in text_lower for kw in ["ihsg", "pasar modal", "bursa saham", "market update", "morning brief"]):
        # Kecuali jika ada kode saham spesifik di samping keyword market
        stock_words = [w for w in words if 2 <= len(w) <= 5 and w.isalpha() and w not in _MARKET_GENERAL]
        return len(stock_words) > 0

    # Ada kata 2-5 huruf yang kemungkinan kode saham
    stock_words = [w for w in words if 2 <= len(w) <= 5 and w.isalpha() and w not in _MARKET_GENERAL]
    return len(stock_words) > 0


# ── Inline Keyboard Builders ─────────────────────────────────────────────────

def _kb_posisi_main() -> InlineKeyboardMarkup:
    """Tombol utama di bawah /posisi."""
    return InlineKeyboardMarkup([
        [
            InlineKeyboardButton("🔄 Refresh",  callback_data="port:refresh"),
            InlineKeyboardButton("📋 History",  callback_data="port:history"),
            InlineKeyboardButton("📊 Export",   callback_data="port:export"),
        ],
        [
            InlineKeyboardButton("💰 Set Modal", callback_data="port:modal_info"),
        ],
    ])


def _kb_after_beli(kode: str) -> InlineKeyboardMarkup:
    """Tombol setelah /beli berhasil."""
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("💼 Lihat Posisi", callback_data="port:refresh"),
        InlineKeyboardButton(f"🔒 Jual {kode}", callback_data=f"port:jual_market:{kode}"),
    ]])


def _kb_after_jual() -> InlineKeyboardMarkup:
    """Tombol setelah /jual berhasil."""
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("💼 Posisi",   callback_data="port:refresh"),
        InlineKeyboardButton("📋 History",  callback_data="port:history"),
        InlineKeyboardButton("📊 Export",   callback_data="port:export"),
    ]])


def _kb_after_history() -> InlineKeyboardMarkup:
    """Tombol setelah /history."""
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("💼 Posisi",  callback_data="port:refresh"),
        InlineKeyboardButton("📊 Export", callback_data="port:export"),
    ]])


def _kb_jual_position(kode: str) -> list[InlineKeyboardButton]:
    """Baris tombol Jual untuk satu posisi (dipakai di dalam keyboard posisi)."""
    return [
        InlineKeyboardButton(f"🔒 Jual {kode} (market)", callback_data=f"port:jual_market:{kode}"),
        InlineKeyboardButton(f"📈 Analisa {kode}",       callback_data=f"port:analisa:{kode}"),
    ]


# ── Price Fetcher ─────────────────────────────────────────────────────────────
def get_price_jk(kode: str, fallback: float = 0.0) -> float:
    """
    Ambil harga terkini saham IDX via yfinance.
    Fallback chain: fast_info.lastPrice → history(1d) → history(5d) → fallback

    Notes:
    - yfinance .JK bisa delay ~15 menit (bukan real-time sejati)
    - Di luar market hours, return harga penutupan hari terakhir
    - fallback = entry_price agar PnL tidak jadi 0 kalau yfinance error
    """
    import yfinance as yf
    ticker = yf.Ticker(f"{kode}.JK")

    # Coba fast_info dulu (paling cepat)
    try:
        price = ticker.fast_info.get("lastPrice") or ticker.fast_info.get("last_price")
        if price and float(price) > 0:
            return float(price)
    except Exception:
        pass

    # Fallback ke history 1 hari
    try:
        hist = ticker.history(period="1d", interval="1m")
        if not hist.empty:
            return float(hist["Close"].iloc[-1])
    except Exception:
        pass

    # Fallback ke history 5 hari (untuk weekend/libur)
    try:
        hist = ticker.history(period="5d")
        if not hist.empty:
            return float(hist["Close"].iloc[-1])
    except Exception:
        pass

    logger.warning(f"[price] Gagal fetch harga {kode}, pakai fallback {fallback:,.0f}")
    return fallback

async def cmd_beli(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """
    /beli BBCA 100 9500 9000 10500
         kode  qty entry  sl   tp1  [tp2 opsional]
    """
    usage = "⚠️ Format: `/beli KODE QTY ENTRY SL TP1 [TP2]`\nContoh: `/beli BBCA 100 9500 9000 10500`"
    args  = ctx.args
    if not args or len(args) < 5:
        await update.message.reply_text(usage, parse_mode="Markdown")
        return
    try:
        kode        = args[0].upper()
        quantity    = int(args[1])
        entry_price = float(args[2])
        sl          = float(args[3])
        tp1         = float(args[4])
        tp2         = float(args[5]) if len(args) > 5 else None
        user_id     = str(update.effective_user.id)

        save_position(
            kode=kode, entry_price=entry_price, quantity=quantity,
            sl=sl, tp1=tp1, tp2=tp2, user_id=user_id,
        )

        msg = (
            f"✅ *Posisi disimpan: {kode}*\n"
            f"📌 Entry : Rp {entry_price:,.0f}\n"
            f"📦 Lot   : {quantity}\n"
            f"🛑 SL    : Rp {sl:,.0f}\n"
            f"🎯 TP1   : Rp {tp1:,.0f}"
        )
        if tp2:
            msg += f"\n🎯 TP2   : Rp {tp2:,.0f}"
        await update.message.reply_text(
            msg, parse_mode="Markdown",
            reply_markup=_kb_after_beli(kode),
        )

    except (ValueError, IndexError):
        await update.message.reply_text(usage, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"cmd_beli error: {e}")
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_posisi(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Tampilkan equity overview + semua posisi open dengan PnL net + fee."""
    user_id = str(update.effective_user.id)
    try:
        positions = get_open_positions(user_id)

        # ── Fetch harga semua kode sekaligus ──────────────────────────────
        price_map: dict[str, float] = {}
        for p in positions:
            kode = p.get("kode", "")
            price_map[kode] = get_price_jk(kode, fallback=float(p.get("entry_price", 0)))

        # ── Equity summary (dengan harga terkini) ─────────────────────────
        equity = get_equity_summary(user_id, price_map)
        modal       = equity["modal"]
        eq_val      = equity["equity"]
        cash        = equity["cash"]
        float_pnl   = equity["floating_pnl"]
        real_pnl    = equity["realized_pnl"]
        eq_pct      = equity["equity_pct"]
        cash_pct    = equity["cash_pct"]
        open_pct    = equity["open_pct"]
        n_closed    = equity["n_closed"]

        def _bar(pct, width=10):
            filled = round(min(100, max(0, pct)) / 100 * width)
            return "▰" * filled + "▱" * (width - filled)

        eq_icon = "📈" if eq_pct >= 0 else "📉"
        lines   = [
            f"💼 *Equity* {eq_icon} `Rp {eq_val:,.0f}`",
            f"   _{eq_pct:+.2f}% dari modal Rp {modal:,.0f}_",
            "",
            f"`{_bar(cash_pct)}`  Cash {cash_pct:>4.0f}%  `Rp {cash:,.0f}`",
            f"`{_bar(open_pct)}`  Open {open_pct:>4.0f}%  `Rp {equity['committed']:,.0f}`",
            "",
            f"💹 Realized  *{real_pnl:+,.0f}*  _({n_closed} closed)_",
            f"📊 Floating  *{float_pnl:+,.0f}*  _({len(positions)} open)_",
        ]

        if cash < 0:
            lines.append("\_\_ ⚠️ Cash negatif — set modal: `/modal ANGKA`\_\_")

        if not positions:
            lines.append("\n📭 _Tidak ada posisi open saat ini._")
            lines.append("\nGunakan `/beli KODE QTY ENTRY SL TP1` untuk catat posisi.")
            await update.message.reply_text("\n".join(lines), parse_mode="Markdown")
            return

        lines.append("")
        lines.append("─" * 24)

        # ── Card per posisi ───────────────────────────────────────────────
        for p in positions:
            kode  = p["kode"]
            price = price_map.get(kode, float(p["entry_price"]))
            pnl_d = calc_pnl(p, price, user_id=user_id)

            entry     = pnl_d["entry"]
            net_pnl   = pnl_d["net_pnl"]
            gross_pnl = pnl_d["gross_pnl"]
            total_fee = pnl_d["total_fee"]
            pct       = pnl_d["pct_pnl"]
            warning   = pnl_d.get("warning")
            tp1       = pnl_d.get("tp1") or 0
            tp2       = pnl_d.get("tp2")
            sl        = pnl_d.get("sl") or 0

            pnl_icon = "🟢" if net_pnl >= 0 else "🔴"

            card = [
                f"{pnl_icon} *{kode}* — Entry: `Rp {entry:,.0f}` | Lot: {pnl_d['quantity']}",
                f"   💰 `Rp {price:,.0f}` ({pct:+.1f}%)",
                f"   Net PnL: `Rp {net_pnl:+,.0f}`",
                f"   _gross Rp {gross_pnl:+,.0f} | fee Rp {total_fee:,.0f}_",
            ]

            # SL / TP
            sl_icon  = "🔴" if sl and price <= float(sl) * 1.01 else "🛑"
            tp1_icon = "✅" if tp1 and price >= float(tp1) * 0.99 else "🎯"
            card.append(f"   {sl_icon} SL `{sl:,.0f}`  {tp1_icon} TP1 `{tp1:,.0f}`" +
                        (f"  🎯 TP2 `{float(tp2):,.0f}`" if tp2 else ""))

            if warning:
                card.append(f"   {warning}")

            lines.extend(card)
            lines.append("")

        lines.append("_Fee: beli 0.15% | jual 0.25% (IDX default)_")

        # Susun keyboard: tombol Jual per posisi + baris aksi utama
        kb_rows = []
        for p in positions:
            kb_rows.append(_kb_jual_position(p["kode"]))
        kb_rows.append([
            InlineKeyboardButton("🔄 Refresh",  callback_data="port:refresh"),
            InlineKeyboardButton("📋 History",  callback_data="port:history"),
            InlineKeyboardButton("📊 Export",   callback_data="port:export"),
        ])
        kb_rows.append([
            InlineKeyboardButton("💰 Set Modal", callback_data="port:modal_info"),
        ])

        await update.message.reply_text(
            "\n".join(lines), parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup(kb_rows),
        )

    except Exception as e:
        logger.error(f"cmd_posisi error: {e}")
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_jual(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """
    /jual BBCA [exit_price]  — tutup posisi dengan harga exit
    Contoh:
      /jual BBCA 10200        ← tutup di harga 10200
      /jual BBCA              ← tutup di harga pasar terkini
    """
    if not ctx.args:
        await update.message.reply_text(
            "⚠️ Format: `/jual KODE [HARGA_EXIT]`\nContoh: `/jual BBCA 10200`",
            parse_mode="Markdown")
        return

    kode    = ctx.args[0].upper()
    user_id = str(update.effective_user.id)

    if len(ctx.args) > 1:
        try:
            exit_price = float(ctx.args[1])
        except ValueError:
            await update.message.reply_text(
                "⚠️ Harga exit harus angka. Contoh: `/jual BBCA 10200`",
                parse_mode="Markdown")
            return
    else:
        try:
            exit_price = get_price_jk(kode, fallback=0.0)
        except Exception:
            exit_price = 0.0

    try:
        result = close_position(kode, exit_price, "closed", user_id)
        if result is None:
            await update.message.reply_text(
                f"⚠️ Posisi *{kode}* tidak ditemukan atau sudah ditutup.",
                parse_mode="Markdown")
            return

        pnl_d     = result.get("_pnl") or {}
        entry     = float(result.get("entry_price", 0))
        qty       = int(result.get("quantity", 1))
        net_pnl   = float(pnl_d.get("net_pnl",   result.get("realized_pnl", 0) or 0))
        gross_pnl = float(pnl_d.get("gross_pnl", net_pnl))
        total_fee = float(pnl_d.get("total_fee", 0))
        pct_pnl   = float(pnl_d.get("pct_pnl",   0))
        icon      = "✅" if net_pnl >= 0 else "🔴"
        verdict   = "Profit" if net_pnl > 0 else ("Loss" if net_pnl < 0 else "Break-even")

        msg = (
            f"🔒 *Posisi {kode} ditutup — {verdict}*\n\n"
            f"📌 Entry     : `Rp {entry:,.0f}`\n"
            f"📤 Exit      : `Rp {exit_price:,.0f}`\n"
            f"📦 Lot       : {qty}\n\n"
            f"{icon} *Net PnL   : `Rp {net_pnl:+,.0f}` ({pct_pnl:+.2f}%)*\n"
            f"   _gross `Rp {gross_pnl:+,.0f}` | fee `Rp {total_fee:,.0f}`_\n\n"
            f"/history — lihat semua trade | /export — download Excel"
        )
        await update.message.reply_text(
            msg, parse_mode="Markdown",
            reply_markup=_kb_after_jual(),
        )


    except Exception as e:
        logger.error(f"cmd_jual error: {e}")
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_history(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Riwayat trade closed dengan win rate, total fee, hold duration."""
    user_id = str(update.effective_user.id)
    try:
        trades = get_trade_history(user_id)
        if not trades:
            await update.message.reply_text(
                "📭 Belum ada trade history.\n\n"
                "Tutup posisi dengan `/jual KODE HARGA` untuk mulai mencatat."
            )
            return

        total_pnl = total_fee = total_gross = 0.0
        wins = losses = 0
        for t in trades:
            ep    = float(t.get("exit_price") or t.get("entry_price") or 0)
            pnl_d = calc_pnl(t, ep, user_id=user_id)
            total_pnl   += pnl_d["net_pnl"]
            total_fee   += pnl_d["total_fee"]
            total_gross += pnl_d["gross_pnl"]
            if pnl_d["net_pnl"] > 0:  wins += 1
            elif pnl_d["net_pnl"] < 0: losses += 1

        winrate = (wins / len(trades)) * 100 if trades else 0

        def _compact(n):
            s, v = ("+", abs(n)) if n >= 0 else ("-", abs(n))
            if v >= 1_000_000: return f"{s}Rp {v/1_000_000:.1f}M"
            if v >= 1_000:     return f"{s}Rp {v/1_000:.0f}k"
            return f"{s}Rp {v:.0f}"

        lines = [
            f"📋 *Trade History — {len(trades)} trade*",
            f"WR: *{winrate:.0f}%* 🟢{wins} 🔴{losses}",
            f"Net PnL  : `{_compact(total_pnl)}`",
            f"Gross    : `{_compact(total_gross)}`",
            f"Total Fee: `Rp {total_fee:,.0f}`",
            "",
        ]

        for t in trades[:10]:
            ep    = float(t.get("exit_price") or t.get("entry_price") or 0)
            pnl_d = calc_pnl(t, ep, user_id=user_id)
            net   = pnl_d["net_pnl"]
            hold  = pnl_d.get("hold_days")
            icon  = "✅" if net >= 0 else "🔴"
            label = {"tp_hit": "TP", "sl_hit": "SL", "closed": "Close"}.get(t.get("status"), "?")
            hold_str = f" · {hold}h" if hold else ""
            lines.append(
                f"{icon} *{t['kode']}* [{label}]{hold_str}\n"
                f"   {float(t.get('entry_price',0)):,.0f}→{ep:,.0f}"
                f" | `{_compact(net)}` _fee {pnl_d['total_fee']:,.0f}_"
            )

        if len(trades) > 10:
            lines.append(f"\n_...{len(trades)-10} trade lagi. Gunakan /export._")
        lines.append("\n/export — download Excel")
        await update.message.reply_text(
            "\n".join(lines), parse_mode="Markdown",
            reply_markup=_kb_after_history(),
        )

    except Exception as e:
        logger.error(f"cmd_history error: {e}")
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_export(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Export seluruh portfolio (open + history) ke file XLSX."""
    user_id = str(update.effective_user.id)
    try:
        await update.message.reply_text("📊 Menyiapkan file Excel...")
        all_pos = get_portfolio(user_id)
        if not all_pos:
            await update.message.reply_text("📭 Portfolio kosong, tidak ada data untuk diekspor.")
            return

        xlsx_bytes = generate_portfolio_xlsx(all_pos)
        filename   = f"ORIS_Portfolio_{datetime.now().strftime('%Y%m%d_%H%M')}.xlsx"

        await update.message.reply_document(
            document=io.BytesIO(xlsx_bytes),
            filename=filename,
            caption=(
                f"📊 *ORIS Portfolio Export*\n"
                f"{len(all_pos)} posisi | "
                f"Sheet: Open Positions + Trade History"
            ),
            parse_mode="Markdown",
        )
    except Exception as e:
        logger.error(f"cmd_export error: {e}")
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_modal(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """
    /modal          — lihat modal saat ini
    /modal 50000000 — set modal Rp 50 juta
    """
    user_id = str(update.effective_user.id)
    if ctx.args:
        try:
            nominal = float(ctx.args[0].replace(".", "").replace(",", ""))
            set_user_pref(user_id, "modal", str(nominal))
            await update.message.reply_text(
                f"✅ Modal awal diset: `Rp {nominal:,.0f}`\n"
                f"Equity dan cash di /posisi akan dihitung dari nilai ini.",
                parse_mode="Markdown"
            )
        except ValueError:
            await update.message.reply_text(
                "⚠️ Format: `/modal 50000000`\n"
                "Contoh: `/modal 50000000` → Rp 50 juta",
                parse_mode="Markdown"
            )
    else:
        modal = get_modal(user_id)
        await update.message.reply_text(
            f"💰 Modal awal: `Rp {modal:,.0f}`\n"
            f"_Ubah dengan: /modal ANGKA_",
            parse_mode="Markdown"
        )


# ── Inline Keyboard Callback Handler ─────────────────────────────────────────
async def handle_portfolio_callback(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Handle semua callback dari inline keyboard portfolio."""
    query = update.callback_query
    await query.answer()          # wajib, supaya loading spinner hilang

    user_id = str(query.from_user.id)
    data    = query.data or ""

    # ── port:refresh → /posisi ────────────────────────────────────────────
    if data == "port:refresh":
        # Jalankan logic posisi, edit pesan lama
        ctx.args = []
        # Delegate ke cmd_posisi tapi dengan query.message sebagai target
        fake_update = update
        await query.message.delete()
        await cmd_posisi(fake_update, ctx)
        return

    # ── port:history → /history ───────────────────────────────────────────
    if data == "port:history":
        await query.message.delete()
        await cmd_history(update, ctx)
        return

    # ── port:export → /export ─────────────────────────────────────────────
    if data == "port:export":
        await cmd_export(update, ctx)
        return

    # ── port:modal_info → /modal (show current) ───────────────────────────
    if data == "port:modal_info":
        from tools.portfolio import get_modal
        modal = get_modal(user_id)
        await query.answer(
            f"Modal: Rp {modal:,.0f}\nKetik /modal ANGKA untuk ubah.",
            show_alert=True
        )
        return

    # ── port:jual_market:KODE → jual di harga pasar ───────────────────────
    if data.startswith("port:jual_market:"):
        kode = data.split(":", 2)[2].upper()
        try:
            exit_price = get_price_jk(kode, fallback=0.0)
        except Exception:
            exit_price = 0.0

        from tools.portfolio import close_position, calc_pnl
        result = close_position(kode, exit_price, "closed", user_id)
        if result is None:
            await query.answer(f"⚠️ Posisi {kode} tidak ditemukan.", show_alert=True)
            return

        pnl_d   = result.get("_pnl") or {}
        net_pnl = float(pnl_d.get("net_pnl", result.get("realized_pnl", 0) or 0))
        pct     = float(pnl_d.get("pct_pnl", 0))
        icon    = "✅" if net_pnl >= 0 else "🔴"
        verdict = "Profit" if net_pnl > 0 else ("Loss" if net_pnl < 0 else "BEP")

        msg = (
            f"🔒 *{kode} ditutup — {verdict}*\n"
            f"Exit: `Rp {exit_price:,.0f}` | {icon} `{pct:+.2f}%`\n"
            f"Net PnL: `Rp {net_pnl:+,.0f}`\n"
            f"_gross {pnl_d.get('gross_pnl',0):+,.0f} | fee {pnl_d.get('total_fee',0):,.0f}_"
        )
        await query.message.reply_text(
            msg, parse_mode="Markdown",
            reply_markup=_kb_after_jual()
        )
        return

    # ── port:analisa:KODE → analisa saham ────────────────────────────────
    if data.startswith("port:analisa:"):
        kode = data.split(":", 2)[2].upper()
        await query.message.reply_text(
            f"🔍 Menganalisa *{kode}*...", parse_mode="Markdown"
        )
        ctx.args = [kode]
        await cmd_analisa(update, ctx)
        return


# ── Main ──────────────────────────────────────────────────────────────────────
def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN", "")
    if not token or "xxxx" in token:
        raise ValueError(
            "\n❌ TELEGRAM_BOT_TOKEN belum diset!\n"
            "   1. Buka @BotFather di Telegram\n"
            "   2. Ketik /newbot → ikuti instruksi\n"
            "   3. Salin token ke .env\n"
        )

    # Flask keep-alive di thread terpisah
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    logger.info("Flask keep-alive started on port %s", PORT)

    # Custom HTTPXRequest dengan timeout lebih besar
    from telegram.request import HTTPXRequest
    request = HTTPXRequest(
        connection_pool_size=8,
        connect_timeout=30.0,
        read_timeout=30.0,
        write_timeout=30.0,
        pool_timeout=30.0,
    )

    app = (
        Application.builder()
        .token(token)
        .request(request)
        .build()
    )

    app.add_handler(CommandHandler("start",   cmd_start))
    app.add_handler(CommandHandler("myid",    cmd_myid))
    app.add_handler(CommandHandler("help",    cmd_help))
    app.add_handler(CommandHandler("analisa", cmd_analisa))
    app.add_handler(CommandHandler("riset",   cmd_riset))
    app.add_handler(CommandHandler("banding", cmd_banding))
    app.add_handler(CommandHandler("sektor",  cmd_sektor))
    # Portfolio commands
    app.add_handler(CommandHandler("beli",    cmd_beli))
    app.add_handler(CommandHandler("posisi",  cmd_posisi))
    app.add_handler(CommandHandler("jual",    cmd_jual))
    app.add_handler(CommandHandler("history", cmd_history))
    app.add_handler(CommandHandler("export",  cmd_export))
    app.add_handler(CommandHandler("modal",   cmd_modal))
    app.add_handler(CallbackQueryHandler(handle_portfolio_callback, pattern="^port:"))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, cmd_chat))

    logger.info("ORIS Telegram Bot v2 started — polling...")
    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True,
    )


if __name__ == "__main__":
    main()
