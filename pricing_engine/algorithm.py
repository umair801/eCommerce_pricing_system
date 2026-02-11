"""
Dynamic pricing algorithm engine
"""
import numpy as np
from dataclasses import dataclass
from typing import List, Dict, Optional
import logging
from datetime import datetime
from database.db_utils import (
    get_product_data, get_competitor_prices, 
    get_sales_history, save_price_change, update_product_price
)
from config.settings import settings

logger = logging.getLogger(__name__)


@dataclass
class PricingRules:
    """Pricing constraints and thresholds"""
    min_margin_percent: float = settings.pricing_rules.min_margin_percent
    max_discount_percent: float = settings.pricing_rules.max_discount_percent
    competitive_threshold: float = settings.pricing_rules.competitive_threshold
    price_change_limit: float = settings.pricing_rules.price_change_limit
    stock_sensitivity: bool = settings.pricing_rules.stock_sensitivity


class DynamicPricingEngine:
    """Main pricing calculation engine"""
    
    def __init__(self, rules: Optional[PricingRules] = None):
        self.rules = rules or PricingRules()
        self.logger = logging.getLogger(__name__)
    
    def calculate_optimal_price(self, product_id: str) -> Dict:
        """
        Calculate optimal price using multi-factor algorithm
        
        Returns:
            dict: Pricing recommendation with rationale
        """
        try:
            # Fetch required data
            client_data = get_product_data(product_id)
            if not client_data:
                raise ValueError(f"Product {product_id} not found")
            
            competitor_prices = self.get_valid_competitor_prices(product_id)
            sales_history = get_sales_history(product_id, days=30)
            
            # Calculate different pricing strategies
            cost_based_price = self.cost_plus_pricing(client_data)
            competitive_price = self.competitive_pricing(competitor_prices)
            demand_based_price = self.demand_based_pricing(sales_history, client_data)
            
            # Weighted decision
            optimal_price = self.weighted_price_decision(
                cost_based_price,
                competitive_price,
                demand_based_price,
                client_data['stock_level']
            )
            
            # Apply business constraints
            final_price = self.apply_constraints(optimal_price, client_data)
            
            # Calculate confidence score
            confidence = self.calculate_confidence(competitor_prices, sales_history)
            
            # Generate explanation
            rationale = self.generate_rationale(
                cost_based_price,
                competitive_price,
                demand_based_price,
                final_price,
                client_data
            )
            
            result = {
                'product_id': product_id,
                'product_name': client_data['product_name'],
                'current_price': float(client_data['current_price']),
                'recommended_price': round(final_price, 2),
                'price_change_percent': self.calculate_change_percent(
                    float(client_data['current_price']),
                    final_price
                ),
                'cost_based_price': round(cost_based_price, 2) if cost_based_price else None,
                'competitive_price': round(competitive_price, 2) if competitive_price else None,
                'demand_based_price': round(demand_based_price, 2) if demand_based_price else None,
                'confidence_score': confidence,
                'rationale': rationale,
                'margin_percent': self.calculate_margin(final_price, client_data['unit_cost']),
                'competitor_count': len(competitor_prices),
                'should_update': abs(final_price - float(client_data['current_price'])) > 1.0
            }
            
            # Save recommendation to database
            self.save_recommendation(result)
            
            return result
            
        except Exception as e:
            self.logger.error(f"Error calculating price for {product_id}: {e}")
            raise
    
    def get_valid_competitor_prices(self, product_id: str, hours: int = 24) -> List[float]:
        """Get recent valid competitor prices"""
        competitor_data = get_competitor_prices(product_id, hours=hours)
        
        # Extract prices and filter outliers
        prices = [float(c['price']) for c in competitor_data if c['price']]
        
        if not prices:
            return []
        
        # Remove outliers using IQR method
        if len(prices) >= 4:
            q1 = np.percentile(prices, 25)
            q3 = np.percentile(prices, 75)
            iqr = q3 - q1
            lower_bound = q1 - (1.5 * iqr)
            upper_bound = q3 + (1.5 * iqr)
            prices = [p for p in prices if lower_bound <= p <= upper_bound]
        
        return prices
    
    def cost_plus_pricing(self, client_data: Dict) -> float:
        """Ensure minimum margin requirement"""
        cost = float(client_data['unit_cost'])
        min_price = cost * (1 + self.rules.min_margin_percent / 100)
        return min_price
    
    def competitive_pricing(self, competitor_prices: List[float]) -> Optional[float]:
        """Price relative to competition"""
        if not competitor_prices:
            return None
        
        lowest_price = min(competitor_prices)
        median_price = np.median(competitor_prices)
        
        # Strategy: Price slightly below median but not too aggressive
        target_price = median_price * 0.97
        
        # Don't undercut lowest by more than threshold
        min_acceptable = lowest_price * self.rules.competitive_threshold
        if target_price < min_acceptable:
            target_price = min_acceptable
        
        return target_price
    
    def demand_based_pricing(self, sales_history: List[Dict], client_data: Dict) -> Optional[float]:
        """Price based on demand elasticity"""
        if len(sales_history) < 10:
            return None
        
        try:
            # Calculate price elasticity
            prices = [float(s['price']) for s in sales_history]
            quantities = [int(s['quantity_sold']) for s in sales_history]
            
            elasticity = self.calculate_price_elasticity(prices, quantities)
            
            current_price = float(client_data['current_price'])
            stock_level = int(client_data['stock_level'])
            
            # Inelastic demand (|E| < 1) - can increase price
            if abs(elasticity) < 1.0:
                if stock_level < 20:
                    return current_price * 1.05  # Low stock, increase price
                else:
                    return current_price * 1.02  # Moderate increase
            
            # Elastic demand (|E| > 1) - be conservative with price
            else:
                if stock_level > 100:
                    return current_price * 0.97  # High stock, reduce to move inventory
                else:
                    return current_price  # Keep current price
                    
        except Exception as e:
            self.logger.warning(f"Demand-based pricing failed: {e}")
            return None
    
    def calculate_price_elasticity(self, prices: List[float], quantities: List[int]) -> float:
        """
        Calculate price elasticity of demand
        E = (% change in quantity) / (% change in price)
        """
        if len(prices) < 2:
            return -1.5  # Assume moderate elasticity
        
        price_changes = np.diff(prices) / prices[:-1]
        quantity_changes = np.diff(quantities) / quantities[:-1]
        
        # Filter out zero price changes
        valid_pairs = [(q, p) for p, q in zip(price_changes, quantity_changes) if abs(p) > 0.001]
        
        if not valid_pairs:
            return -1.5
        
        # Calculate elasticity for each valid pair
        elasticities = [q / p for q, p in valid_pairs]
        
        # Return median elasticity
        return np.median(elasticities)
    
    def weighted_price_decision(self, 
                                cost_price: float, 
                                comp_price: Optional[float], 
                                demand_price: Optional[float],
                                stock_level: int) -> float:
        """
        Combine pricing strategies with dynamic weighting
        """
        # Base weights
        weights = {
            'cost': 0.3,
            'competitive': 0.5,
            'demand': 0.2
        }
        
        # Adjust based on stock level
        if stock_level < 10:  # Low stock - prioritize margin
            weights['cost'] = 0.5
            weights['competitive'] = 0.3
            weights['demand'] = 0.2
        elif stock_level > 100:  # High stock - prioritize sales
            weights['cost'] = 0.2
            weights['competitive'] = 0.6
            weights['demand'] = 0.2
        
        # Collect valid prices and their weights
        prices_with_weights = []
        
        prices_with_weights.append((cost_price, weights['cost']))
        
        if comp_price:
            prices_with_weights.append((comp_price, weights['competitive']))
        else:
            # Redistribute competitive weight to cost
            prices_with_weights[0] = (cost_price, weights['cost'] + weights['competitive'])
        
        if demand_price:
            prices_with_weights.append((demand_price, weights['demand']))
        else:
            # Redistribute demand weight proportionally
            if comp_price:
                prices_with_weights[1] = (comp_price, weights['competitive'] + weights['demand'] * 0.5)
                prices_with_weights[0] = (cost_price, weights['cost'] + weights['demand'] * 0.5)
        
        # Calculate weighted average
        total_weight = sum(w for _, w in prices_with_weights)
        weighted_price = sum(p * w for p, w in prices_with_weights) / total_weight
        
        return weighted_price
    
    def apply_constraints(self, price: float, client_data: Dict) -> float:
        """Apply business rules and limits"""
        current_price = float(client_data['current_price'])
        
        # Maximum daily change limit
        max_increase = current_price * (1 + self.rules.price_change_limit / 100)
        max_decrease = current_price * (1 - self.rules.price_change_limit / 100)
        
        price = min(price, max_increase)
        price = max(price, max_decrease)
        
        # Respect floor/ceiling if set
        if client_data.get('price_floor'):
            price = max(price, float(client_data['price_floor']))
        
        if client_data.get('price_ceiling'):
            price = min(price, float(client_data['price_ceiling']))
        
        # Ensure minimum margin
        min_price = self.cost_plus_pricing(client_data)
        price = max(price, min_price)
        
        return round(price, 2)
    
    def calculate_confidence(self, competitor_prices: List[float], sales_history: List[Dict]) -> float:
        """Calculate confidence score for recommendation"""
        score = 0.5  # Base confidence
        
        # More competitors = higher confidence
        if competitor_prices:
            n_competitors = len(competitor_prices)
            score += min(n_competitors * 0.05, 0.2)
            
            # Low variance = higher confidence
            if n_competitors >= 3:
                variance = np.std(competitor_prices) / np.mean(competitor_prices)
                score += max(0.15 - variance, 0)
        
        # More sales data = higher confidence
        if sales_history:
            data_points = len(sales_history)
            score += min(data_points * 0.01, 0.15)
        
        return min(round(score, 2), 0.95)
    
    def calculate_margin(self, price: float, cost: float) -> float:
        """Calculate profit margin percentage"""
        if price <= 0:
            return 0.0
        margin = ((price - float(cost)) / price) * 100
        return round(margin, 2)
    
    def calculate_change_percent(self, old_price: float, new_price: float) -> float:
        """Calculate percentage change"""
        if old_price == 0:
            return 0.0
        change = ((new_price - old_price) / old_price) * 100
        return round(change, 2)
    
    def generate_rationale(self, 
                          cost_price: float,
                          comp_price: Optional[float],
                          demand_price: Optional[float],
                          final_price: float,
                          client_data: Dict) -> str:
        """Generate human-readable pricing explanation"""
        reasons = []
        
        # Check if minimum margin was binding
        if abs(final_price - cost_price) < 0.01:
            reasons.append("Minimum margin constraint applied")
        
        # Check competitive positioning
        if comp_price and abs(final_price - comp_price) / comp_price < 0.05:
            reasons.append(f"Competitive positioning (market avg: Rs.{comp_price:.2f})")
        
        # Stock level consideration
        stock = int(client_data['stock_level'])
        if stock < 20:
            reasons.append("Low inventory - prioritizing margin")
        elif stock > 100:
            reasons.append("High inventory - prioritizing sales velocity")
        
        # Demand elasticity
        if demand_price:
            if demand_price > float(client_data['current_price']):
                reasons.append("Inelastic demand detected - price increase recommended")
            else:
                reasons.append("Price reduction to stimulate demand")
        
        return " | ".join(reasons) if reasons else "Balanced multi-factor pricing strategy"
    
    def save_recommendation(self, result: Dict):
        """Save pricing recommendation to database"""
        data = {
            'product_id': result['product_id'],
            'old_price': result['current_price'],
            'new_price': result['recommended_price'],
            'reason': result['rationale'],
            'cost_based_price': result.get('cost_based_price'),
            'competitive_price': result.get('competitive_price'),
            'demand_based_price': result.get('demand_based_price'),
            'confidence_score': result['confidence_score'],
            'applied': False
        }
        save_price_change(data)
    
    def apply_price_change(self, product_id: str) -> bool:
        """Execute approved price change"""
        try:
            recommendation = self.calculate_optimal_price(product_id)
            
            if recommendation['should_update']:
                update_product_price(product_id, recommendation['recommended_price'])
                self.logger.info(f"Price updated for {product_id}: {recommendation['current_price']} → {recommendation['recommended_price']}")
                return True
            
            return False
            
        except Exception as e:
            self.logger.error(f"Failed to apply price change: {e}")
            return False
