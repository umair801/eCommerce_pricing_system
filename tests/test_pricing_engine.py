"""
Example tests for pricing system
"""
import pytest
from pricing_engine.algorithm import DynamicPricingEngine, PricingRules
from database.db_utils import Database


@pytest.fixture
def pricing_engine():
    """Create pricing engine instance"""
    return DynamicPricingEngine()


@pytest.fixture
def sample_product_data():
    """Sample product data for testing"""
    return {
        'product_id': 'TEST001',
        'product_name': 'Test Product',
        'current_price': 1000.0,
        'unit_cost': 600.0,
        'stock_level': 50,
        'price_floor': 800.0,
        'price_ceiling': 1500.0
    }


def test_cost_plus_pricing(pricing_engine, sample_product_data):
    """Test minimum margin calculation"""
    result = pricing_engine.cost_plus_pricing(sample_product_data)
    
    # Should add 15% margin to cost
    expected = 600.0 * 1.15  # 690
    assert result == expected


def test_competitive_pricing(pricing_engine):
    """Test competitive pricing strategy"""
    competitor_prices = [950.0, 980.0, 1020.0, 1050.0]
    
    result = pricing_engine.competitive_pricing(competitor_prices)
    
    # Should be slightly below median
    assert result < 1000.0
    assert result > 900.0


def test_price_constraints(pricing_engine, sample_product_data):
    """Test that constraints are properly applied"""
    # Try to set very high price
    result = pricing_engine.apply_constraints(2000.0, sample_product_data)
    
    # Should be capped by price_ceiling
    assert result <= sample_product_data['price_ceiling']
    
    # Try to set very low price
    result = pricing_engine.apply_constraints(500.0, sample_product_data)
    
    # Should be raised to price_floor or min margin
    assert result >= sample_product_data['price_floor']


def test_calculate_margin(pricing_engine):
    """Test margin calculation"""
    margin = pricing_engine.calculate_margin(1000.0, 600.0)
    
    # (1000 - 600) / 1000 * 100 = 40%
    assert margin == 40.0


def test_price_elasticity_calculation(pricing_engine):
    """Test price elasticity calculation"""
    prices = [100, 110, 105, 115, 120]
    quantities = [50, 45, 48, 42, 38]
    
    elasticity = pricing_engine.calculate_price_elasticity(prices, quantities)
    
    # Should be negative (law of demand)
    assert elasticity < 0


@pytest.mark.integration
def test_full_pricing_calculation():
    """Integration test for complete pricing flow"""
    # This would require database setup
    # Skipped for example
    pass


if __name__ == '__main__':
    pytest.main([__file__, '-v'])
