# Deployment Guide

## DigitalOcean Droplet Deployment

### 1. Create Droplet

- **Size**: 4GB RAM, 2 vCPUs ($24/month)
- **OS**: Ubuntu 22.04 LTS
- **Region**: Choose closest to your location

### 2. Initial Server Setup

```bash
# SSH into server
ssh root@your-server-ip

# Create deployment user
adduser pricing
usermod -aG sudo pricing
su - pricing

# Update system
sudo apt update && sudo apt upgrade -y
```

### 3. Install Dependencies

```bash
# PostgreSQL
sudo apt install postgresql postgresql-contrib -y
sudo systemctl start postgresql
sudo systemctl enable postgresql

# Redis
sudo apt install redis-server -y
sudo systemctl start redis
sudo systemctl enable redis

# Python
sudo apt install python3.9 python3.9-venv python3-pip -y

# Chromium for Playwright
sudo apt install chromium-browser chromium-chromedriver -y
```

### 4. Database Setup

```bash
# Create database
sudo -u postgres psql

postgres=# CREATE DATABASE pricing_system;
postgres=# CREATE USER pricing_user WITH PASSWORD 'your_password';
postgres=# GRANT ALL PRIVILEGES ON DATABASE pricing_system TO pricing_user;
postgres=# \q
```

### 5. Application Deployment

```bash
# Clone repository
cd /opt
sudo mkdir pricing_system
sudo chown pricing:pricing pricing_system
cd pricing_system

# Upload files (use scp or git)
# scp -r /local/path/* pricing@your-server-ip:/opt/pricing_system/

# Create virtual environment
python3.9 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt
playwright install chromium
```

### 6. Configuration

```bash
# Copy and edit environment file
cp .env.example .env
nano .env

# Update these values:
DB_HOST=localhost
DB_PASSWORD=your_password
SHOPIFY_SHOP_URL=your-store.myshopify.com
SHOPIFY_ACCESS_TOKEN=your_token
# ... etc
```

### 7. Initialize Database

```bash
# Run schema
psql -h localhost -U pricing_user -d pricing_system -f database/schema.sql

# Sync products from store
python main.py sync-products
```

### 8. Setup Systemd Services

**Create worker service:**
```bash
sudo nano /etc/systemd/system/pricing-worker.service
```

```ini
[Unit]
Description=Pricing System Celery Worker
After=network.target postgresql.service redis.service

[Service]
Type=simple
User=pricing
Group=pricing
WorkingDirectory=/opt/pricing_system
Environment="PATH=/opt/pricing_system/venv/bin"
ExecStart=/opt/pricing_system/venv/bin/celery -A tasks worker --loglevel=info
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

**Create beat service:**
```bash
sudo nano /etc/systemd/system/pricing-beat.service
```

```ini
[Unit]
Description=Pricing System Celery Beat
After=network.target postgresql.service redis.service

[Service]
Type=simple
User=pricing
Group=pricing
WorkingDirectory=/opt/pricing_system
Environment="PATH=/opt/pricing_system/venv/bin"
ExecStart=/opt/pricing_system/venv/bin/celery -A tasks beat --loglevel=info
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

**Create flower monitoring service:**
```bash
sudo nano /etc/systemd/system/pricing-flower.service
```

```ini
[Unit]
Description=Pricing System Flower Monitor
After=network.target redis.service

[Service]
Type=simple
User=pricing
Group=pricing
WorkingDirectory=/opt/pricing_system
Environment="PATH=/opt/pricing_system/venv/bin"
ExecStart=/opt/pricing_system/venv/bin/celery -A tasks flower --port=5555
Restart=always

[Install]
WantedBy=multi-user.target
```

### 9. Enable and Start Services

```bash
sudo systemctl daemon-reload
sudo systemctl enable pricing-worker pricing-beat pricing-flower
sudo systemctl start pricing-worker pricing-beat pricing-flower

# Check status
sudo systemctl status pricing-worker
sudo systemctl status pricing-beat
sudo systemctl status pricing-flower
```

### 10. Setup Nginx (Optional - for Flower UI)

```bash
sudo apt install nginx -y

sudo nano /etc/nginx/sites-available/pricing-flower
```

```nginx
server {
    listen 80;
    server_name flower.yourdomain.com;

    location / {
        proxy_pass http://localhost:5555;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
    }
}
```

