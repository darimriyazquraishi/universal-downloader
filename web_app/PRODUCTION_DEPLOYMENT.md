# 🚀 Production Deployment & Ad Monetization Guide

This guide walks you through deploying the **Universal Downloader Web Application** to production and setting up high-RPM ad networks and affiliate revenue streams.

---

## 🏗️ 1. Architecture Summary

```mermaid
flowchart TD
    Client["Client Devices (iOS, Android, Tablet, Desktop)"] --> Cloudflare["Cloudflare (DNS, SSL, Edge Caching, DDoS Protection)"]
    Cloudflare --> Caddy["Reverse Proxy (Caddy / Nginx)"]
    Caddy --> FastAPI["FastAPI Engine (:8000)"]
    FastAPI --> Astro["Static Frontend (Astro v5 /dist)"]
    FastAPI --> Engine["Transcoder Engine (yt-dlp + FFmpeg + curl_cffi)"]
    FastAPI --> Sweeper["10-Min TTL File Reaper"]
    FastAPI --> Ads["Ad Switchboard (ads_config.json)"]
```

- **Frontend**: Astro v5 static distribution with Tailwind CSS v4, built to `frontend/dist/`.
- **Backend**: FastAPI async server running on Uvicorn, serving the Astro application and API routes.
- **Transcoding**: `yt-dlp` and bundled `imageio-ffmpeg` with asynchronous scratch storage auto-purged after 10 minutes.
- **Bot/DRM Handling**: `curl_cffi` for browser impersonation on Spotify embed metadata and TikTok clean streams.

---

## 💰 2. Ad Monetization Strategy

Media downloaders generate massive web traffic and high engagement. To monetize safely and maximize Revenue Per Mille (RPM):

### A. Recommended Ad Networks for Downloaders

| Ad Network | Best Ad Formats | Approval Time | Payout Methods | Minimum Payout |
| :--- | :--- | :--- | :--- | :--- |
| **Adsterra** | Native Banners (300x250), Social Bar, Popunder | Instant (10 mins) | PayPal, Bitcoin, Tether (USDT), Wire | $5 (Crypto/PayPal) |
| **Monetag** | Multi-Tag, In-Page Push, Interstitials | Instant | PayPal, Payoneer, Crypto, Wire | $5 |
| **PropellerAds** | OnClick Popunder, Push Notifications | Fast (< 24 hrs) | PayPal, Wire, Payoneer | $5 |
| **AdSense** | Display Banners (Header & Sticky Bottom) | 2–7 days | Bank Transfer | $100 |

> [!TIP]
> **Ad Network Strategy**: Google AdSense restricts direct YouTube downloading. To avoid policy issues with AdSense:
> 1. Use **Adsterra** or **Monetag** for conversion modals and download buttons.
> 2. Use **VPN and Cloud Storage Affiliates** for high-ticket revenue.

### B. High-Ticket Affiliate Marketing

Download site visitors are highly motivated by speed, privacy, and storage. Adding affiliate banners converts exceptionally well:

1. **VPN Affiliate Programs**:
   - **NordVPN / Surfshark / ExpressVPN**: Pay **40% to 100%** on new signups ($20–$50 per referral).
   - High conversion rate when placed on download modal interstitial or header.
2. **Cloud Storage Programs**:
   - **pCloud / Mega / Dropbox**: Pay **20% to 50%** recurring commissions.

### C. Configuring `ads_config.json`

To switch networks or insert your publisher IDs, edit `web_app/ads_config.json`:

```json
{
  "enabled": true,
  "active_network": "adsterra",
  "networks": {
    "adsterra": {
      "banner_728x90_key": "YOUR_ADSTERRA_KEY_728x90",
      "banner_300x250_key": "YOUR_ADSTERRA_KEY_300x250"
    },
    "monetag": {
      "zone_id": "YOUR_MONETAG_ZONE_ID"
    },
    "adsense": {
      "client_id": "ca-pub-XXXXXXXXXXXXXXXX",
      "slots": {
        "header_leaderboard": "1234567890",
        "in_content_rectangle": "0987654321",
        "modal_interstitial": "1122334455"
      }
    }
  },
  "affiliate_fallbacks": {
    "vpn_referral_url": "https://surfshark.club/friend/YOUR_AFFILIATE_ID",
    "cloud_storage_url": "https://pcloud.com/affiliate/YOUR_ID"
  }
}
```

---

## 🚢 3. Production Deployment Options

### Option 1: Docker Compose (Recommended)

1. Build and launch the containerized stack:
```bash
cd universal-downloader/web_app
docker compose up -d --build
```
2. The service will be live on `http://localhost:8000`.

### Option 2: Linux VPS with Caddy (Automatic SSL)

1. **Install Prerequisites**:
```bash
sudo apt update && sudo apt install -y python3-pip python3-venv ffmpeg nodejs npm caddy
```
2. **Clone & Setup Environment**:
```bash
git clone https://github.com/darimriyazquraishi/universal-downloader.git /var/www/downloader
cd /var/www/downloader

python3 -m venv .venv
source .venv/bin/activate
pip install -r universal-downloader/web_app/requirements.txt

# Build Frontend
cd universal-downloader/frontend
npm ci
npm run build
```
3. **Configure Systemd Service** (`/etc/systemd/system/downloader.service`):
```ini
[Unit]
Description=Universal Downloader Web Service
After=network.target

[Service]
User=www-data
WorkingDirectory=/var/www/downloader/universal-downloader/web_app
ExecStart=/var/www/downloader/.venv/bin/uvicorn server:app --host 127.0.0.1 --port 8000 --workers 4
Restart=always

[Install]
WantedBy=multi-user.target
```
4. **Configure Caddy Reverse Proxy** (`/etc/caddy/Caddyfile`):
```caddy
yourdomain.com {
    reverse_proxy 127.0.0.1:8000
    encode zstd gzip
}
```
5. **Start Services**:
```bash
sudo systemctl enable --now downloader
sudo systemctl restart caddy
```

---

## 🔒 4. Maintenance & Operations

- **Disk Usage**: Temporary downloads are kept in `temp_downloads/` and purged automatically by a background thread every 60 seconds (10-minute TTL).
- **Rate Limiting**: Built-in rate limiting (40 requests/min per IP) protects against scraping and server exhaustion.
- **Node.js Runtime for YouTube**: Ensure Node.js is installed in the environment to keep YouTube JS challenge deciphering fast and reliable.

