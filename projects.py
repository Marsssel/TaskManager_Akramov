from flask import Blueprint, render_template, redirect, url_for, request, flash
from flask_login import login_required, current_user
from models import query_db, execute_db

# Создаём blueprint для проектов с префиксом /projects
projects_bp = Blueprint('projects', __name__, url_prefix='/projects')

# ==================== СПИСОК ПРОЕКТОВ ====================
@projects_bp.route('/')
@login_required
def list_projects():
    """
    Показывает список проектов.
    - Админ видит все проекты
    - Обычный пользователь видит только свои (где он создатель)
    """
    # Проверка: не заблокирован ли пользователь
    perm = query_db("SELECT is_blocked FROM user_permissions WHERE user_id = %s", [current_user.id], one=True)
    if perm and perm['is_blocked']:
        flash('Ваш аккаунт заблокирован', 'danger')
        return redirect(url_for('dashboard'))
    
    if current_user.is_admin:
        # Админ: все проекты с количеством задач и выполненных задач
        projects = query_db("""
            SELECT p.*, 
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id AND is_active = TRUE) as tasks_count,
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id AND status = 'done' AND is_active = TRUE) as tasks_done,
                   creator.username as manager_name,
                   creator.first_name as manager_first_name,
                   creator.last_name as manager_last_name
            FROM projects p
            LEFT JOIN users creator ON p.created_by = creator.id
            WHERE p.is_active = TRUE
            ORDER BY p.created_at DESC
        """)
    else:
        # Обычный пользователь: только свои проекты (где он создатель)
        projects = query_db("""
            SELECT p.*, 
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id AND is_active = TRUE) as tasks_count,
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id AND status = 'done' AND is_active = TRUE) as tasks_done,
                   creator.username as manager_name,
                   creator.first_name as manager_first_name,
                   creator.last_name as manager_last_name
            FROM projects p
            LEFT JOIN users creator ON p.created_by = creator.id
            WHERE p.is_active = TRUE AND p.created_by = %s
            ORDER BY p.created_at DESC
        """, [current_user.id])
    
    return render_template('projects/list.html', projects=projects)

# ==================== СОЗДАНИЕ ПРОЕКТА ====================
@projects_bp.route('/create', methods=['GET', 'POST'])
@login_required
def create_project():
    """
    Создание нового проекта.
    Проверяет права на создание (can_create_projects).
    """
    # Проверка прав на создание проектов
    perm = query_db("""
        SELECT can_create_projects, is_blocked 
        FROM user_permissions 
        WHERE user_id = %s
    """, [current_user.id], one=True)
    
    if perm and perm['is_blocked']:
        flash('Ваш аккаунт заблокирован. Обратитесь к администратору.', 'danger')
        return redirect(url_for('dashboard'))
    
    if perm and perm['can_create_projects'] == False:
        flash('У вас нет прав на создание проектов', 'danger')
        return redirect(url_for('projects.list_projects'))
    
    if request.method == 'POST':
        name = request.form['name']
        code = request.form.get('code') or None
        description = request.form.get('description', '')
        start_date = request.form.get('start_date') or None
        end_date = request.form.get('end_date') or None
        priority = request.form.get('priority', 2)
        
        # Сохраняем проект в БД
        execute_db("""
            INSERT INTO projects (name, code, description, start_date, end_date, priority, created_by)
            VALUES (%s, %s, %s, %s, %s, %s, %s)
        """, [name, code, description, start_date, end_date, priority, current_user.id])
        
        flash('✅ Проект успешно создан', 'success')
        return redirect(url_for('projects.list_projects'))
    
    # Для формы: список пользователей (для выбора, но руководителя убрали)
    users = query_db("SELECT id, username, first_name, last_name FROM users WHERE is_active = TRUE ORDER BY username")
    return render_template('projects/form.html', users=users)

# ==================== ПРОСМОТР ПРОЕКТА ====================
@projects_bp.route('/<int:id>')
@login_required
def view_project(id):
    """
    Просмотр конкретного проекта и его задач.
    Доступ: админ или создатель проекта.
    """
    # Проверка блокировки
    perm = query_db("SELECT is_blocked FROM user_permissions WHERE user_id = %s", [current_user.id], one=True)
    if perm and perm['is_blocked']:
        flash('Ваш аккаунт заблокирован', 'danger')
        return redirect(url_for('dashboard'))
    
    # Получаем информацию о проекте
    project = query_db("""
        SELECT p.*, 
               creator.username as creator_name, 
               creator.first_name as creator_first_name, 
               creator.last_name as creator_last_name
        FROM projects p
        LEFT JOIN users creator ON p.created_by = creator.id
        WHERE p.id = %s
    """, [id], one=True)
    
    if not project:
        flash('Проект не найден', 'danger')
        return redirect(url_for('projects.list_projects'))
    
    # Проверка прав доступа: только админ или создатель
    if not current_user.is_admin and project['created_by'] != current_user.id:
        flash('Нет прав на просмотр этого проекта', 'danger')
        return redirect(url_for('projects.list_projects'))
    
    # Получаем задачи этого проекта
    tasks = query_db("""
        SELECT t.*, 
               assignee.username as assignee_name,
               creator.username as creator_name
        FROM tasks t
        LEFT JOIN users assignee ON t.assigned_to = assignee.id
        LEFT JOIN users creator ON t.created_by = creator.id
        WHERE t.project_id = %s AND t.is_active = TRUE
        ORDER BY t.deadline NULLS LAST
    """, [id])
    
    return render_template('projects/view.html', 
                         project=project,
                         tasks=tasks)