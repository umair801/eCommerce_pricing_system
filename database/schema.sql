-- E-Commerce Dynamic Pricing System Database Schema
-- PostgreSQL 14+

-- Drop existing tables if recreating
DROP TABLE IF EXISTS price_changes CASCADE;
DROP TABLE IF EXISTS sales_history CASCADE;
DROP TABLE IF EXISTS competitor_prices CASCADE;
DROP TABLE IF EXISTS product_pricing CASCADE;
DROP TABLE IF EXISTS scraping_logs CASCADE;
DROP TABLE IF EXISTS alert_history CASCADE;

-- Main product pricing table
CREATE TABLE product_pricing (
    product_id VARCHAR(100) PRIMARY KEY,
    product_name VARCHAR(255) NOT NULL,
    sku VARCHAR(100),
    current_price DECIMAL(10, 2) NOT NULL,
    unit_cost DECIMAL(10, 2) NOT NULL,
    stock_level INT DEFAULT 0,
    price_floor DECIMAL(10, 2),
    price_ceiling DECIMAL(10, 2),
    category VARCHAR(100),
    marketplace VARCHAR(50) DEFAULT 'shopify',
    active BOOLEAN DEFAULT true,
    created_at TIMESTAMP DEFAULT NOW(),
    last_updated TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_product_active ON product_pricing(active);
CREATE INDEX idx_product_category ON product_pricing(category);

-- Competitor pricing data
CREATE TABLE competitor_prices (
    id SERIAL PRIMARY KEY,
    product_id VARCHAR(100),
    matched_product_id VARCHAR(100), -- Link to our product_pricing
    marketplace VARCHAR(50) NOT NULL,
    competitor_name VARCHAR(100),
    competitor_url TEXT,
    price DECIMAL(10, 2) NOT NULL,
    original_price DECIMAL(10, 2),
    discount_percent DECIMAL(5, 2),
    stock_status VARCHAR(50),
    rating DECIMAL(3, 2),
    reviews_count INT,
    seller_name VARCHAR(255),
    prime_eligible BOOLEAN DEFAULT false,
    scraped_at TIMESTAMP DEFAULT NOW(),
    FOREIGN KEY (matched_product_id) REFERENCES product_pricing(product_id) ON DELETE CASCADE
);

CREATE INDEX idx_competitor_product ON competitor_prices(matched_product_id);
CREATE INDEX idx_competitor_marketplace ON competitor_prices(marketplace);
CREATE INDEX idx_competitor_scraped ON competitor_prices(scraped_at);
CREATE INDEX idx_competitor_price_date ON competitor_prices(matched_product_id, scraped_at);

-- Price change history
CREATE TABLE price_changes (
    id SERIAL PRIMARY KEY,
    product_id VARCHAR(100) NOT NULL,
    old_price DECIMAL(10, 2) NOT NULL,
    new_price DECIMAL(10, 2) NOT NULL,
    change_percent DECIMAL(5, 2),
    reason TEXT,
    cost_based_price DECIMAL(10, 2),
    competitive_price DECIMAL(10, 2),
    demand_based_price DECIMAL(10, 2),
    confidence_score DECIMAL(3, 2),
    applied BOOLEAN DEFAULT false,
    applied_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW(),
    FOREIGN KEY (product_id) REFERENCES product_pricing(product_id) ON DELETE CASCADE
);

CREATE INDEX idx_price_changes_product ON price_changes(product_id);
CREATE INDEX idx_price_changes_date ON price_changes(created_at);
CREATE INDEX idx_price_changes_applied ON price_changes(applied);

-- Sales history for demand analysis
CREATE TABLE sales_history (
    id SERIAL PRIMARY KEY,
    product_id VARCHAR(100) NOT NULL,
    order_id VARCHAR(100),
    price DECIMAL(10, 2) NOT NULL,
    quantity_sold INT NOT NULL,
    revenue DECIMAL(10, 2) NOT NULL,
    cost DECIMAL(10, 2),
    margin DECIMAL(10, 2),
    marketplace VARCHAR(50),
    sale_date DATE NOT NULL,
    created_at TIMESTAMP DEFAULT NOW(),
    FOREIGN KEY (product_id) REFERENCES product_pricing(product_id) ON DELETE CASCADE
);

CREATE INDEX idx_sales_product ON sales_history(product_id);
CREATE INDEX idx_sales_date ON sales_history(sale_date);
CREATE INDEX idx_sales_product_date ON sales_history(product_id, sale_date);

-- Scraping logs for monitoring
CREATE TABLE scraping_logs (
    id SERIAL PRIMARY KEY,
    scraper_name VARCHAR(50) NOT NULL,
    marketplace VARCHAR(50) NOT NULL,
    products_scraped INT DEFAULT 0,
    products_failed INT DEFAULT 0,
    duration_seconds INT,
    status VARCHAR(20) NOT NULL, -- success, partial, failed
    error_message TEXT,
    started_at TIMESTAMP NOT NULL,
    completed_at TIMESTAMP,
    created_at TIMESTAMP DEFAULT NOW()
);

CREATE INDEX idx_scraping_logs_scraper ON scraping_logs(scraper_name);
CREATE INDEX idx_scraping_logs_status ON scraping_logs(status);
CREATE INDEX idx_scraping_logs_date ON scraping_logs(started_at);

-- Alert history
CREATE TABLE alert_history (
    id SERIAL PRIMARY KEY,
    product_id VARCHAR(100),
    alert_type VARCHAR(50) NOT NULL,
    severity VARCHAR(20) NOT NULL, -- low, medium, high, critical
    message TEXT NOT NULL,
    details JSONB,
    sent_via VARCHAR(50), -- email, slack, telegram
    sent_at TIMESTAMP DEFAULT NOW(),
    acknowledged BOOLEAN DEFAULT false,
    acknowledged_at TIMESTAMP,
    FOREIGN KEY (product_id) REFERENCES product_pricing(product_id) ON DELETE SET NULL
);

CREATE INDEX idx_alerts_product ON alert_history(product_id);
CREATE INDEX idx_alerts_type ON alert_history(alert_type);
CREATE INDEX idx_alerts_severity ON alert_history(severity);
CREATE INDEX idx_alerts_sent ON alert_history(sent_at);

-- Materialized view for competitive analysis
CREATE MATERIALIZED VIEW product_competitive_analysis AS
SELECT 
    pp.product_id,
    pp.product_name,
    pp.current_price,
    pp.unit_cost,
    pp.stock_level,
    COUNT(DISTINCT cp.id) as competitor_count,
    MIN(cp.price) as competitor_min,
    MAX(cp.price) as competitor_max,
    AVG(cp.price) as competitor_avg,
    STDDEV(cp.price) as competitor_stddev,
    CASE 
        WHEN pp.current_price < MIN(cp.price) THEN 'winning'
        WHEN pp.current_price > MAX(cp.price) THEN 'losing'
        ELSE 'competitive'
    END as competitive_position,
    (pp.current_price - pp.unit_cost) / pp.current_price * 100 as margin_percent,
    MAX(cp.scraped_at) as last_competitor_update
FROM product_pricing pp
LEFT JOIN competitor_prices cp ON pp.product_id = cp.matched_product_id
    AND cp.scraped_at > NOW() - INTERVAL '48 hours'
WHERE pp.active = true
GROUP BY pp.product_id, pp.product_name, pp.current_price, pp.unit_cost, pp.stock_level;

CREATE INDEX idx_competitive_position ON product_competitive_analysis(competitive_position);

-- Refresh materialized view (run hourly via cron/celery)
-- REFRESH MATERIALIZED VIEW product_competitive_analysis;

-- Function to auto-update last_updated timestamp
CREATE OR REPLACE FUNCTION update_modified_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.last_updated = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER update_product_pricing_modtime
    BEFORE UPDATE ON product_pricing
    FOR EACH ROW
    EXECUTE FUNCTION update_modified_column();

-- Function to calculate price change percentage
CREATE OR REPLACE FUNCTION calculate_price_change()
RETURNS TRIGGER AS $$
BEGIN
    NEW.change_percent = ((NEW.new_price - NEW.old_price) / NEW.old_price) * 100;
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

CREATE TRIGGER set_price_change_percent
    BEFORE INSERT ON price_changes
    FOR EACH ROW
    EXECUTE FUNCTION calculate_price_change();

-- Insert sample data for testing
INSERT INTO product_pricing (product_id, product_name, sku, current_price, unit_cost, stock_level, category) VALUES
('PROD001', 'Wireless Bluetooth Headphones', 'WBH-001', 2499.00, 1500.00, 45, 'Electronics'),
('PROD002', 'Smart Watch Fitness Tracker', 'SWT-002', 3999.00, 2200.00, 28, 'Electronics'),
('PROD003', 'Portable Power Bank 20000mAh', 'PPB-003', 1899.00, 1100.00, 67, 'Accessories');

COMMENT ON TABLE product_pricing IS 'Core product catalog with pricing information';
COMMENT ON TABLE competitor_prices IS 'Scraped competitor pricing data from various marketplaces';
COMMENT ON TABLE price_changes IS 'Historical record of all pricing adjustments';
COMMENT ON TABLE sales_history IS 'Transaction history for demand analysis';
COMMENT ON TABLE scraping_logs IS 'Monitoring and debugging logs for web scrapers';
COMMENT ON TABLE alert_history IS 'Record of all system alerts and notifications';
