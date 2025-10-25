🏦 ATM Banking System with AI/ML
Python
Flask
License

A full-stack banking system with AI-powered fraud detection, built using Python Flask backend, SQLite database, and a modern HTML/CSS/JavaScript frontend. Features real-time transaction monitoring, spending pattern analysis, and machine learning-based anomaly detection.

🌟 Features
🔐 Security & Authentication
PIN-based authentication with PBKDF2-HMAC-SHA256 hashing

Account locking after 3 failed login attempts (30-minute timeout)

16-digit Luhn-valid card numbers

Secure session management

💰 Core Banking Operations
✅ Account creation with initial deposit

✅ Balance inquiry

✅ Cash deposit

✅ Cash withdrawal

✅ Money transfer between accounts

✅ Mini statement (last 10 transactions)

✅ PIN change

✅ Account closure

🤖 AI/ML Features
Fraud Detection: Real-time risk scoring using Isolation Forest algorithm

Anomaly Detection: Identifies unusual transaction patterns

Spending Pattern Analysis: Categorizes users as Conservative/Moderate/High spenders

Budget Recommendations: AI-generated daily/monthly budget suggestions

Predictive Analytics: Transaction trend analysis using Linear Regression

🎨 Modern UI/UX
ATM-like interface with realistic design

Responsive layout (works on mobile, tablet, desktop)

Real-time updates and balance refresh

Visual fraud alerts with color-coded risk levels

Smooth animations and transitions

📂 Project Structure
text
atm-ml-system/
├── atm_database.py          # Database operations & banking logic
├── ml_engine.py             # Machine learning models
├── atm_server.py            # Flask REST API server
├── atm-frontend-stable.html # Web-based ATM interface
├── requirements.txt         # Python dependencies
├── .gitignore              # Git ignore rules
├── README.md               # This file
├── bank.db                 # SQLite database (auto-created)
└── bank_audit.log          # Audit trail (auto-created)
🚀 Installation & Setup
Prerequisites
Python 3.8+

pip (Python package manager)

Git (for cloning)

Step 1: Clone the Repository
bash
git clone https://github.com/YOUR-USERNAME/atm-ml-system.git
cd atm-ml-system
Step 2: Install Dependencies
bash
pip install -r requirements.txt
Step 3: Start the Backend Server
bash
python atm_server.py
You should see:

text
🏦 ATM Banking Server with ML
==================================================
✓ Database: bank.db
✓ Server: http://localhost:5000
✓ ML Engine: Waiting for data
==================================================
Step 4: Open the Frontend
Option A: Direct file open (simple)

bash
# Just double-click atm-frontend-stable.html
# Or open it in Chrome/Firefox/Edge
Option B: Local web server (recommended)

bash
python -m http.server 8080
# Then open: http://localhost:8080/atm-frontend-stable.html
🎯 Usage Guide
Creating Your First Account
Open the frontend in your browser

Click "📝 Create Account"

Enter:

Full Name

Initial Deposit (₹)

4-6 digit PIN

Save your 16-digit card number!

Login & Banking
Click "💳 Login"

Enter your card number and PIN

Access all banking features from the main menu

AI Analytics
After making 10+ transactions, click "📊 Analytics"

View:

Your spending pattern (Conservative/Moderate/High)

AI-generated recommendations

Daily/monthly budget suggestions

🧠 Machine Learning Models
Model	Purpose	Algorithm
Fraud Detection	Real-time risk scoring	Isolation Forest
Anomaly Detection	Unusual pattern identification	Statistical analysis
Spending Pattern	User behavior classification	K-Means Clustering
Budget Prediction	Financial recommendations	Linear Regression
Training
Models train automatically after 10 transactions

Retrains every 100 transactions for accuracy

Uses last 1000 transactions for training data

🛠️ Tech Stack
Backend
Python 3.8+

Flask - REST API framework

SQLite - Database

scikit-learn - ML models

NumPy - Numerical computing

Pandas - Data manipulation

Frontend
HTML5 - Structure

CSS3 - Styling (ATM-themed design)

JavaScript (ES6+) - Logic & API calls

Fetch API - HTTP requests

Security
PBKDF2-HMAC-SHA256 - PIN hashing

Salt-based encryption - Password security

SQL injection protection - Parameterized queries

CORS enabled - Secure cross-origin requests

📊 Database Schema
Tables
accounts
id (Primary Key)

name (Text)

status (ACTIVE/CLOSED)

account_type (SAVINGS)

created_at (Timestamp)

cards
id (Primary Key)

account_id (Foreign Key)

card_number (16 digits, Luhn-valid)

pin_hash (PBKDF2 hash)

salt (Random salt)

active (Boolean)

daily_limit (₹50,000 default)

failed_attempts (Integer)

locked_until (Timestamp)

balances
account_id (Primary Key)

balance (Stored in paise/cents)

transactions
id (Primary Key)

account_id (Foreign Key)

type (DEPOSIT/WITHDRAW/TRANSFER_OUT/TRANSFER_IN)

amount (Paise)

balance_after (Paise)

ref_number (Unique reference)

created_at (Timestamp)

🔒 Security Features
PIN Encryption: 100,000 iterations of PBKDF2-HMAC-SHA256

Account Locking: 3 failed attempts = 30-minute lockout

Daily Limits: ₹50,000 withdrawal limit per day

SQL Injection Prevention: Parameterized queries

Audit Logging: All actions logged in bank_audit.log

Thread-Safe: Flask g object for database connections

📱 API Endpoints
Endpoint	Method	Description
/api/health	GET	Server health check
/api/create_account	POST	Create new account
/api/login	POST	Authenticate user
/api/balance/<id>	GET	Get account balance
/api/deposit	POST	Deposit money
/api/withdraw	POST	Withdraw with fraud check
/api/transfer	POST	Transfer to another account
/api/statement/<id>	GET	Get mini statement
/api/analytics/<id>	GET	Get AI analytics
/api/change_pin	POST	Change PIN
/api/close_account	POST	Close account
🎓 Educational Value
This project demonstrates:

✅ Full-stack development (Backend + Frontend)

✅ REST API design

✅ Machine Learning integration

✅ Database design & management

✅ Security best practices

✅ Real-time fraud detection

✅ Thread-safe programming

Perfect for:

B.Tech/M.Tech AI/ML projects

Computer Science capstone projects

Portfolio/resume building

Learning full-stack + ML integration

🐛 Known Issues & Limitations
Database is SQLite (single-user friendly; use PostgreSQL for production)

ML models require 10+ transactions to train

Frontend works best in Chrome/Firefox/Edge (not tested in Safari/Opera)

No cloud deployment (local only)

🚧 Future Enhancements
 Multi-user concurrent transactions

 Email/SMS notifications

 Account statements as PDF

 Loan management system

 Credit card integration

 Cloud deployment (AWS/Azure/Heroku)

 Mobile app (React Native/Flutter)

👨‍💻 Author
Narasimha Murthy Puvvada

🎓 B.Tech CSE AI/ML Student at LPU Punjab

📧 Email: narasimhamurthypuvvada@gmail.com

🔗 GitHub: YOUR-GITHUB-USERNAME

📄 License
This project is licensed under the MIT License - see the LICENSE file for details.

🙏 Acknowledgments
Flask documentation

scikit-learn tutorials

LPU Faculty for guidance

Stack Overflow community


Check existing Issues

Create a new issue with detailed description

Email me directly (see Author section)

⭐ Show Your Support
If you found this project helpful, please give it a ⭐ star on GitHub!

Made with ❤️ by Narasimha Murthy | © 2025# atm-ml-system
