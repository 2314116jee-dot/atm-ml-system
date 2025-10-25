#!/usr/bin/env python3
"""
ATM Database Module - Backend for Flask API
- All banking operations and database functions
- Ready for import by Flask server
- No terminal UI (UI functions kept but not executed)
"""

import sqlite3
import os
import sys
import secrets
import hashlib
import binascii
import logging
import csv
from datetime import datetime, timedelta
from decimal import Decimal, ROUND_HALF_UP
from typing import Optional, Tuple, List, Dict


# Platform-specific imports for PIN masking
if os.name == 'nt':  # Windows
    import msvcrt
else:  # Linux/Mac
    import tty
    import termios


DB_FILE = "bank.db"
ITERATIONS = 100_000  # PBKDF2 iterations
SALT_BYTES = 16


# Setup audit logging
logging.basicConfig(
    filename='bank_audit.log',
    level=logging.INFO,
    format='%(asctime)s | %(levelname)s | %(message)s'
)



# ----------------------
# Custom Exceptions
# ----------------------
class BankException(Exception):
    """Base exception for bank operations"""
    pass



class InsufficientFundsException(BankException):
    """Raised when account has insufficient balance"""
    pass



class InvalidPINException(BankException):
    """Raised when PIN is incorrect"""
    pass



class AccountLockedException(BankException):
    """Raised when account is locked"""
    pass



class DailyLimitExceededException(BankException):
    """Raised when daily transaction limit is exceeded"""
    pass



class InvalidInputException(BankException):
    """Raised when input validation fails"""
    pass



# ----------------------
# Utility functions
# ----------------------
def now_ts() -> str:
    """Return current timestamp as string"""
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")



def log_action(action: str, account_id: Optional[int] = None, details: str = "") -> None:
    """Log all important actions for audit trail"""
    msg = f"Action: {action}"
    if account_id:
        msg += f" | Account: {account_id}"
    if details:
        msg += f" | Details: {details}"
    logging.info(msg)



def to_paise(rupees: Decimal) -> int:
    """Convert rupees to paise (integer storage)"""
    return int(rupees * 100)



def to_rupees(paise: int) -> Decimal:
    """Convert paise to rupees (Decimal)"""
    return Decimal(paise) / 100



def format_currency(amount: Decimal) -> str:
    """Format decimal amount as currency string"""
    return f"₹{amount:.2f}"



def validate_pin(pin: str) -> bool:
    """PIN must be exactly 4-6 digits"""
    return pin.isdigit() and 4 <= len(pin) <= 6



def validate_amount(amount: Decimal) -> bool:
    """Amount must be positive and reasonable"""
    return Decimal('0') < amount <= Decimal('1000000')  # Max 10 lakhs per transaction



def validate_card_number(card: str) -> bool:
    """Card must be 16 digits and pass Luhn check"""
    if not card.isdigit() or len(card) != 16:
        return False
    return luhn_checksum(card) == 0



def prompt_pin(prompt_text: str = "Enter PIN: ") -> str:
    """Prompt for PIN with * masking (cross-platform)"""
    print(prompt_text, end='', flush=True)
    pin = ""
    
    if os.name == 'nt':  # Windows
        while True:
            char = msvcrt.getch()
            if char in (b'\r', b'\n'):  # Enter key
                print()  # New line
                break
            elif char == b'\x08':  # Backspace
                if len(pin) > 0:
                    pin = pin[:-1]
                    sys.stdout.write('\b \b')
                    sys.stdout.flush()
            else:
                try:
                    decoded = char.decode('utf-8')
                    if decoded.isdigit():  # Only accept digits
                        pin += decoded
                        sys.stdout.write('*')
                        sys.stdout.flush()
                except:
                    pass
    else:  # Linux/Mac
        fd = sys.stdin.fileno()
        old_settings = termios.tcgetattr(fd)
        try:
            tty.setraw(fd)
            while True:
                char = sys.stdin.read(1)
                if char in ('\r', '\n'):  # Enter key
                    print()
                    break
                elif char == '\x7f':  # Backspace
                    if len(pin) > 0:
                        pin = pin[:-1]
                        sys.stdout.write('\b \b')
                        sys.stdout.flush()
                elif char == '\x03':  # Ctrl+C
                    print()
                    raise KeyboardInterrupt
                elif char.isdigit():  # Only accept digits
                    pin += char
                    sys.stdout.write('*')
                    sys.stdout.flush()
        finally:
            termios.tcsetattr(fd, termios.TCSADRAIN, old_settings)
    
    return pin



