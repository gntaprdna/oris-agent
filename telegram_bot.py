"""
ORIS — Orion Insight | Telegram Bot
Jalankan lokal : python telegram_bot.py
Deploy Render  : start command = python telegram_bot.py
"""

import asyncio
import logging
import os
import re
import threading

from dotenv import load_dotenv
from flask import Flask
from telegram import Update
from telegram.ext import Application, CommandHandler, MessageHandler, ContextTypes, filters

from agent.core import run_with_fallback
from utils.pdf_maker import generate_pdf_report

load_dotenv()

logging.basicConfig(
    format="%(asctime)s [ORIS] %(levelname)s: %(message)s",
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Flask keep-alive — wajib untuk Render free tier agar tidak sleep
flask_app = Flask(__name__)

@flask_app.route("/")
def home():
    return "ORIS — Orion Insight is running! 🌟", 200

@flask_app.route("/health")
def health():
    return {"status": "ok", "service": "ORIS Orion Insight"}, 200

def run_flask():
    port = int(os.getenv("PORT", 8080))
    flask_app.run(host="0.0.0.0", port=port)


# ── Helper ───────────────────────────────────────────────────────────────────
def escape_md(text: str) -> str:
    """Escape karakter Markdown v1 yang sering bikin error di Telegram."""
    # Hapus formatting AI yang tidak konsisten, kirim sebagai plain text
    text = re.sub(r'\*{1,3}(.*?)\*{1,3}', r'\1', text)   # hapus bold/italic *
    text = re.sub(r'_{1,2}(.*?)_{1,2}', r'\1', text)      # hapus italic _
    text = re.sub(r'`{1,3}(.*?)`{1,3}', r'\1', text, flags=re.DOTALL)  # hapus code
    text = re.sub(r'\[(.*?)\]\(.*?\)', r'\1', text)        # hapus link [text](url)
    return text.strip()


def split_message(text: str, limit: int = 4000):
    """Split teks panjang agar tidak melebihi batas Telegram (4096 karakter)."""
    return [text[i:i+limit] for i in range(0, len(text), limit)]


async def send_long(update: Update, text: str):
    """Kirim pesan panjang tanpa parse_mode (plain text, anti error)."""
    clean = escape_md(text)
    for chunk in split_message(clean):
        await update.message.reply_text(chunk)  # ← tidak pakai parse_mode


async def process_and_send(update: Update, text: str):
    """Process text, handle PDF request if present, and send message."""
    if "[REQUEST_PDF]" in text:
        text = text.replace("[REQUEST_PDF]", "")
        pdf_path = "/tmp/oris_report.pdf"
        try:
            generate_pdf_report(text, pdf_path)
            await send_long(update, text)
            await update.message.reply_document(document=open(pdf_path, "rb"), filename="ORIS_Insight_Report.pdf")
            os.remove(pdf_path)
            return
        except Exception as e:
            logger.error(f"Failed to generate/send PDF: {e}")
            await update.message.reply_text("⚠️ Gagal membuat file PDF laporan.")
            
    await send_long(update, text)


# ── Command handlers ──────────────────────────────────────────────────────────
async def cmd_start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = (
        "*🌟 ORIS — Orion Insight*\n"
        "Multi-agent AI riset saham Indonesia (IDX/BEI)\n\n"
        "*Commands:*\n"
        "`/analisa BBCA` — laporan lengkap\n"
        "`/riset BBCA` — riset cepat\n"
        "`/banding BBCA,BMRI,BBRI` — bandingkan saham\n"
        "`/sektor perbankan` — rekomendasi per sektor\n"
        "`/help` — daftar lengkap perintah"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


async def cmd_help(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    msg = (
        "*📋 ORIS Command List*\n\n"
        "`/analisa [KODE]` — laporan Researcher + Writer\n"
        "  contoh: `/analisa BBCA`\n\n"
        "`/riset [KODE]` — data fundamental + teknikal\n"
        "  contoh: `/riset TLKM`\n\n"
        "`/banding [KODE1,KODE2,...]` — bandingkan saham\n"
        "  contoh: `/banding BBCA,BMRI,BBRI`\n\n"
        "`/sektor [NAMA]` — rekomendasi per sektor\n"
        "  pilihan: perbankan, consumer, energi, tambang,\n"
        "  infrastruktur, properti, kesehatan, teknologi\n"
        "  contoh: `/sektor perbankan`"
    )
    await update.message.reply_text(msg, parse_mode="Markdown")


async def cmd_analisa(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text("⚠️ Contoh: `/analisa BBCA`", parse_mode="Markdown")
        return
    kode = ctx.args[0].upper()
    await update.message.reply_text(f"🔍 ORIS Researcher menganalisa *{kode}*...", parse_mode="Markdown")
    try:
        res = await run_with_fallback(
            f"Analisa lengkap fundamental + teknikal untuk saham {kode}. Gunakan semua tools.",
            agent_type="researcher"
        )
        await update.message.reply_text("✍️ ORIS Writer menyusun laporan...")
        report = await run_with_fallback(
            f"Tulis laporan analisa saham profesional berdasarkan:\n\n{res.final_output}",
            agent_type="writer"
        )
        await process_and_send(update, report.final_output)
    except Exception as e:
        logger.error(f"Error analisa {kode}: {e}")
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_riset(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text("⚠️ Contoh: `/riset BBCA`", parse_mode="Markdown")
        return
    kode = ctx.args[0].upper()
    await update.message.reply_text(f"🔍 ORIS Researcher mencari data *{kode}*...", parse_mode="Markdown")
    try:
        res = await run_with_fallback(
            f"Ambil data fundamental dan teknikal lengkap untuk {kode}. Gunakan semua tools.",
            agent_type="researcher"
        )
        await process_and_send(update, res.final_output)
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_banding(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text("⚠️ Contoh: `/banding BBCA,BMRI,BBRI`", parse_mode="Markdown")
        return
    kode_list = ctx.args[0].upper()
    await update.message.reply_text(f"🔍 Membandingkan *{kode_list}*...", parse_mode="Markdown")
    try:
        res = await run_with_fallback(
            f"Bandingkan saham berikut dan tentukan yang paling menarik: {kode_list}",
            agent_type="researcher"
        )
        await process_and_send(update, res.final_output)
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_sektor(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    if not ctx.args:
        await update.message.reply_text("⚠️ Contoh: `/sektor perbankan`", parse_mode="Markdown")
        return
    sektor = " ".join(ctx.args)
    await update.message.reply_text(f"🔍 Mencari saham terbaik di sektor *{sektor}*...", parse_mode="Markdown")
    try:
        res = await run_with_fallback(
            f"Rekomendasikan 2-3 saham terbaik di sektor {sektor} saat ini beserta alasan dan data teknikalnya.",
            agent_type="researcher"
        )
        await process_and_send(update, res.final_output)
    except Exception as e:
        await update.message.reply_text(f"❌ Error: {e}")


async def cmd_chat(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    """Handle pesan teks biasa — langsung ke ORIS Researcher tanpa perlu command."""
    text = update.message.text
    if not text or not text.strip():
        return

    await update.message.chat.send_action("typing")
    await update.message.reply_text("🔍 ORIS sedang menganalisa...")

    try:
        res = await run_with_fallback(text.strip(), agent_type="researcher")

        # Tentukan apakah query butuh laporan terformat dari Writer
        kw_analisa = [
            "analisa", "layak", "swing", "rekomendasi", "review",
            "cek", "beli", "entry", "target", "kondisi", "fundamental",
            "teknikal", "riset", "sinyal", "setup"
        ]
        needs_writer = any(k in text.lower() for k in kw_analisa)

        if needs_writer:
            await update.message.reply_text("✍️ ORIS Writer menyusun laporan...")
            report = await run_with_fallback(
                f"Tulis laporan analisa saham profesional berdasarkan data riset ini:\n\n{res.final_output}",
                agent_type="writer"
            )
            await process_and_send(update, report.final_output)
        else:
            await process_and_send(update, res.final_output)

    except Exception as e:
        logger.error(f"Error chat: {e}")
        await update.message.reply_text(f"❌ Error: {e}")


# ── Main ─────────────────────────────────────────────────────────────────────
def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token or "xxxx" in token:
        raise ValueError(
            "\n❌ TELEGRAM_BOT_TOKEN belum diset!\n"
            "   1. Buka @BotFather di Telegram\n"
            "   2. Ketik /newbot → ikuti instruksi\n"
            "   3. Salin token ke .env\n"
        )

    # Jalankan Flask di thread terpisah (keep-alive untuk Render)
    flask_thread = threading.Thread(target=run_flask, daemon=True)
    flask_thread.start()
    logger.info("Flask keep-alive server started")

    # ── Tambahkan custom HTTPXRequest dengan timeout lebih besar ──
    from telegram.request import HTTPXRequest

    request = HTTPXRequest(
        connection_pool_size=8,
        connect_timeout=30.0,    # default: 5s → naikkan ke 30s
        read_timeout=30.0,       # default: 5s → naikkan ke 30s
        write_timeout=30.0,
        pool_timeout=30.0,
    )

    # Buat Telegram bot
    app = (
        Application.builder()
        .token(token)
        .request(request)        # ← pakai custom request
        .build()
    )

    app.add_handler(CommandHandler("start",   cmd_start))
    app.add_handler(CommandHandler("help",    cmd_help))
    app.add_handler(CommandHandler("analisa", cmd_analisa))
    app.add_handler(CommandHandler("riset",   cmd_riset))
    app.add_handler(CommandHandler("banding", cmd_banding))
    app.add_handler(CommandHandler("sektor",  cmd_sektor))

    # Handler pesan teks biasa (chat tanpa command)
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, cmd_chat))

    logger.info("ORIS Telegram Bot started — polling...")
    app.run_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True,  # ← skip backlog pesan lama
    )




if __name__ == "__main__":
    main()
