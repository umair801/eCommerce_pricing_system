"""
Alert system for pricing anomalies and important events
"""
import smtplib
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
import requests
from typing import Dict, List
import logging
from database.db_utils import save_alert, execute_query
from config.settings import settings

logger = logging.getLogger(__name__)


class AlertSystem:
    """Multi-channel alert delivery system"""
    
    def __init__(self):
        self.email_config = {
            'server': settings.email.smtp_server,
            'port': settings.email.smtp_port,
            'from': settings.email.email_from,
            'to': settings.email.email_to,
            'password': settings.email.password
        }
        self.slack_webhook = settings.alerts.slack_webhook
        self.telegram_bot_token = settings.alerts.telegram_bot_token
        self.telegram_chat_id = settings.alerts.telegram_chat_id
    
    def check_pricing_alerts(self, product_id: str, pricing_data: Dict):
        """Monitor for unusual conditions"""
        alerts = []
        
        # 1. Aggressive competitor undercut
        if pricing_data.get('competitor_min_price'):
            our_price = pricing_data['current_price']
            their_price = pricing_data['competitor_min_price']
            
            undercut_percent = ((our_price - their_price) / our_price) * 100
            
            if undercut_percent > 15:
                alerts.append({
                    'type': 'aggressive_undercut',
                    'severity': 'high',
                    'message': f"Competitor {undercut_percent:.1f}% below us: Rs.{their_price} vs Rs.{our_price}"
                })
        
        # 2. Price war detection (multiple rapid changes)
        price_changes_24h = self.get_recent_price_changes(product_id, hours=24)
        if len(price_changes_24h) > 3:
            alerts.append({
                'type': 'price_war',
                'severity': 'medium',
                'message': f"Unusual activity: {len(price_changes_24h)} competitor price changes in 24h"
            })
        
        # 3. Low margin warning
        margin = pricing_data.get('margin_percent', 100)
        if margin < 10:
            alerts.append({
                'type': 'low_margin',
                'severity': 'high',
                'message': f"Margin critically low: {margin:.1f}% (minimum: 10%)"
            })
        
        # 4. Stock depletion warning
        if pricing_data.get('stock_level', 100) < 5:
            alerts.append({
                'type': 'low_stock',
                'severity': 'medium',
                'message': f"Low inventory: {pricing_data['stock_level']} units remaining"
            })
        
        # 5. Price change too large
        if abs(pricing_data.get('price_change_percent', 0)) > 20:
            alerts.append({
                'type': 'large_price_change',
                'severity': 'medium',
                'message': f"Recommended price change of {pricing_data['price_change_percent']:.1f}% may be too aggressive"
            })
        
        # Send all triggered alerts
        for alert in alerts:
            self.send_alert(product_id, pricing_data.get('product_name', 'Unknown'), alert)
    
    def get_recent_price_changes(self, product_id: str, hours: int = 24) -> List:
        """Get competitor price changes in recent period"""
        query = """
            SELECT DISTINCT ON (competitor_name) competitor_name, price, scraped_at
            FROM competitor_prices
            WHERE matched_product_id = %s
            AND scraped_at > NOW() - INTERVAL '%s hours'
            ORDER BY competitor_name, scraped_at DESC
        """
        return execute_query(query, (product_id, hours))
    
    def send_alert(self, product_id: str, product_name: str, alert: Dict):
        """Send alert through all configured channels"""
        subject = f"[{alert['severity'].upper()}] {alert['type']}: {product_name}"
        message = f"""
Product: {product_name} ({product_id})
Alert Type: {alert['type']}
Severity: {alert['severity']}

{alert['message']}

Time: {self.get_timestamp()}
        """.strip()
        
        # Save to database
        save_alert(
            product_id=product_id,
            alert_type=alert['type'],
            severity=alert['severity'],
            message=alert['message']
        )
        
        # Email
        if self.email_config['from'] and self.email_config['to']:
            self.send_email_alert(subject, message)
        
        # Slack
        if self.slack_webhook:
            self.send_slack_alert(subject, message, alert['severity'])
        
        # Telegram
        if self.telegram_bot_token and self.telegram_chat_id:
            self.send_telegram_alert(subject, message)
        
        logger.info(f"Alert sent: {alert['type']} for {product_id}")
    
    def send_email_alert(self, subject: str, message: str):
        """Send email notification"""
        try:
            msg = MIMEMultipart()
            msg['From'] = self.email_config['from']
            msg['To'] = self.email_config['to']
            msg['Subject'] = subject
            
            msg.attach(MIMEText(message, 'plain'))
            
            with smtplib.SMTP(self.email_config['server'], self.email_config['port']) as server:
                server.starttls()
                server.login(self.email_config['from'], self.email_config['password'])
                server.send_message(msg)
            
            logger.info(f"Email alert sent: {subject}")
            
        except Exception as e:
            logger.error(f"Failed to send email alert: {e}")
    
    def send_slack_alert(self, subject: str, message: str, severity: str):
        """Send Slack notification"""
        try:
            # Color coding by severity
            colors = {
                'low': '#36a64f',      # green
                'medium': '#ff9900',   # orange
                'high': '#ff0000',     # red
                'critical': '#8b0000'  # dark red
            }
            
            payload = {
                "attachments": [{
                    "color": colors.get(severity, '#808080'),
                    "title": subject,
                    "text": message,
                    "footer": "Pricing Alert System",
                    "ts": int(self.get_timestamp().timestamp())
                }]
            }
            
            response = requests.post(self.slack_webhook, json=payload)
            
            if response.status_code == 200:
                logger.info("Slack alert sent successfully")
            else:
                logger.error(f"Slack alert failed: {response.text}")
                
        except Exception as e:
            logger.error(f"Failed to send Slack alert: {e}")
    
    def send_telegram_alert(self, subject: str, message: str):
        """Send Telegram notification"""
        try:
            url = f"https://api.telegram.org/bot{self.telegram_bot_token}/sendMessage"
            
            payload = {
                "chat_id": self.telegram_chat_id,
                "text": f"*{subject}*\n\n{message}",
                "parse_mode": "Markdown"
            }
            
            response = requests.post(url, json=payload)
            
            if response.status_code == 200:
                logger.info("Telegram alert sent successfully")
            else:
                logger.error(f"Telegram alert failed: {response.text}")
                
        except Exception as e:
            logger.error(f"Failed to send Telegram alert: {e}")
    
    @staticmethod
    def get_timestamp():
        """Get current timestamp"""
        from datetime import datetime
        return datetime.now()


# Global instance
_alert_system = None

def get_alert_system():
    """Get alert system singleton"""
    global _alert_system
    if _alert_system is None:
        _alert_system = AlertSystem()
    return _alert_system