def fix_database_schema(conn: sqlite3.Connection) -> None:
    """Fix database schema by removing cvv column"""
    cur = conn.cursor()
    
    try:
        cur.execute("BEGIN IMMEDIATE;")
        
        # Rename old table
        cur.execute("ALTER TABLE cards RENAME TO cards_old;")
        
        # Create new table without cvv
        cur.execute("""
        CREATE TABLE cards (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
            card_number TEXT UNIQUE NOT NULL,
            pin_hash TEXT NOT NULL,
            salt TEXT NOT NULL,
            active INTEGER NOT NULL DEFAULT 1,
            expiry_date TEXT NOT NULL,
            daily_limit INTEGER NOT NULL DEFAULT 5000000,
            failed_attempts INTEGER NOT NULL DEFAULT 0,
            locked_until TEXT,
            created_at TEXT NOT NULL
        );
        """)
        
        # Copy data from old table (excluding cvv)
        cur.execute("""
        INSERT INTO cards (id, account_id, card_number, pin_hash, salt, active,
                          expiry_date, daily_limit, failed_attempts, locked_until, created_at)
        SELECT id, account_id, card_number, pin_hash, salt, active,
               expiry_date, daily_limit, failed_attempts, locked_until, created_at
        FROM cards_old;
        """)
        
        # Drop old table
        cur.execute("DROP TABLE cards_old;")
        
        # Recreate indexes
        cur.execute("CREATE INDEX idx_cards_account_id ON cards(account_id);")
        cur.execute("CREATE INDEX idx_cards_number ON cards(card_number);")
        
        conn.commit()
        log_action("DATABASE_SCHEMA_FIXED", details="Removed cvv column from cards table")
        
    except Exception as e:
        conn.rollback()
        log_action("DATABASE_SCHEMA_FIX_FAILED", details=str(e))
        raise



def ensure_db() -> sqlite3.Connection:
    """Create or connect to database"""
    created = not os.path.exists(DB_FILE)
    conn = sqlite3.connect(DB_FILE, timeout=30)
    conn.execute("PRAGMA journal_mode=WAL;")
    conn.execute("PRAGMA foreign_keys=ON;")
    
    if created:
        init_db(conn)
        log_action("DATABASE_CREATED", details="New database initialized")
    else:
        # Check if schema needs updating
        try:
            cur = conn.cursor()
            cur.execute("PRAGMA table_info(cards);")
            columns = [col[1] for col in cur.fetchall()]
            
            if 'cvv' in columns:
                print("\n⚠ Database schema outdated. Fixing...")
                fix_database_schema(conn)
                print("✓ Database schema updated successfully!\n")
        except Exception as e:
            print(f"Warning: Could not check schema: {e}")
    
    return conn



