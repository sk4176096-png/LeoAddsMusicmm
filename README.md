# LeoMultiIDManager

Multi-Account Telegram Userbot & Admin Control Panel system jo ek saath kai Telegram String Sessions ko manage karne, sirf Allowed Groups mein broadcast karne aur Voice Chat mein judne ki suvidha deta hai.

## Features
- **Multiple String Session Login:** Ek saath unlimited Telegram IDs (Pyrogram String Sessions) login aur manage karein.
- **Multiple Telegram IDs Management:** Admin Panel se live nayi ID jodein ya purani ID hatayein.
- **Group Message Broadcast (Sirf Allowed Groups mein):** Sirf unhi groups mein message jayega jinhe `/allow` command se permission di gayi hai.
- **Admin Control Panel:** Inline Buttons ke saath dashboard (`/start` ya `/panel`).
- **Voice Chat Support:** Sabhi active IDs ko ek saath kisi group ke Voice Chat mein join (`/joinvc`) ya leave (`/leavevc`) karayein.
- **Railway Deployment Ready:** `Dockerfile`, `Procfile`, `runtime.txt`, aur `.env.example` shamil hain.

## Repository Structure
```text
LeoMultiIDManager/
│
├── main.py
├── config.py
├── requirements.txt
├── Procfile
├── runtime.txt
├── Dockerfile
├── .env.example
│
├── core/
│   ├── sessions.py
│   ├── accounts.py
│   └── broadcast.py
│
├── handlers/
│   ├── admin.py
│   └── messages.py
│
└── README.md
```

## Admin Commands
| Command | Description |
| :--- | :--- |
| `/start` ya `/panel` | Welcome aur Admin Control Panel kholein |
| `/addsession <string>` | Naya Pyrogram String Session jodein |
| `/delsession <user_id>` | Kisi active Telegram ID ko hatayein |
| `/allow <chat_id> [Name]` | Kisi group ko broadcast ki permission dein |
| `/disallow <chat_id>` | Group se broadcast ki permission hatayein |
| `/broadcast` | Kisi message ko Reply karke sabhi Allowed Groups mein bhejein |
| `/joinvc <chat_id>` | Sabhi active IDs ko Voice Chat mein jodein |
| `/leavevc <chat_id>` | Sabhi active IDs ko Voice Chat se hatayein |
