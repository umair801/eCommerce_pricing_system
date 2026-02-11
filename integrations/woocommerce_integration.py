"""
WooCommerce store integration for price updates
"""
from woocommerce import API
from typing import List, Dict, Optional
import logging
from datetime import datetime, timedelta
from config.settings import settings

logger = logging.getLogger(__name__)


class WooCommerceIntegration:
    """WooCommerce API integration for pricing management"""
    
    def __init__(self):
        self.wcapi = API(
            url=settings.woocommerce.url,
            consumer_key=settings.woocommerce.consumer_key,
            consumer_secret=settings.woocommerce.consumer_secret,
            version="wc/v3",
            timeout=30
        )
        logger.info("WooCommerce API client initialized")
    
    def update_product_price(self, product_id: int, new_price: float) -> bool:
        """
        Update product price
        
        Args:
            product_id: WooCommerce product ID
            new_price: New regular price
        
        Returns:
            bool: Success status
        """
        try:
            data = {
                "regular_price": str(new_price),
                "sale_price": ""  # Clear any sale price
            }
            
            response = self.wcapi.put(f"products/{product_id}", data)
            
            if response.status_code == 200:
                logger.info(f"Successfully updated WooCommerce product {product_id} to {new_price}")
                return True
            else:
                logger.error(f"Failed to update product {product_id}: {response.text}")
                return False
                
        except Exception as e:
            logger.error(f"Error updating WooCommerce product {product_id}: {e}")
            return False
    
    def bulk_update_prices(self, updates: List[Dict]) -> Dict:
        """
        Batch update product prices
        
        Args:
            updates: List of {'product_id': int, 'new_price': float}
        
        Returns:
            dict: Results summary
        """
        results = {
            'total': len(updates),
            'success': 0,
            'failed': 0,
            'errors': []
        }
        
        # WooCommerce batch update
        batch_data = {
            "update": [
                {
                    "id": update['product_id'],
                    "regular_price": str(update['new_price'])
                }
                for update in updates
            ]
        }
        
        try:
            response = self.wcapi.post("products/batch", batch_data)
            
            if response.status_code == 200:
                data = response.json()
                results['success'] = len(data.get('update', []))
                logger.info(f"Batch update: {results['success']}/{results['total']} succeeded")
            else:
                results['failed'] = results['total']
                logger.error(f"Batch update failed: {response.text}")
                
        except Exception as e:
            results['failed'] = results['total']
            results['errors'].append(str(e))
            logger.error(f"Batch update error: {e}")
        
        return results
    
    def get_product_data(self, product_id: int) -> Optional[Dict]:
        """Fetch product information"""
        try:
            response = self.wcapi.get(f"products/{product_id}")
            
            if response.status_code == 200:
                product = response.json()
                
                return {
                    'id': product['id'],
                    'name': product['name'],
                    'sku': product['sku'],
                    'regular_price': float(product['regular_price']) if product['regular_price'] else 0,
                    'sale_price': float(product['sale_price']) if product['sale_price'] else None,
                    'stock_quantity': product.get('stock_quantity', 0),
                    'stock_status': product.get('stock_status'),
                    'categories': [cat['name'] for cat in product.get('categories', [])]
                }
            
            return None
            
        except Exception as e:
            logger.error(f"Error fetching WooCommerce product {product_id}: {e}")
            return None
    
    def get_all_products(self, per_page: int = 100) -> List[Dict]:
        """Fetch all products"""
        all_products = []
        page = 1
        
        try:
            while True:
                response = self.wcapi.get("products", params={
                    "per_page": per_page,
                    "page": page
                })
                
                if response.status_code != 200:
                    break
                
                products = response.json()
                if not products:
                    break
                
                for product in products:
                    all_products.append({
                        'product_id': product['id'],
                        'name': product['name'],
                        'sku': product['sku'],
                        'price': float(product['regular_price']) if product['regular_price'] else 0,
                        'stock': product.get('stock_quantity', 0)
                    })
                
                page += 1
            
            logger.info(f"Fetched {len(all_products)} products from WooCommerce")
            return all_products
            
        except Exception as e:
            logger.error(f"Error fetching all products: {e}")
            return all_products
    
    def get_sales_data(self, product_id: int, days: int = 30) -> List[Dict]:
        """
        Fetch order history for sales analysis
        
        Args:
            product_id: Product ID
            days: Number of days to look back
        
        Returns:
            List of sales transactions
        """
        try:
            after_date = (datetime.now() - timedelta(days=days)).isoformat()
            
            response = self.wcapi.get("orders", params={
                "per_page": 100,
                "after": after_date,
                "status": "completed"
            })
            
            if response.status_code != 200:
                return []
            
            orders = response.json()
            sales = []
            
            for order in orders:
                for item in order.get('line_items', []):
                    if item['product_id'] == product_id:
                        sales.append({
                            'date': order['date_created'],
                            'quantity': item['quantity'],
                            'price': float(item['price']),
                            'total': float(item['total']),
                            'order_id': order['id']
                        })
            
            return sales
            
        except Exception as e:
            logger.error(f"Error fetching sales data: {e}")
            return []
    
    def sync_inventory(self, product_id: int) -> Optional[int]:
        """Get current stock level"""
        product_data = self.get_product_data(product_id)
        if product_data:
            return product_data['stock_quantity']
        return None


# Singleton instance
_woocommerce_instance = None

def get_woocommerce_client():
    """Get or create WooCommerce client instance"""
    global _woocommerce_instance
    if _woocommerce_instance is None:
        _woocommerce_instance = WooCommerceIntegration()
    return _woocommerce_instance