def init_db(conn: sqlite3.Connection) -> None:
    """Initialize database schema"""
    cur = conn.cursor()
    cur.executescript("""
    CREATE TABLE accounts (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        name TEXT NOT NULL,
        status TEXT NOT NULL DEFAULT 'ACTIVE',
        account_type TEXT NOT NULL DEFAULT 'SAVINGS',
        created_at TEXT NOT NULL
    );
    
    CREATE TABLE cards (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        card_number TEXT UNIQUE NOT NULL,
        pin_hash TEXT NOT NULL,
        salt TEXT NOT NULL,
        active INTEGER NOT NULL DEFAULT 1,
        expiry_date TEXT NOT NULL,
        daily_limit INTEGER NOT NULL DEFAULT 5000000,
        failed_attempts INTEGER NOT NULL DEFAULT 0,
        locked_until TEXT,
        created_at TEXT NOT NULL
    );
    
    CREATE TABLE balances (
        account_id INTEGER PRIMARY KEY REFERENCES accounts(id) ON DELETE CASCADE,
        balance INTEGER NOT NULL
    );
    
    CREATE TABLE transactions (
        id INTEGER PRIMARY KEY AUTOINCREMENT,
        account_id INTEGER NOT NULL REFERENCES accounts(id) ON DELETE CASCADE,
        type TEXT NOT NULL,
        amount INTEGER NOT NULL,
        balance_after INTEGER NOT NULL,
        to_account_id INTEGER REFERENCES accounts(id),
        ref_number TEXT UNIQUE,
        note TEXT,
        created_at TEXT NOT NULL
    );
    
    CREATE INDEX idx_cards_account_id ON cards(account_id);
    CREATE INDEX idx_cards_number ON cards(card_number);
    CREATE INDEX idx_transactions_account_id ON transactions(account_id);
    CREATE INDEX idx_transactions_created_at ON transactions(created_at);
    CREATE INDEX idx_transactions_ref ON transactions(ref_number);
    """)
    conn.commit()



def pbkdf2_hash_pin(pin: str, salt: bytes = None) -> Tuple[str, str]:
    """Hash PIN using PBKDF2-HMAC-SHA256"""
    if salt is None:
        salt = secrets.token_bytes(SALT_BYTES)
    dk = hashlib.pbkdf2_hmac("sha256", pin.encode(), salt, ITERATIONS)
    return binascii.hexlify(dk).decode(), binascii.hexlify(salt).decode()



def verify_pin(stored_hash_hex: str, stored_salt_hex: str, input_pin: str) -> bool:
    """Verify PIN against stored hash"""
    salt = binascii.unhexlify(stored_salt_hex.encode())
    dk = hashlib.pbkdf2_hmac("sha256", input_pin.encode(), salt, ITERATIONS)
    return binascii.hexlify(dk).decode() == stored_hash_hex



def luhn_checksum(num_str: str) -> int:
    """Calculate Luhn checksum"""
    total = 0
    reverse_digits = num_str[::-1]
    for i, ch in enumerate(reverse_digits):
        d = int(ch)
        if i % 2 == 0:
            total += d
        else:
            dbl = d * 2
            total += dbl - 9 if dbl > 9 else dbl
    return total % 10



def generate_card_number(length: int = 16) -> str:
    """Generate valid card number with random prefix"""
    # Randomize first 6 digits (IIN/BIN range for testing: 400000-499999)
    prefix = '4' + ''.join(str(secrets.randbelow(10)) for _ in range(5))
    
    while True:
        body_len = length - len(prefix) - 1
        body = ''.join(str(secrets.randbelow(10)) for _ in range(body_len))
        partial = prefix + body
        for d in range(10):
            candidate = partial + str(d)
            if luhn_checksum(candidate) == 0:
                return candidate



def generate_expiry_date() -> str:
    """Generate card expiry date (5 years from now)"""
    expiry = datetime.now() + timedelta(days=365*5)
    return expiry.strftime("%Y-%m-%d")



