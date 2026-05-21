# 카페24 가상서버 배포 가이드 (계획)

> 이 문서는 **계획 문서**입니다. 실제 배포는 사장님이 SSH 정보·DB 접속 정보를 알려주시면 진행합니다.

---

## 구조

```
        인터넷
           │
           ▼
   game.kevinsaem.com  ←─ DNS A 레코드 → 카페24 가상서버 IP
           │
           ▼
   ┌─────────────────────────────┐
   │   카페24 가상서버 (Ubuntu)   │
   │                             │
   │   nginx :80/:443            │
   │   │                         │
   │   ├─ /         → 정적 HTML  │
   │   ├─ /assets/* → 정적 파일  │
   │   └─ /api/*    → FastAPI    │
   │                  :8000      │
   │                             │
   │   PostgreSQL :5432          │
   │     ├─ 기존 관리자 DB        │
   │     └─ + 게임용 테이블      │
   │                             │
   │   systemd: game-api.service │
   │   (uvicorn 자동 시작·재시작)│
   └─────────────────────────────┘
```

---

## 사장님께서 알려주실 정보 (안전한 채널로)

1. **카페24 가상서버 SSH 접속**
   - IP 주소
   - SSH 포트 (보통 22)
   - 사용자명 + 비밀번호 (또는 SSH 키 파일)

2. **PostgreSQL 접속**
   - 호스트 (보통 `127.0.0.1` — 같은 서버 안)
   - 포트 (보통 5432)
   - 기존 DB 이름
   - 게임용으로 새로 만들 DB 사용자명·비밀번호 (또는 기존 사용자 재사용)

3. **도메인 DNS**
   - `game.kevinsaem.com`의 A 레코드 설정 권한 (도메인 등록사 또는 카페24 DNS 관리)

> **비밀 정보는 절대 채팅창이나 git에 적지 마세요.** `.env.prod` 파일에만 저장하고, 그 파일은 `.gitignore`로 제외됩니다.

---

## 배포 단계 (계획)

### 1단계 — 서버 초기 설정
```bash
ssh kevinsaem@<서버IP>
sudo apt update && sudo apt upgrade -y
sudo apt install python3.11 python3.11-venv python3-pip nginx git -y
```

### 2단계 — 코드 가져오기
```bash
cd /var/www
sudo git clone https://github.com/kevinsaem/kevinsaem_students_gameweb.git game
sudo chown -R kevinsaem:kevinsaem game
cd game
python3.11 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

### 3단계 — 환경변수 (.env.prod)
```bash
cp .env.example .env.prod
nano .env.prod
# APP_ENV=prod
# APP_DEBUG=false
# SECRET_KEY=<랜덤 32자>
# DB_HOST=127.0.0.1
# DB_NAME=<기존 DB명>
# DB_USER=<사용자>
# DB_PASSWORD=<비밀번호>
# CORS_ORIGINS=https://game.kevinsaem.com
```

### 4단계 — DB 마이그레이션 (게임용 테이블만 추가)
```bash
APP_ENV=prod alembic upgrade head
```

### 5단계 — systemd 서비스
```bash
sudo nano /etc/systemd/system/game-api.service
```
```ini
[Unit]
Description=Kevinsaem Game API
After=network.target

[Service]
User=kevinsaem
WorkingDirectory=/var/www/game
Environment="APP_ENV=prod"
ExecStart=/var/www/game/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 2
Restart=on-failure

[Install]
WantedBy=multi-user.target
```
```bash
sudo systemctl enable --now game-api
sudo systemctl status game-api
```

### 6단계 — nginx 리버스 프록시
```bash
sudo nano /etc/nginx/sites-available/game.kevinsaem.com
```
```nginx
server {
    listen 80;
    server_name game.kevinsaem.com;

    # 정적 파일은 nginx가 직접 (빠름)
    location /assets/ {
        alias /var/www/game/assets/;
        expires 7d;
    }

    location ~ ^/(|index|lobby|mission)\.html$ {
        root /var/www/game;
        try_files $uri =404;
    }

    location = / {
        root /var/www/game;
        try_files /index.html =404;
    }

    # API는 FastAPI로
    location /api/ {
        proxy_pass http://127.0.0.1:8000;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```
```bash
sudo ln -s /etc/nginx/sites-available/game.kevinsaem.com /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl reload nginx
```

### 7단계 — SSL 인증서 (Let's Encrypt)
```bash
sudo apt install certbot python3-certbot-nginx -y
sudo certbot --nginx -d game.kevinsaem.com
# 자동 갱신 확인
sudo certbot renew --dry-run
```

### 8단계 — DNS 설정
도메인 등록사 또는 카페24 DNS 관리에서:
- 타입: A
- 호스트: `game`
- 값: 카페24 가상서버 IP

전파 1~10분 후 https://game.kevinsaem.com 접속 확인.

---

## 업데이트 배포 (이후 매번)

```bash
ssh kevinsaem@<서버IP>
cd /var/www/game
git pull
source .venv/bin/activate
pip install -r requirements.txt    # 의존성 변경 시
APP_ENV=prod alembic upgrade head  # 마이그레이션 변경 시
sudo systemctl restart game-api
```

---

## 모니터링

```bash
# API 로그
sudo journalctl -u game-api -f

# nginx 액세스 로그
sudo tail -f /var/log/nginx/access.log

# nginx 에러 로그
sudo tail -f /var/log/nginx/error.log
```
