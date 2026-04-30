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
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

# Import dari modul baru (orion-brain structure)
from agent.core.executor import run_with_fallback
from agent.core.planner import needs_writer
from workflows.analisa_flow import run_analisa, run_quick_research
from utils.pdf_maker import generate_pdf_report
from config.settings import PORT
from tools.portfolio import (
    save_position, get_portfolio, get_open_positions,
    get_trade_history, close_position, update_position,
    get_portfolio_summary,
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


# ── Portfolio Command Handlers ────────────────────────────────────────────────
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
        await update.message.reply_text(msg, parse_mode="Markdown")

    except (ValueError, IndexError):
        await update.message.reply_text(usage, parse_mode="Markdown")
    except Exception as e:
        logger.error(f"cmd_beli error: {e}")
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_posisi(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Tampilkan semua posisi open."""
    user_id = str(update.effective_user.id)
    try:
        positions = get_portfolio(user_id)
        open_pos  = [p for p in positions if p.get("status") == "open"]

        if not open_pos:
            await update.message.reply_text("📭 Tidak ada posisi open saat ini.")
            return

        import yfinance as yf
        lines = [f"📊 *Portfolio Open ({len(open_pos)} posisi)*\n"]
        for p in open_pos:
            kode  = p["kode"]
            entry = p["entry_price"]
            qty   = p.get("quantity", 1)
            sl    = p.get("sl", 0)
            tp1   = p.get("tp1", 0)

            # Cek harga terkini
            try:
                price = yf.Ticker(f"{kode}.JK").fast_info.get("lastPrice", 0)
                pct   = ((price - entry) / entry) * 100 if entry else 0
                pnl   = (price - entry) * qty
                price_str = f"Rp {price:,.0f} ({pct:+.1f}%) | PnL: Rp {pnl:+,.0f}"
            except:
                price_str = "(gagal fetch harga)"

            sl_icon  = "🔴" if sl and price and price <= sl * 1.02 else "🛑"
            tp1_icon = "✅" if tp1 and price and price >= tp1 * 0.98 else "🎯"

            lines.append(
                f"*{kode}* — Entry: Rp {entry:,.0f} | Lot: {qty}\n"
                f"  💰 {price_str}\n"
                f"  {sl_icon} SL: Rp {sl:,.0f}  {tp1_icon} TP1: Rp {tp1:,.0f}\n"
            )

        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

    except Exception as e:
        logger.error(f"cmd_posisi error: {e}")
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_jual(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """
    /jual BBCA [exit_price]  — tutup posisi dengan harga exit
    Contoh:
      /jual BBCA 10200        ← tutup di harga 10200
      /jual BBCA              ← tutup tanpa harga (pakai harga pasar)
    """
    if not ctx.args:
        await update.message.reply_text("⚠️ Format: `/jual KODE [HARGA_EXIT]`\nContoh: `/jual BBCA 10200`", parse_mode="Markdown")
        return

    kode    = ctx.args[0].upper()
    user_id = str(update.effective_user.id)

    # Coba ambil harga exit dari args, atau fetch dari market
    if len(ctx.args) > 1:
        try:
            exit_price = float(ctx.args[1])
        except ValueError:
            await update.message.reply_text("⚠️ Harga exit harus angka. Contoh: `/jual BBCA 10200`", parse_mode="Markdown")
            return
    else:
        # Fetch harga terkini
        try:
            import yfinance as yf
            exit_price = yf.Ticker(f"{kode}.JK").fast_info.get("lastPrice", 0)
        except Exception:
            exit_price = 0

    try:
        result = close_position(kode, exit_price, "closed", user_id)
        if result is None:
            await update.message.reply_text(f"⚠️ Posisi *{kode}* tidak ditemukan atau sudah ditutup.", parse_mode="Markdown")
            return

        pnl   = result.get("realized_pnl", 0) or 0
        entry = result.get("entry_price", 0)
        qty   = result.get("quantity", 1)
        icon  = "✅" if pnl >= 0 else "🔴"

        await update.message.reply_text(
            f"🔒 *Posisi {kode} ditutup*\n"
            f"📌 Entry  : Rp {entry:,.0f}\n"
            f"📤 Exit   : Rp {exit_price:,.0f}\n"
            f"📦 Lot    : {qty}\n"
            f"{icon} PnL    : Rp {pnl:+,.0f}\n\n"
            f"Gunakan /history untuk lihat semua trade.",
            parse_mode="Markdown",
        )
    except Exception as e:
        logger.error(f"cmd_jual error: {e}")
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_history(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Tampilkan riwayat trade yang sudah closed."""
    user_id  = str(update.effective_user.id)
    try:
        trades = get_trade_history(user_id)
        if not trades:
            await update.message.reply_text("📭 Belum ada trade history.")
            return

        total_pnl = sum(float(t.get("realized_pnl") or 0) for t in trades)
        win       = sum(1 for t in trades if float(t.get("realized_pnl") or 0) >= 0)
        winrate   = (win / len(trades)) * 100 if trades else 0

        lines = [
            f"📈 *Trade History ({len(trades)} trade)*\n"
            f"Win Rate : {winrate:.0f}% ({win}/{len(trades)})\n"
            f"Total PnL: Rp {total_pnl:+,.0f}\n"
        ]

        for t in trades[:10]:  # Max 10 baris
            pnl    = float(t.get("realized_pnl") or 0)
            icon   = "✅" if pnl >= 0 else "🔴"
            status = {"tp_hit": "TP", "sl_hit": "SL", "closed": "Close"}.get(t.get("status"), "?")
            lines.append(
                f"{icon} *{t['kode']}* [{status}] "
                f"Entry: {t['entry_price']:,.0f} → Exit: {t.get('exit_price', 0):,.0f} "
                f"| PnL: Rp {pnl:+,.0f}"
            )

        if len(trades) > 10:
            lines.append(f"\n_...dan {len(trades)-10} trade lainnya. Gunakan /export untuk lihat semua._")
        lines.append("\n/export — download semua sebagai Excel")

        await update.message.reply_text("\n".join(lines), parse_mode="Markdown")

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
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, cmd_chat))

    logger.info("ORIS Telegram Bot v2 started — polling...")
    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True,
    )


if __name__ == "__main__":
    main()
