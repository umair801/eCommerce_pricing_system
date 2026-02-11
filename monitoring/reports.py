"""
Daily pricing report generation
"""
import pandas as pd
from datetime import datetime, timedelta
import matplotlib
matplotlib.use('Agg')  # Use non-interactive backend
import matplotlib.pyplot as plt
import seaborn as sns
from typing import Dict, List
import logging
from database.db_utils import execute_query

logger = logging.getLogger(__name__)

# Set style
sns.set_style('whitegrid')
plt.rcParams['figure.figsize'] = (15, 10)


class PricingReportGenerator:
    """Generate comprehensive pricing reports"""
    
    def __init__(self):
        self.report_date = datetime.now().date()
    
    def generate_daily_report(self) -> Dict:
        """
        Generate complete daily pricing report
        
        Returns:
            dict: Report data with all sections
        """
        logger.info(f"Generating pricing report for {self.report_date}")
        
        report = {
            'date': self.report_date.isoformat(),
            'generated_at': datetime.now().isoformat(),
            'summary': self.get_summary_metrics(),
            'price_changes': self.get_price_changes_summary(),
            'competitive_position': self.get_competitive_analysis(),
            'revenue_impact': self.calculate_revenue_impact(),
            'top_movers': self.get_top_price_changes(),
            'alerts': self.get_alert_summary(),
            'recommendations': self.get_action_recommendations()
        }
        
        # Generate visualizations
        chart_path = self.create_report_charts(report)
        report['chart_path'] = chart_path
        
        logger.info("Daily report generated successfully")
        return report
    
    def get_summary_metrics(self) -> Dict:
        """Overall system KPIs"""
        query = """
            SELECT 
                COUNT(DISTINCT product_id) as total_products,
                AVG((current_price - unit_cost) / NULLIF(current_price, 0) * 100) as avg_margin,
                COUNT(DISTINCT CASE WHEN last_updated::date = CURRENT_DATE THEN product_id END) as products_updated_today,
                AVG(stock_level) as avg_stock_level
            FROM product_pricing
            WHERE active = true
        """
        
        result = execute_query(query)
        if result:
            data = result[0]
            return {
                'total_active_products': data['total_products'] or 0,
                'average_margin_percent': round(float(data['avg_margin'] or 0), 2),
                'products_updated_today': data['products_updated_today'] or 0,
                'average_stock_level': round(float(data['avg_stock_level'] or 0), 0)
            }
        return {}
    
    def get_price_changes_summary(self) -> Dict:
        """Summary of today's price changes"""
        query = """
            SELECT 
                COUNT(*) as total_changes,
                AVG(change_percent) as avg_change_percent,
                COUNT(CASE WHEN new_price > old_price THEN 1 END) as increases,
                COUNT(CASE WHEN new_price < old_price THEN 1 END) as decreases,
                AVG(confidence_score) as avg_confidence
            FROM price_changes
            WHERE created_at::date = CURRENT_DATE
        """
        
        result = execute_query(query)
        if result:
            data = result[0]
            return {
                'total_changes': data['total_changes'] or 0,
                'average_change_percent': round(float(data['avg_change_percent'] or 0), 2),
                'price_increases': data['increases'] or 0,
                'price_decreases': data['decreases'] or 0,
                'average_confidence': round(float(data['avg_confidence'] or 0), 2)
            }
        return {}
    
    def get_competitive_analysis(self) -> Dict:
        """Competitive positioning analysis"""
        query = """
            SELECT 
                COUNT(CASE WHEN competitive_position = 'winning' THEN 1 END) as winning,
                COUNT(CASE WHEN competitive_position = 'competitive' THEN 1 END) as competitive,
                COUNT(CASE WHEN competitive_position = 'losing' THEN 1 END) as losing,
                AVG(competitor_count) as avg_competitors,
                AVG((current_price - competitor_avg) / NULLIF(competitor_avg, 0) * 100) as avg_price_difference
            FROM product_competitive_analysis
        """
        
        result = execute_query(query)
        if result:
            data = result[0]
            total = (data['winning'] or 0) + (data['competitive'] or 0) + (data['losing'] or 0)
            
            return {
                'winning_count': data['winning'] or 0,
                'competitive_count': data['competitive'] or 0,
                'losing_count': data['losing'] or 0,
                'winning_percent': round((data['winning'] or 0) / total * 100, 1) if total > 0 else 0,
                'competitive_percent': round((data['competitive'] or 0) / total * 100, 1) if total > 0 else 0,
                'losing_percent': round((data['losing'] or 0) / total * 100, 1) if total > 0 else 0,
                'average_competitors_per_product': round(float(data['avg_competitors'] or 0), 1),
                'average_price_vs_market': round(float(data['avg_price_difference'] or 0), 2)
            }
        return {}
    
    def calculate_revenue_impact(self) -> Dict:
        """Estimated revenue impact from pricing changes"""
        query = """
            SELECT 
                SUM((pc.new_price - pc.old_price) * COALESCE(sh_avg.avg_daily_units, 1)) as daily_impact,
                SUM((pc.new_price - pp.unit_cost) - (pc.old_price - pp.unit_cost)) * COALESCE(sh_avg.avg_daily_units, 1) as margin_impact
            FROM price_changes pc
            JOIN product_pricing pp ON pc.product_id = pp.product_id
            LEFT JOIN (
                SELECT 
                    product_id,
                    AVG(quantity_sold) as avg_daily_units
                FROM sales_history
                WHERE sale_date > CURRENT_DATE - INTERVAL '30 days'
                GROUP BY product_id
            ) sh_avg ON pc.product_id = sh_avg.product_id
            WHERE pc.created_at::date = CURRENT_DATE
            AND pc.applied = true
        """
        
        result = execute_query(query)
        if result and result[0]['daily_impact']:
            data = result[0]
            daily_impact = float(data['daily_impact'] or 0)
            return {
                'daily_revenue_impact': round(daily_impact, 2),
                'monthly_projection': round(daily_impact * 30, 2),
                'daily_margin_impact': round(float(data['margin_impact'] or 0), 2)
            }
        return {
            'daily_revenue_impact': 0,
            'monthly_projection': 0,
            'daily_margin_impact': 0
        }
    
    def get_top_price_changes(self, limit: int = 10) -> List[Dict]:
        """Products with largest price changes"""
        query = """
            SELECT 
                pc.product_id,
                pp.product_name,
                pc.old_price,
                pc.new_price,
                pc.change_percent,
                pc.reason,
                pc.confidence_score
            FROM price_changes pc
            JOIN product_pricing pp ON pc.product_id = pp.product_id
            WHERE pc.created_at::date = CURRENT_DATE
            ORDER BY ABS(pc.change_percent) DESC
            LIMIT %s
        """
        
        results = execute_query(query, (limit,))
        return [
            {
                'product_id': r['product_id'],
                'product_name': r['product_name'],
                'old_price': float(r['old_price']),
                'new_price': float(r['new_price']),
                'change_percent': round(float(r['change_percent']), 2),
                'reason': r['reason'],
                'confidence': round(float(r['confidence_score']), 2)
            }
            for r in results
        ]
    
    def get_alert_summary(self) -> Dict:
        """Summary of alerts generated today"""
        query = """
            SELECT 
                alert_type,
                severity,
                COUNT(*) as count
            FROM alert_history
            WHERE sent_at::date = CURRENT_DATE
            GROUP BY alert_type, severity
            ORDER BY severity DESC, count DESC
        """
        
        results = execute_query(query)
        
        summary = {
            'total_alerts': sum(r['count'] for r in results),
            'by_type': {},
            'by_severity': {}
        }
        
        for row in results:
            alert_type = row['alert_type']
            severity = row['severity']
            count = row['count']
            
            summary['by_type'][alert_type] = summary['by_type'].get(alert_type, 0) + count
            summary['by_severity'][severity] = summary['by_severity'].get(severity, 0) + count
        
        return summary
    
    def get_action_recommendations(self) -> List[Dict]:
        """Actionable recommendations"""
        recommendations = []
        
        # Find overpriced products
        query = """
            SELECT 
                product_id,
                product_name,
                current_price,
                competitor_avg,
                margin_percent
            FROM product_competitive_analysis
            WHERE competitive_position = 'losing'
            AND margin_percent > 20  -- Only if we have margin to reduce
            ORDER BY (current_price - competitor_avg) DESC
            LIMIT 5
        """
        
        overpriced = execute_query(query)
        for row in overpriced:
            recommendations.append({
                'product': row['product_name'],
                'action': 'reduce_price',
                'current': float(row['current_price']),
                'suggested': round(float(row['competitor_avg']) * 1.03, 2),  # 3% above market
                'reason': f"Priced {round((float(row['current_price']) - float(row['competitor_avg'])) / float(row['competitor_avg']) * 100, 1)}% above market"
            })
        
        # Find low stock high margin products
        query = """
            SELECT 
                product_id,
                product_name,
                current_price,
                stock_level,
                (current_price - unit_cost) / current_price * 100 as margin
            FROM product_pricing
            WHERE stock_level < 10
            AND stock_level > 0
            AND (current_price - unit_cost) / current_price * 100 > 30
            ORDER BY stock_level ASC
            LIMIT 5
        """
        
        low_stock = execute_query(query)
        for row in low_stock:
            recommendations.append({
                'product': row['product_name'],
                'action': 'increase_price',
                'current': float(row['current_price']),
                'suggested': round(float(row['current_price']) * 1.05, 2),
                'reason': f"Low stock ({row['stock_level']} units), high margin opportunity"
            })
        
        return recommendations
    
    def create_report_charts(self, report: Dict) -> str:
        """Generate visualization charts"""
        fig, axes = plt.subplots(2, 2, figsize=(15, 10))
        fig.suptitle(f'Pricing System Daily Report - {self.report_date}', fontsize=16, fontweight='bold')
        
        # Chart 1: Competitive Position
        comp = report['competitive_position']
        if comp.get('winning_count', 0) + comp.get('competitive_count', 0) + comp.get('losing_count', 0) > 0:
            sizes = [comp['winning_count'], comp['competitive_count'], comp['losing_count']]
            labels = ['Winning', 'Competitive', 'Losing']
            colors = ['#2ecc71', '#f39c12', '#e74c3c']
            
            axes[0, 0].pie(sizes, labels=labels, autopct='%1.1f%%', colors=colors, startangle=90)
            axes[0, 0].set_title('Competitive Position')
        else:
            axes[0, 0].text(0.5, 0.5, 'No competitive data', ha='center', va='center')
        
        # Chart 2: Price Changes
        movers = report['top_movers']
        if movers:
            df_movers = pd.DataFrame(movers)
            colors_bar = ['red' if x < 0 else 'green' for x in df_movers['change_percent']]
            axes[0, 1].barh(df_movers['product_name'][:5], df_movers['change_percent'][:5], color=colors_bar)
            axes[0, 1].set_xlabel('Price Change %')
            axes[0, 1].set_title('Top 5 Price Changes')
            axes[0, 1].axvline(x=0, color='black', linestyle='--', linewidth=0.5)
        else:
            axes[0, 1].text(0.5, 0.5, 'No price changes today', ha='center', va='center')
        
        # Chart 3: Revenue Impact
        revenue = report['revenue_impact']
        categories = ['Daily Impact', 'Monthly Projection']
        values = [revenue['daily_revenue_impact'], revenue['monthly_projection']]
        
        bars = axes[1, 0].bar(categories, values, color=['#3498db', '#9b59b6'])
        axes[1, 0].set_ylabel('Revenue (Rs.)')
        axes[1, 0].set_title('Revenue Impact Projection')
        
        # Add value labels on bars
        for bar in bars:
            height = bar.get_height()
            axes[1, 0].text(bar.get_x() + bar.get_width()/2., height,
                          f'Rs.{height:,.0f}',
                          ha='center', va='bottom')
        
        # Chart 4: Summary Metrics Table
        summary = report['summary']
        price_changes = report['price_changes']
        
        table_data = [
            ['Total Products', f"{summary.get('total_active_products', 0)}"],
            ['Avg Margin', f"{summary.get('average_margin_percent', 0)}%"],
            ['Price Updates Today', f"{summary.get('products_updated_today', 0)}"],
            ['Price Increases', f"{price_changes.get('price_increases', 0)}"],
            ['Price Decreases', f"{price_changes.get('price_decreases', 0)}"],
            ['Avg Confidence', f"{price_changes.get('average_confidence', 0)}"],
        ]
        
        axes[1, 1].axis('tight')
        axes[1, 1].axis('off')
        table = axes[1, 1].table(cellText=table_data, colLabels=['Metric', 'Value'],
                                cellLoc='left', loc='center')
        table.auto_set_font_size(False)
        table.set_fontsize(10)
        table.scale(1, 2)
        axes[1, 1].set_title('Summary Metrics')
        
        # Save chart
        chart_path = f'/home/claude/ecommerce_pricing_system/reports/pricing_report_{self.report_date}.png'
        plt.tight_layout()
        plt.savefig(chart_path, dpi=300, bbox_inches='tight')
        plt.close()
        
        logger.info(f"Report chart saved: {chart_path}")
        return chart_path
    
    def export_to_csv(self, report: Dict, output_path: str):
        """Export report data to CSV"""
        # Export price changes
        if report['top_movers']:
            df = pd.DataFrame(report['top_movers'])
            df.to_csv(f"{output_path}/price_changes_{self.report_date}.csv", index=False)
        
        # Export recommendations
        if report['recommendations']:
            df = pd.DataFrame(report['recommendations'])
            df.to_csv(f"{output_path}/recommendations_{self.report_date}.csv", index=False)


def generate_and_save_report():
    """Entry point for scheduled report generation"""
    generator = PricingReportGenerator()
    report = generator.generate_daily_report()
    
    # Save to database or file system
    import json
    report_path = f'/home/claude/ecommerce_pricing_system/reports/report_{report["date"]}.json'
    with open(report_path, 'w') as f:
        json.dump(report, f, indent=2)
    
    logger.info(f"Report saved: {report_path}")
    return report
