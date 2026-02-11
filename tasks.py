"""
Celery tasks for automated pricing system
"""
from celery import Celery
from celery.schedules import crontab
from config.settings import settings
import logging

logger = logging.getLogger(__name__)

# Initialize Celery
app = Celery(
    'pricing_system',
    broker=settings.redis.connection_string,
    backend=settings.redis.connection_string
)

# Celery configuration
app.conf.update(
    task_serializer='json',
    accept_content=['json'],
    result_serializer='json',
    timezone='UTC',
    enable_utc=True,
)

# Beat schedule for periodic tasks
app.conf.beat_schedule = {
    # Scrape Daraz every 4 hours
    'scrape-daraz-prices': {
        'task': 'tasks.scrape_daraz',
        'schedule': crontab(minute=0, hour='*/4'),
    },
    
    # Scrape Amazon every 6 hours
    'scrape-amazon-prices': {
        'task': 'tasks.scrape_amazon',
        'schedule': crontab(minute=30, hour='*/6'),
    },
    
    # Calculate and update prices daily at 2 AM
    'update-all-prices': {
        'task': 'tasks.update_all_prices',
        'schedule': crontab(hour=2, minute=0),
    },
    
    # Generate daily report at 8 AM
    'generate-daily-report': {
        'task': 'tasks.generate_daily_report',
        'schedule': crontab(hour=8, minute=0),
    },
    
    # Check for alerts every hour
    'check-pricing-alerts': {
        'task': 'tasks.check_all_alerts',
        'schedule': crontab(minute=0),
    },
    
    # Sync inventory levels every 2 hours
    'sync-inventory': {
        'task': 'tasks.sync_inventory_levels',
        'schedule': crontab(minute=15, hour='*/2'),
    },
    
    # Refresh materialized view every hour
    'refresh-competitive-analysis': {
        'task': 'tasks.refresh_competitive_view',
        'schedule': crontab(minute=30),
    },
}


@app.task(name='tasks.scrape_daraz')
def scrape_daraz():
    """Scrape Daraz marketplace"""
    from scrapy.crawler import CrawlerProcess
    from scrapy.utils.project import get_project_settings
    from scrapers.daraz_scraper import DarazScraper
    
    logger.info("Starting Daraz scraping task")
    
    try:
        # Get product URLs from database
        from database.db_utils import execute_query
        query = "SELECT daraz_url FROM competitor_tracking WHERE active = true AND marketplace = 'daraz'"
        urls = [row['daraz_url'] for row in execute_query(query)]
        
        if not urls:
            logger.warning("No Daraz URLs configured")
            return {'status': 'skipped', 'reason': 'no_urls'}
        
        # Run scraper
        process = CrawlerProcess(get_project_settings())
        process.crawl(DarazScraper, product_urls=urls)
        process.start()
        
        return {'status': 'completed', 'urls_scraped': len(urls)}
        
    except Exception as e:
        logger.error(f"Daraz scraping failed: {e}")
        return {'status': 'failed', 'error': str(e)}


@app.task(name='tasks.scrape_amazon')
def scrape_amazon():
    """Scrape Amazon marketplace"""
    import asyncio
    from scrapers.amazon_scraper import run_amazon_scraper
    
    logger.info("Starting Amazon scraping task")
    
    try:
        # Get Amazon URLs
        from database.db_utils import execute_query
        query = "SELECT amazon_url FROM competitor_tracking WHERE active = true AND marketplace = 'amazon'"
        urls = [row['amazon_url'] for row in execute_query(query)]
        
        if not urls:
            logger.warning("No Amazon URLs configured")
            return {'status': 'skipped', 'reason': 'no_urls'}
        
        # Run async scraper
        results = asyncio.run(run_amazon_scraper(urls))
        
        return {'status': 'completed', 'urls_scraped': len(urls)}
        
    except Exception as e:
        logger.error(f"Amazon scraping failed: {e}")
        return {'status': 'failed', 'error': str(e)}


@app.task(name='tasks.update_all_prices')
def update_all_prices():
    """Calculate and apply price updates for all products"""
    from pricing_engine.algorithm import DynamicPricingEngine
    from database.db_utils import execute_query
    from integrations.shopify_integration import get_shopify_client
    
    logger.info("Starting price update task")
    
    try:
        # Get all active products
        query = "SELECT product_id FROM product_pricing WHERE active = true"
        products = execute_query(query)
        
        engine = DynamicPricingEngine()
        shopify = get_shopify_client()
        
        results = {
            'total': len(products),
            'updated': 0,
            'skipped': 0,
            'failed': 0
        }
        
        for product in products:
            product_id = product['product_id']
            
            try:
                # Calculate optimal price
                recommendation = engine.calculate_optimal_price(product_id)
                
                # Apply if change is significant
                if recommendation['should_update']:
                    success = shopify.update_product_price(
                        product_id,
                        recommendation['recommended_price']
                    )
                    
                    if success:
                        results['updated'] += 1
                        logger.info(f"Updated {product_id}: {recommendation['recommended_price']}")
                    else:
                        results['failed'] += 1
                else:
                    results['skipped'] += 1
                    
            except Exception as e:
                logger.error(f"Failed to update {product_id}: {e}")
                results['failed'] += 1
        
        logger.info(f"Price update completed: {results}")
        return results
        
    except Exception as e:
        logger.error(f"Price update task failed: {e}")
        return {'status': 'failed', 'error': str(e)}


