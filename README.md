# Vertical 9:16 YouTube Live Stream Setup (`0%` Re-Encode Lag)

## Zero-Lag Secret (Sabse Zaroori Baat)
Live stream lag/buffer isliye hoti hai jab computer stream chalte waqt video ko live re-encode karta hai.
Is setup mein:
1. Video pehle **1 dafa** exact Vertical `9:16` (`30fps`, locked CBR + `2-sec keyframe -g 60`, `AAC 48kHz`) format mein tayyar hoti hai.
2. Uske baad FFmpeg `-c:v copy -c:a copy -re -stream_loop -1` se stream karta hai — **`< 2%` CPU usage, 0 frame drop, aur auto-reconnect on internet drop!**

---

## Option 1: GitHub Actions Par Chalana (Max ~5.8 Hours Per Run)
1. GitHub Repo **Settings → Secrets and variables → Actions → New repository secret**:
   - Name: **`YOUTUBE_STREAM_KEY`** (YouTube Studio → Go Live → Stream Key copy karke paste karein).
2. Apni prepared MP4 file Google Drive par upload karein ("Anyone with the link") ya `< 100 MB` file `media/` mein dalen.
3. **Actions → Vertical 9:16 YouTube Live Stream → Run workflow** → Google Drive link aur hours (`5.8`) likh kar chala dein.

> **Important Account Warning:** GitHub Actions hard cutoff **6 hours (`360 min`)** hota hai, aur CI servers ko lagatar 6-6 ghante streaming ke liye use karna GitHub Terms ke khilaf ja sakta hai (billing/account disable risk). Rozana lambi 6–24h zero-lag streaming ke liye **Option 2 (PC se `<2%` CPU stream)** ya **Free/Cheap Cloud VPS (Oracle Cloud Free Tier)** sabse mehfooz hal hai!

---

## Option 2: Apne PC Se Bina Lag Ke 6–24 Hours Stream Karna
1. Kisi bhi video ko 1 dafa Vertical `9:16` ready karne ke liye PowerShell mein chalayein:
   ```powershell
   .\prepare_vertical.ps1 -InputVideo "C:\path\to\your_video.mp4" -Mode blur_pad -Resolution 1080x1920
   ```
2. Phir `< 2%` CPU par zero-lag loop stream start karein:
   ```powershell
   .\stream_from_pc.ps1 -ReadyMp4 ".\vertical_ready_9_16.mp4" -StreamKey "YOUR_YT_STREAM_KEY" -Hours 6
   ```
*(Yeh file aap Google Drive par daal kar GitHub workflow mein `already_vertical_copy` mode se bhi zero-lag stream kar sakte hain!)*