# ----------------------
# Bank operations (DB)
# ----------------------
def create_account(conn: sqlite3.Connection, name: str, initial_deposit: Decimal, pin: str) -> Tuple[int, str]:
    """Create new account with card"""
    if not name.strip():
        raise InvalidInputException("Name cannot be empty")
    
    if len(name) > 100:
        raise InvalidInputException("Name too long (max 100 characters)")
    
    if not validate_pin(pin):
        raise InvalidInputException("PIN must be 4-6 digits")
    
    if initial_deposit < 0:
        raise InvalidInputException("Initial deposit cannot be negative")
    
    cur = conn.cursor()
    created_at = now_ts()
    
    cur.execute("BEGIN IMMEDIATE;")
    try:
        # Create account
        cur.execute("INSERT INTO accounts (name, created_at) VALUES (?, ?);", (name, created_at))
        account_id = cur.lastrowid
        
        # Initialize balance (store in paise)
        cur.execute("INSERT INTO balances (account_id, balance) VALUES (?, ?);", 
                   (account_id, to_paise(initial_deposit)))
        
        # Generate and issue card
        card_number = generate_card_number()
        expiry = generate_expiry_date()
        ph, salt = pbkdf2_hash_pin(pin)
        
        cur.execute("""INSERT INTO cards 
                      (account_id, card_number, pin_hash, salt, expiry_date, created_at) 
                      VALUES (?, ?, ?, ?, ?, ?);""",
                   (account_id, card_number, ph, salt, expiry, created_at))
        
        # Record opening transaction
        cur.execute("""INSERT INTO transactions 
                      (account_id, type, amount, balance_after, note, created_at) 
                      VALUES (?, 'OPEN', ?, ?, ?, ?);""",
                   (account_id, to_paise(initial_deposit), to_paise(initial_deposit), 
                    "Account opened", created_at))
        
        conn.commit()
        log_action("ACCOUNT_CREATED", account_id, f"Name: {name}, Card: {card_number}")
        return account_id, card_number
    except Exception as e:
        conn.rollback()
        log_action("ACCOUNT_CREATE_FAILED", details=str(e))
        raise



def cancel_account(conn: sqlite3.Connection, account_id: int, card_number: str, pin: str) -> Decimal:
    """Cancel account and return final balance"""
    cur = conn.cursor()
    
    # Verify PIN
    cur.execute("SELECT pin_hash, salt FROM cards WHERE card_number = ?;", (card_number,))
    row = cur.fetchone()
    
    if not row:
        raise BankException("Card not found")
    
    if not verify_pin(row[0], row[1], pin):
        raise InvalidPINException("Invalid PIN")
    
    cur.execute("BEGIN IMMEDIATE;")
    try:
        # Get final balance
        cur.execute("SELECT balance FROM balances WHERE account_id = ?;", (account_id,))
        final_balance_paise = cur.fetchone()[0]
        final_balance = to_rupees(final_balance_paise)
        
        # Record account closure transaction
        cur.execute("""INSERT INTO transactions 
                      (account_id, type, amount, balance_after, note, created_at) 
                      VALUES (?, 'CLOSE', ?, 0, ?, ?);""",
                   (account_id, final_balance_paise, 
                    f"Account closed. Final balance: {format_currency(final_balance)}", now_ts()))
        
        # Update account status to CLOSED
        cur.execute("UPDATE accounts SET status = 'CLOSED' WHERE id = ?;", (account_id,))
        
        # Deactivate all cards
        cur.execute("UPDATE cards SET active = 0 WHERE account_id = ?;", (account_id,))
        
        # Set balance to zero
        cur.execute("UPDATE balances SET balance = 0 WHERE account_id = ?;", (account_id,))
        
        conn.commit()
        log_action("ACCOUNT_CLOSED", account_id, f"Final balance: {format_currency(final_balance)}")
        return final_balance
        
    except Exception as e:
        conn.rollback()
        log_action("ACCOUNT_CLOSE_FAILED", account_id, str(e))
        raise



def get_account_by_card(conn: sqlite3.Connection, card_number: str) -> Optional[Dict]:
    """Retrieve account info by card number"""
    cur = conn.cursor()
    cur.execute("""SELECT a.id, a.name, a.status, c.id, c.card_number, c.pin_hash, c.salt, 
                         c.active, c.failed_attempts, c.locked_until, c.daily_limit
                   FROM accounts a
                   JOIN cards c ON c.account_id = a.id
                   WHERE c.card_number = ?;""", (card_number,))
    row = cur.fetchone()
    if not row:
        return None
    
    return {
        "account_id": row[0],
        "name": row[1],
        "status": row[2],
        "card_id": row[3],
        "card_number": row[4],
        "pin_hash": row[5],
        "salt": row[6],
        "active": bool(row[7]),
        "failed_attempts": row[8],
        "locked_until": row[9],
        "daily_limit": to_rupees(row[10])
    }



