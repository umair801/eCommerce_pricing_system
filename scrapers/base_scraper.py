"""
Base scraper class with common functionality
"""
import scrapy
from abc import ABC, abstractmethod
from datetime import datetime
import time
import logging
from database.db_utils import save_competitor_price, log_scraping_run

logger = logging.getLogger(__name__)


class BaseMarketplaceScraper(scrapy.Spider, ABC):
    """Abstract base class for marketplace scrapers"""
    
    def __init__(self, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.start_time = None
        self.products_scraped = 0
        self.products_failed = 0
        self.errors = []
    
    @abstractmethod
    def parse_product(self, response):
        """Must be implemented by child classes"""
        pass
    
    def start_requests(self):
        """Initialize scraping session"""
        self.start_time = datetime.now()
        logger.info(f"{self.name} scraper started at {self.start_time}")
        
        for url in self.get_product_urls():
            yield scrapy.Request(
                url=url,
                callback=self.parse_product,
                errback=self.handle_error,
                meta={'product_url': url}
            )
    
    @abstractmethod
    def get_product_urls(self):
        """Return list of URLs to scrape"""
        pass
    
    def extract_price(self, price_text):
        """Clean and convert price string to float"""
        if not price_text:
            return None
        
        try:
            # Remove currency symbols and commas
            clean_price = price_text.replace('Rs.', '').replace('$', '').replace(',', '').strip()
            return float(clean_price)
        except (ValueError, AttributeError):
            return None
    
    def save_to_database(self, data):
        """Save scraped data to database"""
        try:
            save_competitor_price(data)
            self.products_scraped += 1
            logger.debug(f"Saved: {data.get('product_id')}")
        except Exception as e:
            self.products_failed += 1
            self.errors.append(str(e))
            logger.error(f"Failed to save data: {e}")
    
    def handle_error(self, failure):
        """Handle request failures"""
        self.products_failed += 1
        url = failure.request.meta.get('product_url', 'Unknown')
        error_msg = str(failure.value)
        self.errors.append(f"{url}: {error_msg}")
        logger.error(f"Scraping failed for {url}: {error_msg}")
    
    def closed(self, reason):
        """Log completion stats"""
        end_time = datetime.now()
        duration = (end_time - self.start_time).total_seconds()
        
        status = 'success' if self.products_failed == 0 else 'partial' if self.products_scraped > 0 else 'failed'
        
        log_scraping_run(
            scraper_name=self.name,
            marketplace=getattr(self, 'marketplace', 'unknown'),
            status=status,
            products_scraped=self.products_scraped,
            products_failed=self.products_failed,
            duration_seconds=int(duration),
            error_message='; '.join(self.errors[:5]) if self.errors else None,
            started_at=self.start_time,
            completed_at=end_time
        )
        
        logger.info(f"""
        {self.name} Scraper Completed
        --------------------------------
        Status: {status}
        Products Scraped: {self.products_scraped}
        Products Failed: {self.products_failed}
        Duration: {duration:.2f} seconds
        Reason: {reason}
        """)


class ProductMatcher:
    """Match scraped products to our catalog"""
    
    @staticmethod
    def match_by_sku(sku):
        """Match product by SKU"""
        from database.db_utils import execute_query
        query = "SELECT product_id FROM product_pricing WHERE sku = %s"
        result = execute_query(query, (sku,))
        return result[0]['product_id'] if result else None
    
    @staticmethod
    def match_by_name_similarity(product_name, threshold=0.8):
        """Match product by name using fuzzy matching"""
        from database.db_utils import execute_query
        from difflib import SequenceMatcher
        
        query = "SELECT product_id, product_name FROM product_pricing WHERE active = true"
        products = execute_query(query)
        
        best_match = None
        best_score = 0
        
        for product in products:
            similarity = SequenceMatcher(None, product_name.lower(), product['product_name'].lower()).ratio()
            if similarity > best_score and similarity >= threshold:
                best_score = similarity
                best_match = product['product_id']
        
        return best_match
    
    @staticmethod
    def match_product(product_name, sku=None):
        """Try to match product using multiple strategies"""
        # First try SKU if available
        if sku:
            match = ProductMatcher.match_by_sku(sku)
            if match:
                return match
        
        # Fall back to name matching
        return ProductMatcher.match_by_name_similarity(product_name)
