# АВТОРИЗАЦИЯ: ВХОД, РЕГИСТРАЦИЯ, ВЫХОД
from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_user, logout_user, login_required, current_user
from werkzeug.security import generate_password_hash, check_password_hash
from models import query_db, execute_db

auth_bp = Blueprint('auth', __name__, url_prefix='/auth')

# КЛАСС ПОЛЬЗОВАТЕЛЯ ДЛЯ FLASK-LOGIN
class User:
    def __init__(self, user_data):
        self.id = user_data['id']
        self.username = user_data['username']
        self.email = user_data['email']
        self.is_admin = user_data.get('is_admin', False)
        self.first_name = user_data.get('first_name', '')
        self.last_name = user_data.get('last_name', '')
    
    def is_authenticated(self): return True
    def is_active(self): return True
    def is_anonymous(self): return False
    def get_id(self): return str(self.id)

# ==================== СТРАНИЦА ВХОДА ====================
@auth_bp.route('/login', methods=['GET', 'POST'])
def login():
    # Если уже залогинен — на дашборд
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        password = request.form.get('password')
        remember = 'remember' in request.form
        
        # Поиск пользователя в БД
        user_data = query_db("SELECT * FROM users WHERE username = %s", [username], one=True)
        
        # Проверка пароля (хешированного)
        if user_data and check_password_hash(user_data['password_hash'], password):
            user = User(user_data)
            login_user(user, remember=remember)
            
            # Обновляем время последнего визита
            execute_db("UPDATE users SET last_seen = NOW() WHERE id = %s", [user_data['id']])
            
            # Редирект на запрошенную страницу или дашборд
            next_page = request.args.get('next')
            if next_page:
                return redirect(next_page)
            return redirect(url_for('dashboard'))
        else:
            flash('Неверное имя пользователя или пароль', 'danger')
    
    return render_template('auth/login.html')

# ==================== СТРАНИЦА РЕГИСТРАЦИИ ====================
@auth_bp.route('/register', methods=['GET', 'POST'])
def register():
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    
    if request.method == 'POST':
        username = request.form.get('username')
        email = request.form.get('email')
        password = request.form.get('password')
        first_name = request.form.get('first_name', '')
        last_name = request.form.get('last_name', '')
        
        # Проверка на существующего пользователя
        existing = query_db(
            "SELECT * FROM users WHERE username = %s OR email = %s", 
            [username, email], one=True
        )
        if existing:
            flash('Пользователь с таким именем или email уже существует', 'danger')
            return redirect(url_for('auth.register'))
        
        # Хеширование пароля
        password_hash = generate_password_hash(password)
        
        # Сохранение в БД
        execute_db("""
            INSERT INTO users (username, email, password_hash, first_name, last_name)
            VALUES (%s, %s, %s, %s, %s)
        """, [username, email, password_hash, first_name, last_name])
        
        flash('Регистрация успешна! Теперь войдите', 'success')
        return redirect(url_for('auth.login'))
    
    return render_template('auth/register.html')

# ==================== ВЫХОД ИЗ СИСТЕМЫ ====================
@auth_bp.route('/logout')
@login_required
def logout():
    logout_user()
    flash('Вы вышли из системы', 'info')
    return redirect(url_for('auth.login'))