def check_account_locked(conn: sqlite3.Connection, card_number: str) -> bool:
    """Check if account is currently locked"""
    cur = conn.cursor()
    cur.execute("SELECT locked_until FROM cards WHERE card_number = ?;", (card_number,))
    row = cur.fetchone()
    
    if not row or not row[0]:
        return False
    
    locked_until = datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S")
    if datetime.now() < locked_until:
        return True
    
    # Unlock if time has passed
    cur.execute("UPDATE cards SET locked_until = NULL, failed_attempts = 0 WHERE card_number = ?;", 
               (card_number,))
    conn.commit()
    return False



def update_login_attempts(conn: sqlite3.Connection, card_number: str, success: bool) -> None:
    """Update failed login attempts counter"""
    cur = conn.cursor()
    
    if success:
        cur.execute("UPDATE cards SET failed_attempts = 0, locked_until = NULL WHERE card_number = ?;", 
                   (card_number,))
    else:
        # Lock account for 30 minutes after 3 failed attempts
        cur.execute("""
            UPDATE cards 
            SET failed_attempts = failed_attempts + 1,
                locked_until = CASE 
                    WHEN failed_attempts + 1 >= 3 
                    THEN datetime('now', '+30 minutes')
                    ELSE NULL 
                END
            WHERE card_number = ?;
        """, (card_number,))
    
    conn.commit()



def get_balance(conn: sqlite3.Connection, account_id: int) -> Decimal:
    """Get current account balance"""
    cur = conn.cursor()
    cur.execute("SELECT balance FROM balances WHERE account_id = ?;", (account_id,))
    row = cur.fetchone()
    return to_rupees(row[0]) if row else Decimal('0')



def check_daily_limit(conn: sqlite3.Connection, account_id: int, amount: Decimal) -> bool:
    """Check if transaction exceeds daily limit"""
    cur = conn.cursor()
    today = datetime.now().strftime("%Y-%m-%d")
    
    # Sum today's withdrawals and transfers out
    cur.execute("""
        SELECT COALESCE(SUM(amount), 0) 
        FROM transactions 
        WHERE account_id = ? 
        AND type IN ('WITHDRAW', 'TRANSFER_OUT')
        AND DATE(created_at) = ?;
    """, (account_id, today))
    
    today_total = to_rupees(cur.fetchone()[0])
    
    # Get card daily limit
    cur.execute("""
        SELECT c.daily_limit 
        FROM cards c 
        WHERE c.account_id = ? AND c.active = 1 
        LIMIT 1;
    """, (account_id,))
    
    row = cur.fetchone()
    daily_limit = to_rupees(row[0]) if row else Decimal('50000')
    
    return (today_total + amount) <= daily_limit



def add_transaction_and_update_balance(conn: sqlite3.Connection, account_id: int, 
                                       ttype: str, amount: Decimal, 
                                       note: Optional[str] = None,
                                       to_account: Optional[int] = None,
                                       ref_number: Optional[str] = None) -> Decimal:
    """Add transaction and update balance atomically"""
    if not validate_amount(amount):
        raise InvalidInputException("Invalid transaction amount")
    
    cur = conn.cursor()
    cur.execute("BEGIN IMMEDIATE;")
    
    try:
        # Get current balance with row lock
        cur.execute("SELECT balance FROM balances WHERE account_id = ?;", (account_id,))
        row = cur.fetchone()
        
        if not row:
            raise BankException("Account not found")
        
        balance_paise = row[0]
        balance = to_rupees(balance_paise)
        
        # Check daily limit for withdrawals
        if ttype in ('WITHDRAW', 'TRANSFER_OUT'):
            if not check_daily_limit(conn, account_id, amount):
                raise DailyLimitExceededException(
                    f"Transaction of {format_currency(amount)} exceeds daily limit"
                )
        
        # Calculate new balance
        if ttype in ('WITHDRAW', 'TRANSFER_OUT'):
            if amount > balance:
                raise InsufficientFundsException(
                    f"Insufficient funds. Balance: {format_currency(balance)}, Requested: {format_currency(amount)}"
                )
            new_balance = balance - amount
        elif ttype in ('DEPOSIT', 'TRANSFER_IN', 'OPEN'):
            new_balance = balance + amount
        else:
            raise BankException(f"Unknown transaction type: {ttype}")
        
        # Update balance
        cur.execute("UPDATE balances SET balance = ? WHERE account_id = ?;", 
                   (to_paise(new_balance), account_id))
        
        # Record transaction
        cur.execute("""INSERT INTO transactions 
                      (account_id, type, amount, balance_after, to_account_id, ref_number, note, created_at) 
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?);""",
                   (account_id, ttype, to_paise(amount), to_paise(new_balance), 
                    to_account, ref_number, note, now_ts()))
        
        conn.commit()
        log_action(ttype, account_id, f"Amount: {format_currency(amount)}, New balance: {format_currency(new_balance)}")
        return new_balance
        
    except Exception as e:
        conn.rollback()
        log_action(f"{ttype}_FAILED", account_id, str(e))
        raise



