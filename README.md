# E-Commerce Dynamic Pricing System

Automated competitive pricing intelligence and dynamic price optimization for e-commerce marketplaces (Daraz, Amazon, Shopify, WooCommerce).

## Features

- **Multi-Marketplace Scraping**: Daraz and Amazon competitor price monitoring
- **AI-Powered Pricing**: Dynamic pricing algorithm considering cost, competition, and demand
- **Store Integration**: Direct price updates to Shopify and WooCommerce
- **Smart Alerts**: Email, Slack, and Telegram notifications for pricing anomalies
- **Comprehensive Reports**: Daily analytics with visualizations
- **Automated Scheduling**: Celery-based task automation

## System Architecture

```
┌─────────────────┐
│   Web Scrapers  │ (Daraz, Amazon)
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│   PostgreSQL    │ (Price History, Analytics)
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│ Pricing Engine  │ (Algorithm, Rules)
└────────┬────────┘
         │
         ▼
┌─────────────────┐
│  E-Commerce API │ (Shopify, WooCommerce)
└─────────────────┘
```

## Installation

### Prerequisites

- Python 3.9+
- PostgreSQL 14+
- Redis 6+
- Node.js (optional, for proxy services)

### Quick Start

1. **Clone repository**
```bash
git clone https://github.com/umair801/eCommerce_pricing_system.git
cd ecommerce_pricing_system
```

2. **Create virtual environment**
```bash
python -m venv venv
source venv/bin/activate  # Linux/Mac
# venv\Scripts\activate  # Windows
```

3. **Install dependencies**
```bash
pip install -r requirements.txt
playwright install chromium
```

4. **Configure environment**
```bash
cp .env.example .env
# Edit .env with your credentials
```

5. **Initialize database**
```bash
psql -U postgres -c "CREATE DATABASE pricing_system"
python main.py init-db
```

6. **Sync products from your store**
```bash
python main.py sync-products
```

## Configuration

### Environment Variables (.env)

**Required:**
- `DB_*`: PostgreSQL connection details
- `SHOPIFY_*` or `WOOCOMMERCE_*`: Store API credentials
- `EMAIL_*`: SMTP settings for alerts

**Optional:**
- `SCRAPERAPI_KEY`: Proxy service for scraping
- `SLACK_WEBHOOK_URL`: Slack notifications
- `TELEGRAM_BOT_TOKEN`: Telegram alerts

### Pricing Rules

Edit in `.env`:
```
MIN_MARGIN_PERCENT=15.0          # Minimum profit margin
MAX_DISCOUNT_PERCENT=30.0        # Maximum discount allowed
COMPETITIVE_THRESHOLD=0.95       # Price floor vs competitors
PRICE_CHANGE_LIMIT=10.0          # Max daily price change %
```

## Usage

### Command Line Interface

**Calculate prices (dry run):**
```bash
python main.py calculate-prices
```

**Calculate and apply prices:**
```bash
python main.py calculate-prices --apply
```

**Run scrapers:**
```bash
python main.py scrape --marketplace daraz
python main.py scrape --marketplace amazon
python main.py scrape --marketplace all
```

**Generate daily report:**
```bash
python main.py report
```

**Manual price update:**
```bash
python main.py update-price --product-id PROD001 --new-price 2999
```

### Automated Scheduling

**Start Celery worker:**
```bash
python main.py worker
```

**Start Celery beat (scheduler):**
```bash
python main.py beat
```

**Monitor with Flower:**
```bash
python main.py flower
# Open http://localhost:5555
```

### Default Schedule

- **Scraping**: Every 4-6 hours
- **Price Updates**: Daily at 2:00 AM
- **Reports**: Daily at 8:00 AM
- **Alerts**: Every hour
- **Inventory Sync**: Every 2 hours

## Pricing Algorithm

The system uses a **multi-factor weighted decision algorithm**:

### 1. Cost-Based Pricing
```
min_price = unit_cost × (1 + min_margin_percent / 100)
```

### 2. Competitive Pricing
```
target_price = median_competitor_price × 0.97
```

### 3. Demand-Based Pricing
```
Based on price elasticity:
- Inelastic (|E| < 1): Can increase price
- Elastic (|E| > 1): Reduce price cautiously
```

### 4. Weighted Decision
```
final_price = (cost_price × w1) + (comp_price × w2) + (demand_price × w3)

Weights adjusted by:
- Stock level (low stock = higher margin weight)
- Data confidence
- Business constraints
```