@app.task(name='tasks.generate_daily_report')
def generate_daily_report():
    """Generate and send daily pricing report"""
    from monitoring.reports import generate_and_save_report
    
    logger.info("Generating daily pricing report")
    
    try:
        report = generate_and_save_report()
        
        # Send report via email
        from monitoring.alerts import get_alert_system
        alert_system = get_alert_system()
        
        subject = f"Daily Pricing Report - {report['date']}"
        message = f"""
Daily Pricing System Report

Products Updated: {report['summary']['products_updated_today']}
Average Margin: {report['summary']['average_margin_percent']}%
Competitive Win Rate: {report['competitive_position']['winning_percent']}%
Revenue Impact: Rs.{report['revenue_impact']['daily_revenue_impact']}

See attached chart for details.
        """
        
        alert_system.send_email_alert(subject, message)
        
        return {'status': 'completed', 'date': report['date']}
        
    except Exception as e:
        logger.error(f"Report generation failed: {e}")
        return {'status': 'failed', 'error': str(e)}


@app.task(name='tasks.check_all_alerts')
def check_all_alerts():
    """Check for pricing alerts across all products"""
    from database.db_utils import execute_query
    from monitoring.alerts import get_alert_system
    
    logger.info("Checking pricing alerts")
    
    try:
        # Get products with recent competitor data
        query = """
            SELECT DISTINCT
                pp.product_id,
                pp.product_name,
                pp.current_price,
                pp.stock_level,
                pp.unit_cost,
                pca.competitor_min,
                pca.margin_percent
            FROM product_pricing pp
            LEFT JOIN product_competitive_analysis pca ON pp.product_id = pca.product_id
            WHERE pp.active = true
        """
        
        products = execute_query(query)
        alert_system = get_alert_system()
        alerts_triggered = 0
        
        for product in products:
            pricing_data = {
                'product_name': product['product_name'],
                'current_price': float(product['current_price']),
                'competitor_min_price': float(product['competitor_min']) if product.get('competitor_min') else None,
                'margin_percent': float(product['margin_percent']) if product.get('margin_percent') else None,
                'stock_level': product['stock_level']
            }
            
            alert_system.check_pricing_alerts(product['product_id'], pricing_data)
            alerts_triggered += 1
        
        return {'status': 'completed', 'products_checked': len(products)}
        
    except Exception as e:
        logger.error(f"Alert checking failed: {e}")
        return {'status': 'failed', 'error': str(e)}


@app.task(name='tasks.sync_inventory_levels')
def sync_inventory_levels():
    """Sync inventory from Shopify/WooCommerce"""
    from database.db_utils import execute_query, update_product_price
    from integrations.shopify_integration import get_shopify_client
    
    logger.info("Syncing inventory levels")
    
    try:
        shopify = get_shopify_client()
        
        query = "SELECT product_id FROM product_pricing WHERE active = true AND marketplace = 'shopify'"
        products = execute_query(query)
        
        synced = 0
        for product in products:
            inventory = shopify.sync_inventory(product['product_id'])
            if inventory is not None:
                update_query = "UPDATE product_pricing SET stock_level = %s WHERE product_id = %s"
                execute_query(update_query, (inventory, product['product_id']), fetch=False)
                synced += 1
        
        return {'status': 'completed', 'products_synced': synced}
        
    except Exception as e:
        logger.error(f"Inventory sync failed: {e}")
        return {'status': 'failed', 'error': str(e)}


@app.task(name='tasks.refresh_competitive_view')
def refresh_competitive_view():
    """Refresh materialized view for competitive analysis"""
    from database.db_utils import execute_query
    
    logger.info("Refreshing competitive analysis view")
    
    try:
        execute_query("REFRESH MATERIALIZED VIEW product_competitive_analysis", fetch=False)
        return {'status': 'completed'}
        
    except Exception as e:
        logger.error(f"View refresh failed: {e}")
        return {'status': 'failed', 'error': str(e)}


if __name__ == '__main__':
    # Run worker: celery -A tasks worker --loglevel=info
    # Run beat: celery -A tasks beat --loglevel=info
    app.start()
