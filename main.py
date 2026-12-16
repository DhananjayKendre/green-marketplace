from flask import Flask, render_template, request, redirect, url_for, flash, session
from flask_sqlalchemy import SQLAlchemy
import os
from werkzeug.security import generate_password_hash, check_password_hash

app = Flask(__name__)

@app.after_request
def add_cache_headers(response):
    if request.path.startswith('/static'):
        response.headers['Cache-Control'] = 'public, max-age=2592000'
    return response
app.secret_key = os.environ.get("SESSION_SECRET", "dev-key-for-testing")

app.config["SQLALCHEMY_DATABASE_URI"] = os.environ.get("DATABASE_URL", "sqlite:///ecommerce.db")
app.config["SQLALCHEMY_TRACK_MODIFICATIONS"] = False
db = SQLAlchemy(app)

class Product(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    price = db.Column(db.Float, nullable=False)
    description = db.Column(db.Text, nullable=True)
    image_url = db.Column(db.String(200), nullable=True)

class User(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    name = db.Column(db.String(100), nullable=False)
    email = db.Column(db.String(100), nullable=False, unique=True)
    password_hash = db.Column(db.String(256), nullable=False)
    
    def set_password(self, password):
        self.password_hash = generate_password_hash(password)
        
    def check_password(self, password):
        return check_password_hash(self.password_hash, password)

class CartItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    
    user = db.relationship('User', backref=db.backref('cart_items', lazy=True))
    product = db.relationship('Product', backref=db.backref('cart_items', lazy=True))

class Order(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    user_id = db.Column(db.Integer, db.ForeignKey('user.id'), nullable=False)
    date_ordered = db.Column(db.DateTime, server_default=db.func.now())
    total_price = db.Column(db.Float, nullable=False)
    
    user = db.relationship('User', backref=db.backref('orders', lazy=True))
    items = db.relationship('OrderItem', backref='order', lazy=True, cascade="all, delete-orphan")

class OrderItem(db.Model):
    id = db.Column(db.Integer, primary_key=True)
    order_id = db.Column(db.Integer, db.ForeignKey('order.id'), nullable=False)
    product_id = db.Column(db.Integer, db.ForeignKey('product.id'), nullable=False)
    quantity = db.Column(db.Integer, default=1)
    price = db.Column(db.Float, nullable=False)
    
    product = db.relationship('Product')

with app.app_context():
    db.create_all()
    
    if Product.query.count() == 0:
        initial_products = [
            Product(name="Smartphone", price=799, description="Latest smartphone with advanced features"),
            Product(name="Laptop", price=1299, description="High-performance laptop for work and gaming"),
            Product(name="Headphones", price=199, description="Noise-cancelling wireless headphones"),
            Product(name="Tablet", price=499, description="Lightweight tablet with stunning display"),
            Product(name="Smartwatch", price=249, description="Feature-rich smartwatch with health tracking"),
            Product(name="Gaming Console", price=399, description="Next-gen gaming console for immersive gameplay"),
            Product(name="Camera", price=599, description="Professional digital camera with 4K video"),
            Product(name="External Hard Drive", price=129, description="1TB portable storage solution"),
            Product(name="Bluetooth Speaker", price=79, description="Waterproof portable Bluetooth speaker"),
            Product(name="Wireless Earbuds", price=149, description="True wireless earbuds with long battery life")
        ]
        
        for product in initial_products:
            db.session.add(product)
        
        db.session.commit()

def get_cart_items():
    """Get cart items for the current user, optimized for carbon efficiency"""
    if 'user_id' in session:
        return CartItem.query.filter_by(user_id=session['user_id']).join(
            Product, CartItem.product_id == Product.id
        ).with_entities(
            CartItem.id, CartItem.quantity, CartItem.product_id, 
            Product.name, Product.price, Product.description
        ).all()
    else:
        return []

def get_cart_total():
    """Calculate the total price of items in the cart - carbon-efficient version"""
    if 'user_id' in session:
        result = db.session.query(
            db.func.sum(Product.price * CartItem.quantity)
        ).join(
            CartItem, Product.id == CartItem.product_id
        ).filter(
            CartItem.user_id == session['user_id']
        ).scalar()
        
        return result or 0
    else:
        return 0

@app.route('/')
@app.route('/page/<int:page>')
def home(page=1):
    per_page = 6 
    products = Product.query.paginate(page=page, per_page=per_page, error_out=False)
    return render_template('index.html', products=products, cart_total=get_cart_total())

@app.route('/register', methods=['GET', 'POST'])
def register():
    if request.method == 'POST':
        name = request.form.get('name')
        email = request.form.get('email')
        password = request.form.get('password')
        
        existing_user = User.query.filter_by(email=email).first()
        if existing_user:
            flash('Email already registered. Please log in.')
            return redirect(url_for('login'))
        
        user = User(name=name, email=email)
        user.set_password(password)
        
        db.session.add(user)
        db.session.commit()
        
        flash('Registration successful! Please log in.')
        return redirect(url_for('login'))
    
    return render_template('register.html')

@app.route('/login', methods=['GET', 'POST'])
def login():
    if request.method == 'POST':
        email = request.form.get('email')
        password = request.form.get('password')
        
        user = User.query.filter_by(email=email).first()
        
        if user and user.check_password(password):
            session['user_id'] = user.id
            session['user_name'] = user.name
            
            if 'pending_product_id' in session:
                product_id = session.pop('pending_product_id')
                product = Product.query.get(product_id)
                
                if product:
                    cart_item = CartItem.query.filter_by(
                        user_id=user.id,
                        product_id=product_id
                    ).first()
                    
                    if cart_item:
                        cart_item.quantity += 1
                    else:
                        cart_item = CartItem(user_id=user.id, product_id=product_id)
                        db.session.add(cart_item)
                    
                    db.session.commit()
                    flash(f'{product.name} added to your cart.')
                    return redirect(url_for('cart'))
            
            if 'cart' in session:
                session.pop('cart', None)
            
            flash(f'Welcome back, {user.name}!')
            
            next_page = request.args.get('next')
            if next_page == 'checkout':
                return redirect(url_for('cart'))
            return redirect(url_for('home'))
        else:
            flash('Invalid email or password. Please try again.')
    
    next_page = request.args.get('next', '')
    return render_template('login.html', next=next_page)

@app.route('/logout')
def logout():
    session.pop('user_id', None)
    session.pop('user_name', None)
    flash('You have been logged out.')
    return redirect(url_for('home'))

@app.route('/add_to_cart/<int:product_id>')
def add_to_cart(product_id):
    if 'user_id' not in session:
        flash('Please log in to add products to your cart.')
        session['pending_product_id'] = product_id
        return redirect(url_for('login'))
    
    product = Product.query.get_or_404(product_id)
    
    cart_item = CartItem.query.filter_by(
        user_id=session['user_id'],
        product_id=product_id
    ).first()
    
    if cart_item:
        cart_item.quantity += 1
    else:
        cart_item = CartItem(user_id=session['user_id'], product_id=product_id)
        db.session.add(cart_item)
    
    db.session.commit()
    flash(f'{product.name} added to your cart.')
    return redirect(url_for('home'))

@app.route('/cart')
def cart():
    # Require login to view cart
    if 'user_id' not in session:
        flash('Please log in to access your cart.')
        return redirect(url_for('login'))
        
    cart_items = get_cart_items()
    total = get_cart_total()
    
    return render_template('cart.html', cart_items=cart_items, total=total)

@app.route('/remove_from_cart/<int:item_id>')
def remove_from_cart(item_id):
    # Require login for cart operations
    if 'user_id' not in session:
        flash('Please log in to access your cart.')
        return redirect(url_for('login'))
    
    cart_item = CartItem.query.get_or_404(item_id)
    
    # Ensure the item belongs to the current user
    if cart_item.user_id != session['user_id']:
        flash('You cannot remove this item.')
        return redirect(url_for('cart'))
    
    db.session.delete(cart_item)
    db.session.commit()
    
    flash('Item removed from your cart.')
    return redirect(url_for('cart'))

@app.route('/update_quantity/<int:item_id>', methods=['POST'])
def update_quantity(item_id):
    # Require login for cart operations
    if 'user_id' not in session:
        flash('Please log in to access your cart.')
        return redirect(url_for('login'))
    
    quantity = int(request.form.get('quantity', 1))
    cart_item = CartItem.query.get_or_404(item_id)
    
    # Ensure the item belongs to the current user
    if cart_item.user_id != session['user_id']:
        flash('You cannot update this item.')
        return redirect(url_for('cart'))
    
    if quantity <= 0:
        db.session.delete(cart_item)
    else:
        cart_item.quantity = quantity
    
    db.session.commit()
    flash('Cart updated.')
    return redirect(url_for('cart'))

@app.route('/checkout', methods=['GET', 'POST'])
def checkout():
    if 'user_id' not in session:
        return redirect(url_for('login', next='checkout'))
    
    cart_items = get_cart_items()
    
    if not cart_items:
        flash('Your cart is empty.')
        return redirect(url_for('cart'))
    
    if request.method == 'POST':
        total = get_cart_total()
        
        order = Order(user_id=session['user_id'], total_price=total)
        db.session.add(order)
        db.session.flush()  
        
        for item in cart_items:
            product_id = item.product_id
            quantity = item.quantity
            price = item.price
                
            order_item = OrderItem(
                order_id=order.id,
                product_id=product_id,
                quantity=quantity,
                price=price
            )
            db.session.add(order_item)
        
        if 'user_id' in session:
            db_cart_items = CartItem.query.filter_by(user_id=session['user_id']).all()
            for item in db_cart_items:
                db.session.delete(item)
        
        db.session.commit()
        
        flash('Order completed successfully! Thank you for your purchase.')
        return redirect(url_for('order_confirmation', order_id=order.id))
    
    total = get_cart_total()
    return render_template('checkout.html', cart_items=cart_items, total=total)

@app.route('/order_confirmation/<int:order_id>')
def order_confirmation(order_id):
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    order = Order.query.get_or_404(order_id)
    
    # Ensure the order belongs to the current user
    if order.user_id != session['user_id']:
        flash('You cannot view this order.')
        return redirect(url_for('home'))
    
    return render_template('order_confirmation.html', order=order)

@app.route('/orders')
def orders():
    if 'user_id' not in session:
        return redirect(url_for('login'))
    
    user_orders = Order.query.filter_by(user_id=session['user_id']).order_by(Order.date_ordered.desc()).all()
    return render_template('orders.html', orders=user_orders)

@app.route('/product/<int:product_id>')
def product_detail(product_id):
    product = Product.query.get_or_404(product_id)
    return render_template('product_detail.html', product=product)

@app.route('/carbon-efficiency')
def carbon_efficiency():
    """Route to display information about carbon efficiency features"""
    return render_template('carbon_efficiency.html')

if __name__ == '__main__':
    app.run(host='0.0.0.0', port=5000, debug=True))