### 5. Constraints Applied
- Maximum daily change limit
- Price floor/ceiling
- Minimum margin requirement

## API Integration

### Shopify

```python
from integrations.shopify_integration import get_shopify_client

shopify = get_shopify_client()
shopify.update_product_price('PROD001', 2999.00)
```

### WooCommerce

```python
from integrations.woocommerce_integration import get_woocommerce_client

woo = get_woocommerce_client()
woo.update_product_price(123, 2999.00)
```

## Database Schema

Key tables:
- `product_pricing`: Your product catalog
- `competitor_prices`: Scraped competitor data
- `price_changes`: Historical pricing decisions
- `sales_history`: Sales data for demand analysis
- `alert_history`: System alerts log

## Monitoring & Alerts

### Alert Types

1. **Aggressive Undercut**: Competitor >15% below your price
2. **Price War**: >3 competitor changes in 24h
3. **Low Margin**: Margin <10%
4. **Low Stock**: <5 units remaining
5. **Large Price Change**: Recommended change >20%

### Alert Channels

- **Email**: SMTP configuration
- **Slack**: Webhook integration
- **Telegram**: Bot API

## Performance Metrics

Target KPIs:
- **Revenue Increase**: 10-15%
- **Margin Maintenance**: ≥15%
- **Competitive Win Rate**: ≥60%
- **System Uptime**: 99%+
- **Data Accuracy**: 95%+

## Deployment

### Local Development
```bash
python main.py worker &
python main.py beat &
```

### Production (DigitalOcean/VPS)

1. **Install system dependencies:**
```bash
sudo apt update
sudo apt install postgresql-14 redis-server python3.9 python3-pip
```

2. **Setup systemd services:**

Create `/etc/systemd/system/pricing-worker.service`:
```ini
[Unit]
Description=Pricing System Worker
After=network.target

[Service]
Type=simple
User=pricing
WorkingDirectory=/opt/pricing_system
ExecStart=/opt/pricing_system/venv/bin/celery -A tasks worker
Restart=always

[Install]
WantedBy=multi-user.target
```

Create `/etc/systemd/system/pricing-beat.service`:
```ini
[Unit]
Description=Pricing System Beat Scheduler
After=network.target

[Service]
Type=simple
User=pricing
WorkingDirectory=/opt/pricing_system
ExecStart=/opt/pricing_system/venv/bin/celery -A tasks beat
Restart=always

[Install]
WantedBy=multi-user.target
```

3. **Enable and start:**
```bash
sudo systemctl enable pricing-worker pricing-beat
sudo systemctl start pricing-worker pricing-beat
```

### Docker Deployment

```bash
docker-compose up -d
```

## Troubleshooting

### Scraping Issues

**Problem**: Scrapers failing with 403 errors
**Solution**: Enable proxy service (ScraperAPI) in `.env`

**Problem**: No competitor data found
**Solution**: Check product matching logic in `scrapers/base_scraper.py`

### Database Issues

**Problem**: Connection refused
**Solution**: Check PostgreSQL service and credentials in `.env`

**Problem**: Materialized view not updating
**Solution**: Run `python main.py` to refresh manually

### Integration Issues

**Problem**: Shopify/WooCommerce updates failing
**Solution**: Verify API credentials and permissions

## Cost Estimation

**Monthly Infrastructure:**
- DigitalOcean Droplet (4GB): $24
- PostgreSQL Managed: $15
- ScraperAPI (proxy): $50-100
- Redis Cloud: Free

**Total: ~$90-140/month**

## Development

### Project Structure

```
ecommerce_pricing_system/
├── config/              # Configuration management
├── database/            # Database schema and utilities
├── scrapers/            # Web scrapers (Daraz, Amazon)
├── pricing_engine/      # Pricing algorithm
├── integrations/        # E-commerce APIs
├── monitoring/          # Alerts and reports
├── tasks.py             # Celery tasks
├── main.py              # CLI interface
└── requirements.txt     # Dependencies
```

### Running Tests

```bash
pytest tests/
```

### Adding New Marketplace Scraper

1. Create `scrapers/marketplace_scraper.py`
2. Extend `BaseMarketplaceScraper`
3. Implement `parse_product()` and `get_product_urls()`
4. Add to `tasks.py`

## Support

For issues or questions:
1. Check logs: `tail -f logs/pricing_system.log`
2. Monitor Celery: `http://localhost:5555` (Flower)
3. Check database: `psql pricing_system`

## License

Proprietary - All rights reserved

## Version

v1.0.0 - Production Ready