def transfer_money(conn: sqlite3.Connection, from_account: int, to_card: str, 
                   amount: Decimal) -> str:
    """Transfer money to another card number"""
    if not validate_amount(amount):
        raise InvalidInputException("Invalid transfer amount")
    
    # Get recipient account from card number
    cur = conn.cursor()
    cur.execute("SELECT account_id FROM cards WHERE card_number = ?;", (to_card,))
    row = cur.fetchone()
    if not row:
        raise BankException("Recipient card not found")
    
    to_account = row[0]
    
    if from_account == to_account:
        raise InvalidInputException("Cannot transfer to same account")
    
    # Generate reference number
    ref_number = f"TXN{secrets.token_hex(8).upper()}"
    
    cur.execute("BEGIN IMMEDIATE;")
    try:
        # Debit from sender
        cur.execute("SELECT balance FROM balances WHERE account_id = ?;", (from_account,))
        from_bal_paise = cur.fetchone()[0]
        from_bal = to_rupees(from_bal_paise)
        
        if amount > from_bal:
            raise InsufficientFundsException(
                f"Insufficient balance for transfer. Available: {format_currency(from_bal)}"
            )
        
        # Check daily limit
        if not check_daily_limit(conn, from_account, amount):
            raise DailyLimitExceededException("Transfer exceeds daily limit")
        
        # Credit to receiver
        cur.execute("SELECT balance FROM balances WHERE account_id = ?;", (to_account,))
        to_bal_paise = cur.fetchone()[0]
        to_bal = to_rupees(to_bal_paise)
        
        # Update balances
        new_from_bal = from_bal - amount
        new_to_bal = to_bal + amount
        
        cur.execute("UPDATE balances SET balance = ? WHERE account_id = ?;", 
                   (to_paise(new_from_bal), from_account))
        cur.execute("UPDATE balances SET balance = ? WHERE account_id = ?;", 
                   (to_paise(new_to_bal), to_account))
        
        # Record transactions
        ts = now_ts()
        cur.execute("""INSERT INTO transactions 
                      (account_id, type, amount, balance_after, to_account_id, ref_number, note, created_at) 
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?);""",
                   (from_account, "TRANSFER_OUT", to_paise(amount), to_paise(new_from_bal), 
                    to_account, ref_number, f"Transfer to card {to_card}", ts))
        
        cur.execute("""INSERT INTO transactions 
                      (account_id, type, amount, balance_after, to_account_id, ref_number, note, created_at) 
                      VALUES (?, ?, ?, ?, ?, ?, ?, ?);""",
                   (to_account, "TRANSFER_IN", to_paise(amount), to_paise(new_to_bal), 
                    from_account, ref_number, f"Transfer from account {from_account}", ts))
        
        conn.commit()
        log_action("TRANSFER", from_account, 
                  f"To: {to_account}, Amount: {format_currency(amount)}, Ref: {ref_number}")
        return ref_number
        
    except Exception as e:
        conn.rollback()
        log_action("TRANSFER_FAILED", from_account, str(e))
        raise



