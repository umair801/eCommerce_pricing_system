"""
Amazon marketplace scraper using Playwright
"""
import asyncio
from playwright.async_api import async_playwright
from datetime import datetime
import logging
from scrapers.base_scraper import ProductMatcher
from database.db_utils import save_competitor_price, log_scraping_run
from config.settings import settings

logger = logging.getLogger(__name__)


class AmazonScraper:
    """Amazon scraper using Playwright for JavaScript rendering"""
    
    def __init__(self):
        self.marketplace = 'amazon'
        self.products_scraped = 0
        self.products_failed = 0
        self.errors = []
        self.proxy_url = settings.proxy.scraperapi_url if settings.proxy.use_proxies else None
    
    async def scrape_product(self, url):
        """Scrape single Amazon product"""
        async with async_playwright() as p:
            browser_args = {
                'headless': True,
                'args': ['--no-sandbox', '--disable-dev-shm-usage']
            }
            
            if self.proxy_url:
                browser_args['proxy'] = {"server": self.proxy_url}
            
            browser = await p.chromium.launch(**browser_args)
            page = await browser.new_page()
            
            try:
                await page.goto(url, wait_until='networkidle', timeout=30000)
                
                # Wait for product title to load
                await page.wait_for_selector('#productTitle', timeout=10000)
                
                # Extract data
                title = await page.locator('#productTitle').inner_text()
                price = await self.extract_amazon_price(page)
                
                # Availability
                availability = 'In Stock'
                try:
                    avail_text = await page.locator('#availability span').inner_text()
                    availability = avail_text.strip()
                except:
                    pass
                
                # Seller info
                seller = 'Amazon'
                try:
                    seller_text = await page.locator('#sellerProfileTriggerId').inner_text()
                    seller = seller_text.strip()
                except:
                    pass
                
                # Rating
                rating = None
                try:
                    rating_text = await page.locator('span.a-icon-alt').first.inner_text()
                    rating = float(rating_text.split()[0])
                except:
                    pass
                
                # Reviews count
                reviews_count = None
                try:
                    reviews_text = await page.locator('#acrCustomerReviewText').inner_text()
                    reviews_count = int(reviews_text.split()[0].replace(',', ''))
                except:
                    pass
                
                # Prime eligible
                prime_eligible = await page.locator('.a-icon-prime').count() > 0
                
                # Match to our catalog
                matched_product_id = ProductMatcher.match_product(title)
                
                data = {
                    'product_id': self.extract_amazon_asin(url),
                    'matched_product_id': matched_product_id,
                    'marketplace': self.marketplace,
                    'competitor_name': 'Amazon',
                    'competitor_url': url,
                    'price': price,
                    'original_price': None,
                    'discount_percent': None,
                    'stock_status': availability,
                    'rating': rating,
                    'reviews_count': reviews_count,
                    'seller_name': seller,
                }
                
                if price and matched_product_id:
                    save_competitor_price(data)
                    self.products_scraped += 1
                    logger.info(f"Scraped Amazon product: {title[:50]}...")
                else:
                    logger.warning(f"Skipped - Price: {price}, Match: {matched_product_id}")
                
                return data
                
            except Exception as e:
                self.products_failed += 1
                self.errors.append(str(e))
                logger.error(f"Failed to scrape {url}: {e}")
                return None
            
            finally:
                await browser.close()
    
    async def extract_amazon_price(self, page):
        """Handle Amazon's complex pricing structure"""
        selectors = [
            '.a-price-whole',
            '#priceblock_ourprice',
            '#priceblock_dealprice',
            '.a-price .a-offscreen',
            '#corePrice_feature_div .a-price-whole'
        ]
        
        for selector in selectors:
            try:
                price_element = page.locator(selector).first
                if await price_element.count() > 0:
                    price_text = await price_element.inner_text()
                    if price_text:
                        # Clean price
                        clean_price = price_text.replace('$', '').replace(',', '').replace('.', '').strip()
                        # Amazon prices often have cents separated
                        return float(clean_price) / 100 if len(clean_price) > 2 else float(clean_price)
            except:
                continue
        
        return None
    
    def extract_amazon_asin(self, url):
        """Extract ASIN from Amazon URL"""
        import re
        match = re.search(r'/dp/([A-Z0-9]{10})', url)
        if match:
            return match.group(1)
        return url.split('/')[-1]
    
    async def scrape_multiple(self, urls):
        """Scrape multiple products"""
        start_time = datetime.now()
        
        tasks = [self.scrape_product(url) for url in urls]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Log completion
        end_time = datetime.now()
        duration = (end_time - start_time).total_seconds()
        
        status = 'success' if self.products_failed == 0 else 'partial' if self.products_scraped > 0 else 'failed'
        
        log_scraping_run(
            scraper_name='amazon_scraper',
            marketplace=self.marketplace,
            status=status,
            products_scraped=self.products_scraped,
            products_failed=self.products_failed,
            duration_seconds=int(duration),
            error_message='; '.join(self.errors[:5]) if self.errors else None,
            started_at=start_time,
            completed_at=end_time
        )
        
        logger.info(f"""
        Amazon Scraper Completed
        -------------------------
        Status: {status}
        Products Scraped: {self.products_scraped}
        Products Failed: {self.products_failed}
        Duration: {duration:.2f} seconds
        """)
        
        return results


async def run_amazon_scraper(urls):
    """Entry point for Amazon scraper"""
    scraper = AmazonScraper()
    return await scraper.scrape_multiple(urls)


if __name__ == '__main__':
    # Test scraper
    test_urls = [
        'https://www.amazon.com/dp/B08N5WRWNW',  # Example product
    ]
    asyncio.run(run_amazon_scraper(test_urls))
