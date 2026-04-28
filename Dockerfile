# Gunakan image Python resmi
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install dependencies sistem (jika ada)
RUN apt-get update && apt-get install -y \
    build-essential \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements dan install
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy semua file proyek
COPY . .

# Port default (Hugging Face biasanya pakai 7860)
ENV PORT=7860
EXPOSE 7860

# Jalankan bot
CMD ["python", "telegram_bot.py"]