def mini_statement(conn: sqlite3.Connection, account_id: int, n: int = 10) -> List[Tuple]:
    """Get last N transactions"""
    cur = conn.cursor()
    cur.execute("""SELECT created_at, type, amount, balance_after, note, ref_number 
                   FROM transactions 
                   WHERE account_id = ? 
                   ORDER BY id DESC 
                   LIMIT ?;""", (account_id, n))
    return cur.fetchall()



def generate_statement(conn: sqlite3.Connection, account_id: int, 
                       start_date: str, end_date: str, filename: str) -> str:
    """Generate account statement as CSV"""
    cur = conn.cursor()
    cur.execute("""
        SELECT created_at, type, amount, balance_after, note, ref_number
        FROM transactions
        WHERE account_id = ?
        AND DATE(created_at) BETWEEN ? AND ?
        ORDER BY created_at DESC;
    """, (account_id, start_date, end_date))
    
    rows = cur.fetchall()
    
    with open(filename, 'w', newline='') as f:
        writer = csv.writer(f)
        writer.writerow(['Date', 'Type', 'Amount (₹)', 'Balance (₹)', 'Note', 'Reference'])
        
        for row in rows:
            created_at, ttype, amount, balance_after, note, ref_number = row
            writer.writerow([
                created_at,
                ttype,
                f"{to_rupees(amount):.2f}",
                f"{to_rupees(balance_after):.2f}",
                note or '',
                ref_number or ''
            ])
    
    log_action("STATEMENT_GENERATED", account_id, f"File: {filename}, Period: {start_date} to {end_date}")
    return filename



def change_pin(conn: sqlite3.Connection, card_number: str, old_pin: str, new_pin: str) -> None:
    """Change card PIN"""
    if not validate_pin(new_pin):
        raise InvalidInputException("New PIN must be 4-6 digits")
    
    cur = conn.cursor()
    cur.execute("SELECT pin_hash, salt FROM cards WHERE card_number = ?;", (card_number,))
    row = cur.fetchone()
    
    if not row:
        raise BankException("Card not found")
    
    if not verify_pin(row[0], row[1], old_pin):
        raise InvalidPINException("Old PIN incorrect")
    
    new_hash, new_salt = pbkdf2_hash_pin(new_pin)
    cur.execute("UPDATE cards SET pin_hash = ?, salt = ? WHERE card_number = ?;", 
               (new_hash, new_salt, card_number))
    conn.commit()
    
    log_action("PIN_CHANGED", details=f"Card: {card_number}")



# ----------------------
# ML Helper Functions
# ----------------------
def get_all_transactions_for_ml(conn: sqlite3.Connection) -> List[Dict]:
    """Get all transactions for ML training"""
    cur = conn.cursor()
    cur.execute("""
        SELECT account_id, type, amount, balance_after, created_at, note
        FROM transactions
        ORDER BY created_at DESC
        LIMIT 1000;
    """)
    
    transactions = []
    for row in cur.fetchall():
        transactions.append({
            'account_id': row[0],
            'type': row[1],
            'amount': row[2],
            'balance_after': row[3],
            'created_at': row[4],
            'note': row[5] or ''
        })
    
    return transactions



def get_account_transactions_for_ml(conn: sqlite3.Connection, account_id: int) -> List[Dict]:
    """Get account transactions for ML analysis"""
    cur = conn.cursor()
    cur.execute("""
        SELECT type, amount, balance_after, created_at, note
        FROM transactions
        WHERE account_id = ?
        ORDER BY created_at DESC;
    """, (account_id,))
    
    transactions = []
    for row in cur.fetchall():
        transactions.append({
            'type': row[0],
            'amount': row[1],
            'balance_after': row[2],
            'created_at': row[3],
            'note': row[4] or ''
        })
    
    return transactions


# Note: Terminal UI functions (clear, startup_menu, create_account_flow, etc.) 
# are kept in the original file but not executed when imported as a module.
# They can still be used if you want to run this file standalone for testing.