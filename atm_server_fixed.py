#!/usr/bin/env python3
"""
ATM Banking System - REST API Server with ML (FIXED Thread-Safe Version)
Flask backend with fraud detection and spending analysis
"""

from flask import Flask, request, jsonify, g
from flask_cors import CORS
import sys
sys.path.append('.')

# Import our modules
from atm_database import *
from ml_engine import ml_engine

app = Flask(__name__)
CORS(app)  # Enable CORS for frontend

# Thread-safe database connection management
def get_db():
    """Get thread-local database connection"""
    if 'db' not in g:
        g.db = ensure_db()
    return g.db

@app.teardown_appcontext
def close_db(error):
    """Close database connection at end of request"""
    db = g.pop('db', None)
    if db is not None:
        db.close()

# Train ML models on startup (using a temporary connection)
print("Training ML models...")
temp_conn = ensure_db()
all_txns = get_all_transactions_for_ml(temp_conn)
if ml_engine.train_models(all_txns):
    print(f"✓ ML models trained on {len(all_txns)} transactions")
else:
    print("ℹ Insufficient data for ML training. Models will train after 10 transactions.")
temp_conn.close()

@app.route('/api/create_account', methods=['POST'])
def api_create_account():
    """Create new account"""
    try:
        data = request.json
        conn = get_db()
        account_id, card_number = create_account(
            conn,
            data['name'],
            Decimal(str(data['initial_deposit'])),
            data['pin']
        )
        
        return jsonify({
            'success': True,
            'account_id': account_id,
            'card_number': card_number
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

@app.route('/api/login', methods=['POST'])
def api_login():
    """Login with card and PIN"""
    try:
        data = request.json
        card_number = data['card_number']
        pin = data['pin']
        conn = get_db()
        
        # Check if locked
        if check_account_locked(conn, card_number):
            return jsonify({'success': False, 'error': 'Account locked'}), 403
        
        # Get account
        account = get_account_by_card(conn, card_number)
        if not account:
            return jsonify({'success': False, 'error': 'Card not found'}), 404
        
        if account['status'] != 'ACTIVE':
            return jsonify({'success': False, 'error': f"Account is {account['status']}"}), 403
        
        # Verify PIN
        if not verify_pin(account['pin_hash'], account['salt'], pin):
            update_login_attempts(conn, card_number, False)
            return jsonify({'success': False, 'error': 'Invalid PIN'}), 401
        
        update_login_attempts(conn, card_number, True)
        
        return jsonify({
            'success': True,
            'account_id': account['account_id'],
            'name': account['name'],
            'balance': float(get_balance(conn, account['account_id']))
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

@app.route('/api/balance/<int:account_id>', methods=['GET'])
def api_get_balance(account_id):
    """Get account balance"""
    try:
        conn = get_db()
        balance = get_balance(conn, account_id)
        return jsonify({'success': True, 'balance': float(balance)})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

@app.route('/api/deposit', methods=['POST'])
def api_deposit():
    """Deposit money"""
    try:
        data = request.json
        conn = get_db()
        new_balance = add_transaction_and_update_balance(
            conn,
            data['account_id'],
            'DEPOSIT',
            Decimal(str(data['amount'])),
            note="Cash deposit"
        )
        
        # Retrain ML periodically
        if len(get_all_transactions_for_ml(conn)) % 100 == 0:
            ml_engine.train_models(get_all_transactions_for_ml(conn))
        
        return jsonify({'success': True, 'new_balance': float(new_balance)})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

@app.route('/api/withdraw', methods=['POST'])
def api_withdraw():
    """Withdraw money with fraud detection"""
    try:
        data = request.json
        amount = Decimal(str(data['amount']))
        account_id = data['account_id']
        conn = get_db()
        
        # Prepare transaction for fraud check
        new_txn = {
            'type': 'WITHDRAW',
            'amount': int(amount * 100),
            'created_at': now_ts()
        }
        
        # Get recent transactions
        recent_txns = get_account_transactions_for_ml(conn, account_id)
        
        # Fraud detection
        fraud_score = ml_engine.detect_fraud(new_txn)
        anomaly = ml_engine.detect_anomalies(recent_txns[:10], new_txn)
        
        # Block if high fraud score
        if fraud_score > 80:
            return jsonify({
                'success': False,
                'error': 'Transaction blocked - High fraud risk detected',
                'fraud_score': fraud_score
            }), 403
        
        # Process withdrawal
        new_balance = add_transaction_and_update_balance(
            conn,
            account_id,
            'WITHDRAW',
            amount,
            note=f"Cash withdrawal (Fraud score: {fraud_score})"
        )
        
        return jsonify({
            'success': True,
            'new_balance': float(new_balance),
            'fraud_score': fraud_score,
            'anomaly_detected': anomaly['is_anomaly'],
            'warning': anomaly['reason'] if anomaly['is_anomaly'] else None
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

@app.route('/api/transfer', methods=['POST'])
def api_transfer():
    """Transfer money"""
    try:
        data = request.json
        conn = get_db()
        ref = transfer_money(
            conn,
            data['from_account'],
            data['to_card'],
            Decimal(str(data['amount']))
        )
        
        balance = get_balance(conn, data['from_account'])
        return jsonify({
            'success': True,
            'reference': ref,
            'new_balance': float(balance)
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

@app.route('/api/statement/<int:account_id>', methods=['GET'])
def api_statement(account_id):
    """Get mini statement"""
    try:
        conn = get_db()
        transactions = mini_statement(conn, account_id, 10)
        
        stmt = []
        for txn in transactions:
            stmt.append({
                'date': txn[0],
                'type': txn[1],
                'amount': float(to_rupees(txn[2])),
                'balance': float(to_rupees(txn[3])),
                'note': txn[4],
                'ref': txn[5]
            })
        
        return jsonify({'success': True, 'transactions': stmt})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

@app.route('/api/analytics/<int:account_id>', methods=['GET'])
def api_analytics(account_id):
    """Get ML-powered spending analytics"""
    try:
        conn = get_db()
        transactions = get_account_transactions_for_ml(conn, account_id)
        balance = float(get_balance(conn, account_id))
        
        # Spending pattern analysis
        pattern = ml_engine.analyze_spending_pattern(transactions)
        
        # Budget recommendations
        budget = ml_engine.budget_recommendation(transactions, balance)
        
        return jsonify({
            'success': True,
            'spending_pattern': pattern,
            'budget_recommendation': budget
        })
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

@app.route('/api/change_pin', methods=['POST'])
def api_change_pin():
    """Change PIN"""
    try:
        data = request.json
        conn = get_db()
        change_pin(conn, data['card_number'], data['old_pin'], data['new_pin'])
        return jsonify({'success': True})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

@app.route('/api/close_account', methods=['POST'])
def api_close_account():
    """Close account"""
    try:
        data = request.json
        conn = get_db()
        final_balance = cancel_account(conn, data['account_id'], data['card_number'], data['pin'])
        return jsonify({'success': True, 'final_balance': float(final_balance)})
    except Exception as e:
        return jsonify({'success': False, 'error': str(e)}), 400

@app.route('/api/health', methods=['GET'])
def health_check():
    """Health check endpoint"""
    try:
        conn = get_db()
        total_txns = len(get_all_transactions_for_ml(conn))
        return jsonify({
            'status': 'healthy',
            'ml_trained': ml_engine.is_trained,
            'total_transactions': total_txns
        })
    except Exception as e:
        return jsonify({
            'status': 'unhealthy',
            'error': str(e)
        }), 500

if __name__ == '__main__':
    print("\n🏦 ATM Banking Server with ML")
    print("=" * 50)
    print(f"✓ Database: {DB_FILE}")
    print(f"✓ Server: http://localhost:5000")
    print(f"✓ ML Engine: {'Trained' if ml_engine.is_trained else 'Waiting for data'}")
    print("=" * 50)
    print("\nPress CTRL+C to stop\n")
    
    app.run(debug=True, host='0.0.0.0', port=5000, threaded=True)