```bash
sudo ln -s /etc/nginx/sites-available/pricing-flower /etc/nginx/sites-enabled/
sudo nginx -t
sudo systemctl restart nginx
```

### 11. Setup Firewall

```bash
sudo ufw allow 22/tcp    # SSH
sudo ufw allow 80/tcp    # HTTP
sudo ufw allow 443/tcp   # HTTPS
sudo ufw enable
```

### 12. Setup Log Rotation

```bash
sudo nano /etc/logrotate.d/pricing-system
```

```
/opt/pricing_system/logs/*.log {
    daily
    rotate 7
    compress
    delaycompress
    notifempty
    create 0644 pricing pricing
    sharedscripts
}
```

### 13. Monitoring

**View logs:**
```bash
# Worker logs
sudo journalctl -u pricing-worker -f

# Beat logs
sudo journalctl -u pricing-beat -f

# Application logs
tail -f /opt/pricing_system/logs/pricing.log
```

**Access Flower:**
```
http://your-server-ip:5555
```

### 14. Backup Setup

**Database backup script:**
```bash
nano /opt/pricing_system/backup.sh
```

```bash
#!/bin/bash
DATE=$(date +%Y%m%d_%H%M%S)
pg_dump -h localhost -U pricing_user pricing_system > /opt/pricing_system/backups/db_$DATE.sql
find /opt/pricing_system/backups -name "db_*.sql" -mtime +7 -delete
```

```bash
chmod +x /opt/pricing_system/backup.sh

# Add to crontab
crontab -e
# Add: 0 2 * * * /opt/pricing_system/backup.sh
```

### 15. SSL Certificate (Production)

```bash
sudo apt install certbot python3-certbot-nginx -y
sudo certbot --nginx -d flower.yourdomain.com
```

## Managed PostgreSQL Setup

If using DigitalOcean Managed PostgreSQL ($15/month):

1. Create database cluster in DigitalOcean dashboard
2. Update `.env`:
```
DB_HOST=your-db-cluster.db.ondigitalocean.com
DB_PORT=25060
DB_NAME=defaultdb
DB_USER=doadmin
DB_PASSWORD=your_password
```

3. Download CA certificate and add to connection string

## Monitoring Checklist

- [ ] Celery worker running
- [ ] Celery beat running
- [ ] Flower accessible
- [ ] PostgreSQL connected
- [ ] Redis connected
- [ ] Scrapers running on schedule
- [ ] Price updates working
- [ ] Alerts configured
- [ ] Backups running

## Troubleshooting

**Worker not starting:**
```bash
# Check logs
sudo journalctl -u pricing-worker -n 50

# Test manually
source venv/bin/activate
celery -A tasks worker --loglevel=debug
```

**Database connection issues:**
```bash
# Test connection
psql -h localhost -U pricing_user -d pricing_system

# Check PostgreSQL logs
sudo tail -f /var/log/postgresql/postgresql-14-main.log
```

**Scraping failures:**
```bash
# Check if Playwright installed
python -c "from playwright.sync_api import sync_playwright; print('OK')"

# Test scraper manually
python main.py scrape --marketplace daraz
```

## Cost Breakdown

**Monthly Costs:**
- Droplet (4GB): $24
- Managed PostgreSQL (optional): $15
- ScraperAPI: $50-100
- Nginx/SSL: Free

**Total: $74-139/month** (with managed DB)
**Total: $59-124/month** (self-hosted DB)

## Performance Tuning

**PostgreSQL:**
```sql
-- Increase connection pool
ALTER SYSTEM SET max_connections = 100;

-- Optimize for analytics
ALTER SYSTEM SET shared_buffers = '1GB';
ALTER SYSTEM SET effective_cache_size = '3GB';

SELECT pg_reload_conf();
```

**Celery:**
```bash
# Increase concurrency
celery -A tasks worker --concurrency=4
```

## Security Hardening

1. **Disable root login:**
```bash
sudo nano /etc/ssh/sshd_config
# Set: PermitRootLogin no
sudo systemctl restart sshd
```

2. **Setup fail2ban:**
```bash
sudo apt install fail2ban -y
```

3. **Encrypt sensitive data in .env**
4. **Use SSH keys instead of passwords**
5. **Regular security updates:**
```bash
sudo apt update && sudo apt upgrade -y
```
