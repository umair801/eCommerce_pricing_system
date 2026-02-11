"""
Main CLI interface for pricing system
"""
import click
import logging
from datetime import datetime
from database.db_utils import Database
from config.settings import settings

# Configure logging
logging.basicConfig(
    level=getattr(logging, settings.system.log_level),
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


@click.group()
def cli():
    """E-Commerce Dynamic Pricing System CLI"""
    pass


@cli.command()
@click.option('--marketplace', type=click.Choice(['daraz', 'amazon', 'all']), default='all')
def scrape(marketplace):
    """Run scrapers to collect competitor prices"""
    click.echo(f"Starting {marketplace} scraper...")
    
    if marketplace in ['daraz', 'all']:
        from tasks import scrape_daraz
        result = scrape_daraz.delay()
        click.echo(f"Daraz scraping task queued: {result.id}")
    
    if marketplace in ['amazon', 'all']:
        from tasks import scrape_amazon
        result = scrape_amazon.delay()
        click.echo(f"Amazon scraping task queued: {result.id}")


@cli.command()
@click.option('--product-id', help='Specific product ID to update')
@click.option('--apply/--no-apply', default=False, help='Actually apply price changes')
def calculate_prices(product_id, apply):
    """Calculate optimal prices for products"""
    from pricing_engine.algorithm import DynamicPricingEngine
    from database.db_utils import execute_query
    
    engine = DynamicPricingEngine()
    
    if product_id:
        products = [{'product_id': product_id}]
    else:
        products = execute_query("SELECT product_id FROM product_pricing WHERE active = true")
    
    click.echo(f"Calculating prices for {len(products)} products...")
    
    for product in products:
        pid = product['product_id']
        
        try:
            result = engine.calculate_optimal_price(pid)
            
            click.echo(f"\n{result['product_name']} ({pid})")
            click.echo(f"  Current: Rs.{result['current_price']}")
            click.echo(f"  Recommended: Rs.{result['recommended_price']} ({result['price_change_percent']:+.1f}%)")
            click.echo(f"  Confidence: {result['confidence_score']}")
            click.echo(f"  Reason: {result['rationale']}")
            
            if apply and result['should_update']:
                success = engine.apply_price_change(pid)
                if success:
                    click.echo(f"  ✓ Price updated!")
                else:
                    click.echo(f"  ✗ Update failed")
                    
        except Exception as e:
            click.echo(f"  ✗ Error: {e}")


@cli.command()
def report():
    """Generate daily pricing report"""
    from monitoring.reports import generate_and_save_report
    
    click.echo("Generating daily report...")
    
    try:
        report_data = generate_and_save_report()
        
        click.echo(f"\n=== Pricing Report for {report_data['date']} ===")
        click.echo(f"\nSummary:")
        click.echo(f"  Active Products: {report_data['summary']['total_active_products']}")
        click.echo(f"  Average Margin: {report_data['summary']['average_margin_percent']}%")
        click.echo(f"  Updated Today: {report_data['summary']['products_updated_today']}")
        
        click.echo(f"\nCompetitive Position:")
        comp = report_data['competitive_position']
        click.echo(f"  Winning: {comp['winning_percent']}%")
        click.echo(f"  Competitive: {comp['competitive_percent']}%")
        click.echo(f"  Losing: {comp['losing_percent']}%")
        
        click.echo(f"\nRevenue Impact:")
        rev = report_data['revenue_impact']
        click.echo(f"  Daily: Rs.{rev['daily_revenue_impact']}")
        click.echo(f"  Monthly Projection: Rs.{rev['monthly_projection']}")
        
        click.echo(f"\nChart saved: {report_data['chart_path']}")
        
    except Exception as e:
        click.echo(f"Error generating report: {e}")


@cli.command()
def check_alerts():
    """Check for pricing alerts"""
    from tasks import check_all_alerts
    
    click.echo("Checking pricing alerts...")
    result = check_all_alerts()
    click.echo(f"Alert check completed: {result}")


@cli.command()
@click.option('--product-id', required=True)
@click.option('--new-price', type=float, required=True)
@click.option('--marketplace', type=click.Choice(['shopify', 'woocommerce']), default='shopify')
def update_price(product_id, new_price, marketplace):
    """Manually update product price"""
    click.echo(f"Updating {product_id} to Rs.{new_price} on {marketplace}...")
    
    try:
        if marketplace == 'shopify':
            from integrations.shopify_integration import get_shopify_client
            client = get_shopify_client()
        else:
            from integrations.woocommerce_integration import get_woocommerce_client
            client = get_woocommerce_client()
        
        success = client.update_product_price(product_id, new_price)
        
        if success:
            click.echo("✓ Price updated successfully!")
        else:
            click.echo("✗ Update failed")
            
    except Exception as e:
        click.echo(f"Error: {e}")


@cli.command()
def init_db():
    """Initialize database schema"""
    import subprocess
    
    click.echo("Initializing database...")
    
    try:
        # Run schema.sql
        result = subprocess.run([
            'psql',
            '-h', settings.database.host,
            '-U', settings.database.user,
            '-d', settings.database.name,
            '-f', 'database/schema.sql'
        ], capture_output=True, text=True)
        
        if result.returncode == 0:
            click.echo("✓ Database initialized successfully!")
        else:
            click.echo(f"✗ Error: {result.stderr}")
            
    except Exception as e:
        click.echo(f"Error: {e}")


@cli.command()
def sync_products():
    """Sync products from Shopify/WooCommerce to database"""
    from integrations.shopify_integration import get_shopify_client
    from database.db_utils import execute_query
    
    click.echo("Syncing products from Shopify...")
    
    try:
        shopify = get_shopify_client()
        products = shopify.get_all_products()
        
        click.echo(f"Found {len(products)} products")
        
        for product in products:
            # Insert or update
            query = """
                INSERT INTO product_pricing 
                (product_id, product_name, sku, current_price, unit_cost, stock_level, marketplace)
                VALUES (%s, %s, %s, %s, %s, %s, 'shopify')
                ON CONFLICT (product_id) 
                DO UPDATE SET 
                    product_name = EXCLUDED.product_name,
                    current_price = EXCLUDED.current_price,
                    stock_level = EXCLUDED.stock_level
            """
            
            # Default unit cost to 60% of price if unknown
            unit_cost = product['price'] * 0.6
            
            execute_query(query, (
                product['product_id'],
                product['title'],
                product['sku'],
                product['price'],
                unit_cost,
                product['inventory']
            ), fetch=False)
        
        click.echo(f"✓ Synced {len(products)} products")
        
    except Exception as e:
        click.echo(f"Error: {e}")


@cli.command()
def worker():
    """Start Celery worker"""
    import subprocess
    
    click.echo("Starting Celery worker...")
    subprocess.run(['celery', '-A', 'tasks', 'worker', '--loglevel=info'])


@cli.command()
def beat():
    """Start Celery beat scheduler"""
    import subprocess
    
    click.echo("Starting Celery beat scheduler...")
    subprocess.run(['celery', '-A', 'tasks', 'beat', '--loglevel=info'])


@cli.command()
def flower():
    """Start Flower monitoring"""
    import subprocess
    
    click.echo("Starting Flower monitoring on http://localhost:5555")
    subprocess.run(['celery', '-A', 'tasks', 'flower'])


if __name__ == '__main__':
    cli()
