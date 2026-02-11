#!/bin/bash

# E-Commerce Pricing System - Quick Start Script

echo "========================================="
echo "E-Commerce Dynamic Pricing System Setup"
echo "========================================="
echo ""

# Check if Python is installed
if ! command -v python3 &> /dev/null; then
    echo "❌ Python 3 is not installed. Please install Python 3.9+"
    exit 1
fi

echo "✓ Python 3 found"

# Check if PostgreSQL is installed
if ! command -v psql &> /dev/null; then
    echo "⚠️  PostgreSQL not found. Install with:"
    echo "   Ubuntu: sudo apt install postgresql"
    echo "   Mac: brew install postgresql"
    exit 1
fi

echo "✓ PostgreSQL found"

# Check if Redis is installed
if ! command -v redis-cli &> /dev/null; then
    echo "⚠️  Redis not found. Install with:"
    echo "   Ubuntu: sudo apt install redis-server"
    echo "   Mac: brew install redis"
    exit 1
fi

echo "✓ Redis found"
echo ""

# Create virtual environment
echo "Creating virtual environment..."
python3 -m venv venv

# Activate virtual environment
source venv/bin/activate

# Install dependencies
echo "Installing dependencies..."
pip install --upgrade pip
pip install -r requirements.txt

# Install Playwright browsers
echo "Installing Playwright browsers..."
playwright install chromium

# Create .env file if it doesn't exist
if [ ! -f .env ]; then
    echo ""
    echo "Creating .env file from template..."
    cp .env.example .env
    echo "⚠️  Please edit .env file with your configuration!"
    echo ""
fi

# Create necessary directories
mkdir -p logs reports backups

# Setup database
echo ""
echo "Database Setup"
echo "--------------"
read -p "Do you want to create the database? (y/n): " create_db

if [ "$create_db" = "y" ]; then
    read -p "Enter PostgreSQL superuser (default: postgres): " pg_user
    pg_user=${pg_user:-postgres}
    
    echo "Creating database..."
    sudo -u $pg_user psql -c "CREATE DATABASE pricing_system;"
    sudo -u $pg_user psql -c "CREATE USER pricing_user WITH PASSWORD 'your_password';"
    sudo -u $pg_user psql -c "GRANT ALL PRIVILEGES ON DATABASE pricing_system TO pricing_user;"
    
    echo "Initializing schema..."
    python main.py init-db
    
    echo "✓ Database setup complete"
fi

# Sync products
echo ""
read -p "Do you want to sync products from Shopify? (y/n): " sync_products

if [ "$sync_products" = "y" ]; then
    echo "Syncing products..."
    python main.py sync-products
    echo "✓ Products synced"
fi

# Setup summary
echo ""
echo "========================================="
echo "Setup Complete!"
echo "========================================="
echo ""
echo "Next Steps:"
echo ""
echo "1. Edit configuration:"
echo "   nano .env"
echo ""
echo "2. Start Celery worker:"
echo "   python main.py worker"
echo ""
echo "3. Start Celery beat (in another terminal):"
echo "   python main.py beat"
echo ""
echo "4. Monitor with Flower:"
echo "   python main.py flower"
echo "   Then open: http://localhost:5555"
echo ""
echo "5. Test price calculation:"
echo "   python main.py calculate-prices"
echo ""
echo "6. Generate report:"
echo "   python main.py report"
echo ""
echo "For help: python main.py --help"
echo "========================================="
