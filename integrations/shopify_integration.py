"""
Shopify store integration for price updates
"""
import shopify
from typing import List, Dict, Optional
import logging
from config.settings import settings

logger = logging.getLogger(__name__)


class ShopifyIntegration:
    """Shopify API integration for pricing management"""
    
    def __init__(self):
        self.shop_url = settings.shopify.shop_url
        self.access_token = settings.shopify.access_token
        self.api_version = settings.shopify.api_version
        self._activate_session()
    
    def _activate_session(self):
        """Initialize Shopify API session"""
        try:
            self.session = shopify.Session(
                self.shop_url,
                self.api_version,
                self.access_token
            )
            shopify.ShopifyResource.activate_session(self.session)
            logger.info("Shopify session activated successfully")
        except Exception as e:
            logger.error(f"Failed to activate Shopify session: {e}")
            raise
    
    def update_product_price(self, product_id: str, new_price: float, sku: Optional[str] = None) -> bool:
        """
        Update single product price
        
        Args:
            product_id: Shopify product ID
            new_price: New price to set
            sku: Optional SKU for variant matching
        
        Returns:
            bool: Success status
        """
        try:
            product = shopify.Product.find(product_id)
            
            if not product:
                logger.error(f"Product {product_id} not found in Shopify")
                return False
            
            # Update all variants or specific SKU
            for variant in product.variants:
                if sku is None or variant.sku == sku:
                    old_price = variant.price
                    variant.price = str(new_price)
                    logger.info(f"Updating {variant.sku}: {old_price} → {new_price}")
            
            # Save changes
            success = product.save()
            
            if success:
                logger.info(f"Successfully updated price for {product.title}")
            else:
                logger.error(f"Failed to save product {product_id}: {product.errors.full_messages()}")
            
            return success
            
        except Exception as e:
            logger.error(f"Error updating Shopify product {product_id}: {e}")
            return False
    
    def bulk_update_prices(self, updates: List[Dict]) -> Dict:
        """
        Update multiple products in batch
        
        Args:
            updates: List of dicts with 'product_id' and 'new_price'
        
        Returns:
            dict: Summary with success/failure counts
        """
        results = {
            'total': len(updates),
            'success': 0,
            'failed': 0,
            'errors': []
        }
        
        for update in updates:
            product_id = update.get('product_id')
            new_price = update.get('new_price')
            sku = update.get('sku')
            
            if not product_id or not new_price:
                results['failed'] += 1
                results['errors'].append(f"Missing data for {product_id}")
                continue
            
            success = self.update_product_price(product_id, new_price, sku)
            
            if success:
                results['success'] += 1
            else:
                results['failed'] += 1
                results['errors'].append(product_id)
        
        logger.info(f"Bulk update complete: {results['success']}/{results['total']} succeeded")
        return results
    
    def get_product_data(self, product_id: str) -> Optional[Dict]:
        """Fetch current product information"""
        try:
            product = shopify.Product.find(product_id)
            
            if not product:
                return None
            
            variant = product.variants[0]  # Get first variant
            
            return {
                'id': product.id,
                'title': product.title,
                'current_price': float(variant.price),
                'compare_at_price': float(variant.compare_at_price) if variant.compare_at_price else None,
                'inventory_quantity': variant.inventory_quantity,
                'sku': variant.sku,
                'vendor': product.vendor,
                'product_type': product.product_type
            }
            
        except Exception as e:
            logger.error(f"Error fetching Shopify product {product_id}: {e}")
            return None
    
    def get_all_products(self, limit: int = 250) -> List[Dict]:
        """Fetch all products from store"""
        try:
            products = shopify.Product.find(limit=limit)
            
            product_list = []
            for product in products:
                for variant in product.variants:
                    product_list.append({
                        'product_id': str(product.id),
                        'variant_id': str(variant.id),
                        'title': product.title,
                        'sku': variant.sku,
                        'price': float(variant.price),
                        'inventory': variant.inventory_quantity
                    })
            
            return product_list
            
        except Exception as e:
            logger.error(f"Error fetching all products: {e}")
            return []
    
    def sync_inventory(self, product_id: str) -> Optional[int]:
        """Get current inventory level"""
        product_data = self.get_product_data(product_id)
        if product_data:
            return product_data['inventory_quantity']
        return None
    
    def close_session(self):
        """Clear Shopify session"""
        shopify.ShopifyResource.clear_session()
        logger.info("Shopify session closed")


# Singleton instance
_shopify_instance = None

def get_shopify_client():
    """Get or create Shopify client instance"""
    global _shopify_instance
    if _shopify_instance is None:
        _shopify_instance = ShopifyIntegration()
    return _shopify_instance
