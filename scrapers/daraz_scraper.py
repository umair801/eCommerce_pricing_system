"""
Daraz marketplace scraper
"""
import scrapy
from scrapers.base_scraper import BaseMarketplaceScraper, ProductMatcher
from datetime import datetime
from config.settings import settings


class DarazScraper(BaseMarketplaceScraper):
    name = 'daraz_scraper'
    marketplace = 'daraz'
    
    custom_settings = {
        'CONCURRENT_REQUESTS': settings.scraping.max_concurrent_requests,
        'DOWNLOAD_DELAY': settings.scraping.download_delay,
        'RETRY_TIMES': settings.scraping.retry_times,
        'USER_AGENT': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
        'ROBOTSTXT_OBEY': False,
    }
    
    def __init__(self, product_urls=None, *args, **kwargs):
        super().__init__(*args, **kwargs)
        self.product_urls_list = product_urls or []
    
    def get_product_urls(self):
        """Get URLs from database or provided list"""
        if self.product_urls_list:
            return self.product_urls_list
        
        # Fetch from database (competitor_urls table would be needed)
        # For now, return empty list
        return []
    
    def parse_product(self, response):
        """Extract Daraz product data"""
        try:
            # Extract product information
            title = response.css('.pdp-mod-product-badge-title::text').get()
            
            if not title:
                self.logger.warning(f"No title found for {response.url}")
                return
            
            # Price extraction
            current_price = self.extract_daraz_price(response)
            original_price = self.extract_daraz_original_price(response)
            
            # Calculate discount
            discount_percent = None
            discount_text = response.css('.pdp-product-price__discount::text').get()
            if discount_text:
                discount_percent = float(discount_text.replace('-', '').replace('%', '').strip())
            
            # Stock and seller info
            stock_status = response.css('.delivery-option-item__text::text').get()
            seller_name = response.css('.seller-name__detail-name::text').get()
            
            # Rating and reviews
            rating_text = response.css('.score-average::text').get()
            rating = float(rating_text) if rating_text else None
            
            reviews_text = response.css('.count::text').get()
            reviews_count = None
            if reviews_text:
                reviews_count = int(reviews_text.replace('(', '').replace(')', '').strip())
            
            # Try to match to our product catalog
            matched_product_id = ProductMatcher.match_product(title)
            
            data = {
                'product_id': response.url.split('/')[-1].split('.')[0],  # Extract from URL
                'matched_product_id': matched_product_id,
                'marketplace': self.marketplace,
                'competitor_name': 'Daraz',
                'competitor_url': response.url,
                'price': current_price,
                'original_price': original_price,
                'discount_percent': discount_percent,
                'stock_status': stock_status,
                'rating': rating,
                'reviews_count': reviews_count,
                'seller_name': seller_name,
            }
            
            # Save to database
            if current_price and matched_product_id:
                self.save_to_database(data)
            else:
                self.logger.warning(f"Skipping product - Price: {current_price}, Match: {matched_product_id}")
            
            yield data
            
        except Exception as e:
            self.logger.error(f"Error parsing {response.url}: {e}")
            self.products_failed += 1
    
    def extract_daraz_price(self, response):
        """Handle Daraz's multiple price selectors"""
        selectors = [
            '.pdp-price::text',
            '.pdp-price_color_orange::text',
            '.pdp-product-price span::text'
        ]
        
        for selector in selectors:
            price_text = response.css(selector).get()
            if price_text:
                price = self.extract_price(price_text)
                if price:
                    return price
        
        return None
    
    def extract_daraz_original_price(self, response):
        """Extract original price before discount"""
        original_text = response.css('.pdp-price_type_deleted::text').get()
        if original_text:
            return self.extract_price(original_text)
        return None


# Scrapy settings for proxy usage
if settings.proxy.use_proxies and settings.proxy.scraperapi_url:
    DarazScraper.custom_settings['DOWNLOADER_MIDDLEWARES'] = {
        'scrapy.downloadermiddlewares.httpproxy.HttpProxyMiddleware': 110,
        'scrapy_rotating_proxies.middlewares.RotatingProxyMiddleware': 610,
        'scrapy_rotating_proxies.middlewares.BanDetectionMiddleware': 620,
    }
