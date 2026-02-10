"""
Flask web application for ShoeShop
"""
from flask import Flask, render_template, request, jsonify, session, redirect, url_for
import db
import os

app = Flask(__name__)
app.secret_key = os.urandom(24)  # Change this to a secure secret key in production

# Initialize database schema on startup
try:
    db._ensure_schema()
except Exception as e:
    print(f"Database initialization warning: {e}")

@app.route('/')
def index():
    """Redirect to login page"""
    if 'user' in session:
        return redirect(url_for('dashboard'))
    return redirect(url_for('login'))

@app.route('/login')
def login():
    """Login page"""
    if 'user' in session:
        return redirect(url_for('dashboard'))
    return render_template('login.html')

@app.route('/api/login', methods=['POST'])
def api_login():
    """API endpoint for login"""
    data = request.get_json()
    email_or_phone = data.get('emailOrPhone', '').strip()
    password = data.get('password', '').strip()

    if not email_or_phone or not password:
        return jsonify({'success': False, 'message': 'Please fill in all fields'}), 400

    # For now, treat email_or_phone as username
    # In production, you might want to support both email and phone
    username = email_or_phone

    try:
        success, user_info = db.authenticate(username, password)
        
        if success:
            session['user'] = {
                'username': user_info.get('username'),
                'id': user_info.get('id')
            }
            return jsonify({
                'success': True,
                'message': 'Login successful',
                'user': session['user']
            })
        else:
            return jsonify({
                'success': False,
                'message': 'Invalid username or password'
            }), 401
    except Exception as e:
        print(f"Login error: {e}")
        return jsonify({
            'success': False,
            'message': 'An error occurred. Please try again.'
        }), 500

@app.route('/api/signup', methods=['POST'])
def api_signup():
    """API endpoint for user registration"""
    data = request.get_json()
    name = data.get('name', '').strip()
    email = data.get('email', '').strip()
    password = data.get('password', '').strip()

    if not name or not email or not password:
        return jsonify({'success': False, 'message': 'Please fill in all fields'}), 400

    if len(password) < 6:
        return jsonify({'success': False, 'message': 'Password must be at least 6 characters'}), 400

    try:
        # Use email as username for now
        with db._get_conn() as conn:
            cur = conn.cursor()
            # Check if username already exists
            cur.execute("SELECT id FROM users WHERE username = ?", (email,))
            if cur.fetchone():
                return jsonify({
                    'success': False,
                    'message': 'Username already exists'
                }), 400
            
            # Insert new user
            cur.execute(
                "INSERT INTO users (username, password) VALUES (?, ?)",
                (email, password)
            )
            conn.commit()
            
            return jsonify({
                'success': True,
                'message': 'Account created successfully! Please login.'
            })
    except Exception as e:
        print(f"Signup error: {e}")
        return jsonify({
            'success': False,
            'message': 'An error occurred. Please try again.'
        }), 500

@app.route('/dashboard')
def dashboard():
    """Dashboard page (protected)"""
    if 'user' not in session:
        return redirect(url_for('login'))
    return render_template('dashboard.html', user=session['user'])

@app.route('/api/logout', methods=['POST'])
def api_logout():
    """API endpoint for logout"""
    session.pop('user', None)
    return jsonify({'success': True, 'message': 'Logged out successfully'})

@app.route('/api/products', methods=['GET'])
def api_products():
    """API endpoint to get products"""
    if 'user' not in session:
        return jsonify({'success': False, 'message': 'Unauthorized'}), 401
    
    try:
        products = db.get_products()
        return jsonify({'success': True, 'products': products})
    except Exception as e:
        print(f"Error fetching products: {e}")
        return jsonify({'success': False, 'message': 'Error fetching products'}), 500

if __name__ == '__main__':
    app.run(debug=True, port=5000)

