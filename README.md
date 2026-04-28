# ORIS — Orion Insight
> Multi-agent AI riset & laporan saham Indonesia (IDX/BEI) via Telegram

## Arsitektur
```
Telegram User
    |
    v
telegram_bot.py  (python-telegram-bot)
    |
    v
ORIS Researcher  <-- yfinance: fundamental + teknikal
    |
    v
ORIS Writer      <-- laporan BUY/HOLD/SELL + entry/target/SL
    |
    v
Reply ke Telegram
```

## Cara Pakai

### A. Setup Lokal
```bash
python -m venv venv && source venv/bin/activate
pip install -r requirements.txt
cp .env.example .env
# Edit .env: isi OPENROUTER_API_KEY dan TELEGRAM_BOT_TOKEN
python telegram_bot.py    # Telegram bot
# atau
python main.py            # CLI mode
```

### B. Deploy ke Render (Gratis)
Lihat bagian DEPLOY RENDER di bawah.

## Daftar Command Telegram
| Command | Fungsi |
|---|---|
| `/start` | Sambutan + panduan |
| `/analisa BBCA` | Laporan lengkap Researcher → Writer |
| `/riset BBCA` | Riset cepat fundamental + teknikal |
| `/banding BBCA,BMRI,BBRI` | Bandingkan multi-saham |
| `/sektor perbankan` | Rekomendasi saham per sektor |
| `/help` | Daftar perintah |

## Deploy ke Render (Gratis, 24/7)

### Step 1 — Buat Bot Telegram
1. Buka @BotFather di Telegram
2. Ketik `/newbot` → ikuti instruksi
3. Salin **Bot Token** yang diberikan

### Step 2 — Upload ke GitHub
```bash
git init
git add .
git commit -m "Initial ORIS commit"
git remote add origin https://github.com/username/oris-bot.git
git push -u origin main
```

### Step 3 — Setup Render
1. Buka https://render.com → Sign Up (gratis, tanpa kartu kredit)
2. Klik **New** → **Web Service**
3. Connect GitHub repo kamu
4. Isi settings:
   - **Name**: oris-orion-insight
   - **Runtime**: Python 3
   - **Build Command**: `pip install -r requirements.txt`
   - **Start Command**: `python telegram_bot.py`
   - **Instance Type**: Free
5. Klik **Advanced** → **Add Environment Variable**:
   - `OPENROUTER_API_KEY` = (isi API key OpenRouter)
   - `TELEGRAM_BOT_TOKEN` = (isi token dari BotFather)
6. Klik **Create Web Service** → tunggu deploy selesai

### Step 4 — Keep-Alive (Opsional tapi dianjurkan)
Render free tier sleep setelah 15 menit tidak ada request.
Bot Telegram menggunakan polling, jadi Flask keep-alive sudah tertanam.
Untuk extra stabilitas, daftarkan URL Render ke UptimeRobot:
1. Buka https://uptimerobot.com → Sign Up gratis
2. Add Monitor → HTTP(s) → masukkan URL Render kamu
3. Interval: 5 menit
Selesai! Bot akan jalan 24/7 gratis.

## Model (config.py)
- Default (gratis): `meta-llama/llama-3.3-70b-instruct:free`
- Premium researcher: `deepseek/deepseek-v3`
- Premium writer: `anthropic/claude-sonnet-4-6`
