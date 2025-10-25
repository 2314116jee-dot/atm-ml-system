"""
ML Engine for ATM Banking System
- Fraud Detection using Isolation Forest
- Spending Pattern Analysis using K-Means
- Budget Recommendations using Linear Regression
- Anomaly Detection
"""

import numpy as np
from sklearn.ensemble import IsolationForest
from sklearn.cluster import KMeans
from sklearn.linear_model import LinearRegression
from datetime import datetime, timedelta
import json

class MLEngine:
    def __init__(self):
        self.fraud_detector = IsolationForest(contamination=0.1, random_state=42)
        self.spending_clusters = KMeans(n_clusters=3, random_state=42)
        self.budget_predictor = LinearRegression()
        self.is_trained = False
        
    def prepare_transaction_features(self, transactions):
        """Convert transactions to ML features"""
        features = []
        for txn in transactions:
            # Feature engineering
            hour = datetime.strptime(txn['created_at'], "%Y-%m-%d %H:%M:%S").hour
            day_of_week = datetime.strptime(txn['created_at'], "%Y-%m-%d %H:%M:%S").weekday()
            
            feature_vector = [
                float(txn['amount']) / 100,  # Amount in rupees
                hour,  # Hour of transaction
                day_of_week,  # Day of week
                1 if txn['type'] == 'WITHDRAW' else 0,  # Is withdrawal
                1 if txn['type'] == 'TRANSFER_OUT' else 0,  # Is transfer
            ]
            features.append(feature_vector)
        
        return np.array(features)
    
    def train_models(self, all_transactions):
        """Train ML models on historical data"""
        if len(all_transactions) < 10:
            return False  # Need minimum data
        
        features = self.prepare_transaction_features(all_transactions)
        
        # Train fraud detector
        self.fraud_detector.fit(features)
        
        # Train spending clusters
        withdrawal_features = []
        for txn in all_transactions:
            if txn['type'] in ['WITHDRAW', 'TRANSFER_OUT']:
                withdrawal_features.append([
                    float(txn['amount']) / 100,
                    datetime.strptime(txn['created_at'], "%Y-%m-%d %H:%M:%S").hour
                ])
        
        if len(withdrawal_features) >= 3:
            self.spending_clusters.fit(np.array(withdrawal_features))
        
        self.is_trained = True
        return True
    
    def detect_fraud(self, transaction):
        """Detect if transaction is fraudulent (returns score -1 to 1)"""
        if not self.is_trained:
            return 0.0  # Neutral score if not trained
        
        features = self.prepare_transaction_features([transaction])
        
        # Get anomaly score
        score = self.fraud_detector.score_samples(features)[0]
        
        # Normalize to 0-100 (higher = more suspicious)
        fraud_score = max(0, min(100, int((1 - score) * 50)))
        
        return fraud_score
    
    def analyze_spending_pattern(self, transactions):
        """Analyze user's spending patterns"""
        if len(transactions) < 5:
            return {
                'pattern': 'insufficient_data',
                'avg_transaction': 0,
                'recommendations': ['Make more transactions for personalized analysis']
            }
        
        # Calculate statistics
        withdrawals = [t for t in transactions if t['type'] in ['WITHDRAW', 'TRANSFER_OUT']]
        deposits = [t for t in transactions if t['type'] == 'DEPOSIT']
        
        total_withdrawn = sum(t['amount'] for t in withdrawals) / 100
        total_deposited = sum(t['amount'] for t in deposits) / 100
        avg_withdrawal = total_withdrawn / len(withdrawals) if withdrawals else 0
        
        # Classify spending pattern
        if avg_withdrawal < 1000:
            pattern = 'conservative'
            recommendations = [
                'Great job! You maintain low spending',
                'Consider investing extra savings',
                'Current pattern is sustainable'
            ]
        elif avg_withdrawal < 5000:
            pattern = 'moderate'
            recommendations = [
                'Your spending is balanced',
                'Monitor large transactions',
                'Set a monthly budget'
            ]
        else:
            pattern = 'high'
            recommendations = [
                '⚠️ High spending detected',
                'Consider reducing unnecessary expenses',
                'Set stricter daily limits'
            ]
        
        # Calculate spending by time of day
        morning = sum(1 for t in transactions if 5 <= datetime.strptime(t['created_at'], "%Y-%m-%d %H:%M:%S").hour < 12)
        afternoon = sum(1 for t in transactions if 12 <= datetime.strptime(t['created_at'], "%Y-%m-%d %H:%M:%S").hour < 18)
        evening = sum(1 for t in transactions if 18 <= datetime.strptime(t['created_at'], "%Y-%m-%d %H:%M:%S").hour < 24)
        
        return {
            'pattern': pattern,
            'total_withdrawn': round(total_withdrawn, 2),
            'total_deposited': round(total_deposited, 2),
            'avg_withdrawal': round(avg_withdrawal, 2),
            'transaction_count': len(transactions),
            'time_distribution': {
                'morning': morning,
                'afternoon': afternoon,
                'evening': evening
            },
            'recommendations': recommendations
        }
    
    def budget_recommendation(self, transactions, current_balance):
        """Generate AI-powered budget recommendations"""
        if len(transactions) < 7:
            return {
                'daily_budget': current_balance / 30,
                'weekly_budget': current_balance / 4,
                'confidence': 'low',
                'message': 'Need more transaction history for accurate predictions'
            }
        
        # Calculate average daily spending
        withdrawals = [t for t in transactions if t['type'] in ['WITHDRAW', 'TRANSFER_OUT']]
        recent_withdrawals = withdrawals[-7:]  # Last 7 transactions
        
        if recent_withdrawals:
            avg_spending = sum(t['amount'] for t in recent_withdrawals) / (7 * 100)
            
            # Predict next 30 days
            predicted_monthly = avg_spending * 30
            
            # Safe budget (70% of predicted)
            safe_daily = (avg_spending * 0.7)
            safe_weekly = safe_daily * 7
            safe_monthly = safe_daily * 30
            
            return {
                'predicted_monthly_spending': round(predicted_monthly, 2),
                'recommended_daily_budget': round(safe_daily, 2),
                'recommended_weekly_budget': round(safe_weekly, 2),
                'recommended_monthly_budget': round(safe_monthly, 2),
                'current_balance': current_balance,
                'months_sustainable': round(current_balance / predicted_monthly, 1) if predicted_monthly > 0 else 999,
                'confidence': 'high',
                'message': f'Based on your recent spending pattern'
            }
        
        return {
            'daily_budget': current_balance / 30,
            'message': 'Insufficient withdrawal history'
        }
    
    def detect_anomalies(self, recent_transactions, new_transaction):
        """Detect if new transaction is anomalous"""
        if len(recent_transactions) < 5:
            return {'is_anomaly': False, 'reason': 'Insufficient data'}
        
        # Check amount anomaly
        amounts = [t['amount'] / 100 for t in recent_transactions]
        avg_amount = np.mean(amounts)
        std_amount = np.std(amounts)
        new_amount = new_transaction['amount'] / 100
        
        # Z-score anomaly detection
        if std_amount > 0:
            z_score = abs((new_amount - avg_amount) / std_amount)
            if z_score > 2:  # More than 2 standard deviations
                return {
                    'is_anomaly': True,
                    'reason': f'Unusual amount (₹{new_amount:.2f})',
                    'severity': 'high' if z_score > 3 else 'medium'
                }
        
        # Check time anomaly
        now_hour = datetime.now().hour
        if now_hour < 6 or now_hour > 23:
            return {
                'is_anomaly': True,
                'reason': 'Unusual transaction time',
                'severity': 'medium'
            }
        
        # Check frequency anomaly (too many transactions in short time)
        recent_count = sum(1 for t in recent_transactions 
                          if (datetime.now() - datetime.strptime(t['created_at'], "%Y-%m-%d %H:%M:%S")).total_seconds() < 3600)
        
        if recent_count > 5:
            return {
                'is_anomaly': True,
                'reason': 'High transaction frequency',
                'severity': 'high'
            }
        
        return {'is_anomaly': False, 'reason': 'Normal transaction'}

# Singleton instance
ml_engine = MLEngine()
