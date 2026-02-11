"""
Database connection and utility functions
"""
import psycopg2
from psycopg2.extras import RealDictCursor
from psycopg2.pool import ThreadedConnectionPool
from contextlib import contextmanager
from config.settings import settings
import logging

logger = logging.getLogger(__name__)


class Database:
    """Database connection manager with connection pooling"""
    
    _pool = None
    
    @classmethod
    def initialize(cls, minconn=1, maxconn=10):
        """Initialize connection pool"""
        if cls._pool is None:
            try:
                cls._pool = ThreadedConnectionPool(
                    minconn=minconn,
                    maxconn=maxconn,
                    host=settings.database.host,
                    port=settings.database.port,
                    database=settings.database.name,
                    user=settings.database.user,
                    password=settings.database.password
                )
                logger.info("Database connection pool initialized")
            except Exception as e:
                logger.error(f"Failed to initialize database pool: {e}")
                raise
    
    @classmethod
    @contextmanager
    def get_connection(cls):
        """Get connection from pool"""
        if cls._pool is None:
            cls.initialize()
        
        conn = cls._pool.getconn()
        try:
            yield conn
        finally:
            cls._pool.putconn(conn)
    
    @classmethod
    @contextmanager
    def get_cursor(cls, cursor_factory=RealDictCursor):
        """Get cursor with automatic connection management"""
        with cls.get_connection() as conn:
            cursor = conn.cursor(cursor_factory=cursor_factory)
            try:
                yield cursor
                conn.commit()
            except Exception as e:
                conn.rollback()
                logger.error(f"Database error: {e}")
                raise
            finally:
                cursor.close()
    
    @classmethod
    def close_all(cls):
        """Close all connections in pool"""
        if cls._pool:
            cls._pool.closeall()
            logger.info("Database connection pool closed")


def execute_query(query, params=None, fetch=True):
    """Execute a query and optionally fetch results"""
    with Database.get_cursor() as cursor:
        cursor.execute(query, params)
        if fetch:
            return cursor.fetchall()
        return cursor.rowcount


def execute_many(query, data):
    """Execute batch insert/update"""
    with Database.get_cursor() as cursor:
        cursor.executemany(query, data)
        return cursor.rowcount


def get_product_data(product_id):
    """Fetch product data"""
    query = """
        SELECT * FROM product_pricing 
        WHERE product_id = %s AND active = true
    """
    result = execute_query(query, (product_id,))
    return result[0] if result else None


def get_competitor_prices(product_id, hours=24):
    """Get recent competitor prices"""
    query = """
        SELECT price, marketplace, competitor_name, scraped_at
        FROM competitor_prices
        WHERE matched_product_id = %s
        AND scraped_at > NOW() - INTERVAL '%s hours'
        ORDER BY price ASC
    """
    return execute_query(query, (product_id, hours))


def save_competitor_price(data):
    """Save scraped competitor price"""
    query = """
        INSERT INTO competitor_prices 
        (product_id, matched_product_id, marketplace, competitor_name, 
         competitor_url, price, original_price, discount_percent, 
         stock_status, rating, reviews_count, seller_name)
        VALUES (%(product_id)s, %(matched_product_id)s, %(marketplace)s, 
                %(competitor_name)s, %(competitor_url)s, %(price)s, 
                %(original_price)s, %(discount_percent)s, %(stock_status)s, 
                %(rating)s, %(reviews_count)s, %(seller_name)s)
    """
    return execute_query(query, data, fetch=False)


def save_price_change(data):
    """Record price change"""
    query = """
        INSERT INTO price_changes 
        (product_id, old_price, new_price, reason, cost_based_price, 
         competitive_price, demand_based_price, confidence_score, applied)
        VALUES (%(product_id)s, %(old_price)s, %(new_price)s, %(reason)s, 
                %(cost_based_price)s, %(competitive_price)s, 
                %(demand_based_price)s, %(confidence_score)s, %(applied)s)
    """
    return execute_query(query, data, fetch=False)


def update_product_price(product_id, new_price):
    """Update product price"""
    query = """
        UPDATE product_pricing 
        SET current_price = %s, last_updated = NOW()
        WHERE product_id = %s
    """
    return execute_query(query, (new_price, product_id), fetch=False)


def get_sales_history(product_id, days=30):
    """Get sales history for demand analysis"""
    query = """
        SELECT sale_date, price, quantity_sold, revenue
        FROM sales_history
        WHERE product_id = %s
        AND sale_date > CURRENT_DATE - INTERVAL '%s days'
        ORDER BY sale_date ASC
    """
    return execute_query(query, (product_id, days))


def log_scraping_run(scraper_name, marketplace, status, **kwargs):
    """Log scraper execution"""
    query = """
        INSERT INTO scraping_logs 
        (scraper_name, marketplace, products_scraped, products_failed, 
         duration_seconds, status, error_message, started_at, completed_at)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s)
    """
    params = (
        scraper_name,
        marketplace,
        kwargs.get('products_scraped', 0),
        kwargs.get('products_failed', 0),
        kwargs.get('duration_seconds'),
        status,
        kwargs.get('error_message'),
        kwargs.get('started_at'),
        kwargs.get('completed_at')
    )
    return execute_query(query, params, fetch=False)


def save_alert(product_id, alert_type, severity, message, details=None):
    """Save alert to history"""
    query = """
        INSERT INTO alert_history 
        (product_id, alert_type, severity, message, details)
        VALUES (%s, %s, %s, %s, %s)
    """
    return execute_query(query, (product_id, alert_type, severity, message, details), fetch=False)


# Initialize database on module import
Database.initialize()
