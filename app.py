# ГЛАВНЫЙ ФАЙЛ ПРИЛОЖЕНИЯ
# Обрабатывает маршруты: дашборд, профиль, уведомления, вложения, календарь, структура, админка, AI-ассистент

from flask import Flask, render_template, redirect, url_for, request, flash, jsonify, send_file
from flask_login import LoginManager, login_required, current_user
from config import Config
from models import init_db, query_db, execute_db
from datetime import datetime
from utils.notifications import get_user_notifications, get_unread_count, mark_all_as_read
import os
from werkzeug.utils import secure_filename
from io import BytesIO
from openpyxl import Workbook

app = Flask(__name__)
app.config.from_object(Config)
app.config['SECRET_KEY'] = Config.SECRET_KEY

# ==================== НАСТРОЙКИ ЗАГРУЗКИ ФАЙЛОВ ====================
UPLOAD_FOLDER = 'uploads'
ALLOWED_EXTENSIONS = {'png', 'jpg', 'jpeg', 'gif', 'pdf', 'doc', 'docx', 'xls', 'xlsx', 'txt', 'zip'}

if not os.path.exists(UPLOAD_FOLDER):
    os.makedirs(UPLOAD_FOLDER)

def allowed_file(filename):
    """Проверка расширения файла"""
    return '.' in filename and filename.rsplit('.', 1)[1].lower() in ALLOWED_EXTENSIONS

# ==================== ИНИЦИАЛИЗАЦИЯ LOGINMANAGER ====================
login_manager = LoginManager()
login_manager.init_app(app)
login_manager.login_view = 'auth.login'
login_manager.login_message = 'Пожалуйста, войдите для доступа к этой странице'

# ==================== РЕГИСТРАЦИЯ BLUEPRINT ====================
from views.auth import auth_bp
from views.projects import projects_bp
from views.tasks import tasks_bp

app.register_blueprint(auth_bp)
app.register_blueprint(projects_bp)
app.register_blueprint(tasks_bp)

# ==================== ИНИЦИАЛИЗАЦИЯ БАЗЫ ДАННЫХ ====================
init_db()

# Класс пользователя для Flask-Login (берём из auth.py)
from views.auth import User

@login_manager.user_loader
def load_user(user_id):
    """Загрузка пользователя по ID для сессии"""
    user_data = query_db("SELECT * FROM users WHERE id = %s", [user_id], one=True)
    return User(user_data) if user_data else None

# ==================== ГЛАВНАЯ СТРАНИЦА ====================
@app.route('/')
def index():
    """Перенаправление на дашборд или страницу входа"""
    if current_user.is_authenticated:
        return redirect(url_for('dashboard'))
    return redirect(url_for('auth.login'))

# ==================== ДАШБОРД ====================
@app.route('/dashboard')
def dashboard():
    """Главная страница с статистикой и последними задачами"""
    if not current_user.is_authenticated:
        return redirect(url_for('auth.login'))
    
    if current_user.is_admin:
        # АДМИН: статистика по всем задачам
        my_tasks = query_db("""
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status = 'new' THEN 1 ELSE 0 END) as new,
                SUM(CASE WHEN status = 'assigned' THEN 1 ELSE 0 END) as assigned,
                SUM(CASE WHEN status = 'in_progress' THEN 1 ELSE 0 END) as in_progress,
                SUM(CASE WHEN status = 'review' THEN 1 ELSE 0 END) as review,
                SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END) as done,
                SUM(CASE WHEN deadline < NOW() AND status NOT IN ('done', 'cancelled') THEN 1 ELSE 0 END) as overdue
            FROM tasks
            WHERE is_active = TRUE
        """, one=True)
        
        # Последние 5 задач (все)
        recent_tasks = query_db("""
            SELECT t.*, p.name as project_name,
                   assignee.username as assignee_name
            FROM tasks t
            LEFT JOIN projects p ON t.project_id = p.id
            LEFT JOIN users assignee ON t.assigned_to = assignee.id
            WHERE t.is_active = TRUE
            ORDER BY t.created_at DESC
            LIMIT 5
        """)
    else:
        # ОБЫЧНЫЙ ПОЛЬЗОВАТЕЛЬ: только его задачи
        my_tasks = query_db("""
            SELECT 
                COUNT(*) as total,
                SUM(CASE WHEN status = 'new' THEN 1 ELSE 0 END) as new,
                SUM(CASE WHEN status = 'assigned' THEN 1 ELSE 0 END) as assigned,
                SUM(CASE WHEN status = 'in_progress' THEN 1 ELSE 0 END) as in_progress,
                SUM(CASE WHEN status = 'review' THEN 1 ELSE 0 END) as review,
                SUM(CASE WHEN status = 'done' THEN 1 ELSE 0 END) as done,
                SUM(CASE WHEN deadline < NOW() AND status NOT IN ('done', 'cancelled') THEN 1 ELSE 0 END) as overdue
            FROM tasks
            WHERE assigned_to = %s AND is_active = TRUE
        """, [current_user.id], one=True)
        
        # Последние 5 задач пользователя
        recent_tasks = query_db("""
            SELECT t.*, p.name as project_name,
                   assignee.username as assignee_name
            FROM tasks t
            LEFT JOIN projects p ON t.project_id = p.id
            LEFT JOIN users assignee ON t.assigned_to = assignee.id
            WHERE (t.assigned_to = %s OR t.created_by = %s) AND t.is_active = TRUE
            ORDER BY t.created_at DESC
            LIMIT 5
        """, [current_user.id, current_user.id])
    
    # Активные проекты с количеством задач и выполненных задач (все проекты для админа, только свои для пользователя)
    if current_user.is_admin:
        projects = query_db("""
            SELECT p.*, 
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id AND is_active = TRUE) as tasks_count,
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id AND status = 'done' AND is_active = TRUE) as tasks_done
            FROM projects p
            WHERE p.is_active = TRUE
            ORDER BY p.created_at DESC
            LIMIT 5
        """)
    else:
        projects = query_db("""
            SELECT p.*, 
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id AND is_active = TRUE) as tasks_count,
                   (SELECT COUNT(*) FROM tasks WHERE project_id = p.id AND status = 'done' AND is_active = TRUE) as tasks_done
            FROM projects p
            WHERE p.is_active = TRUE AND p.created_by = %s
            ORDER BY p.created_at DESC
            LIMIT 5
        """, [current_user.id])
    
    return render_template('dashboard.html',
                         my_tasks=my_tasks,
                         recent_tasks=recent_tasks,
                         projects=projects,
                         now=datetime.now())

# ==================== ПРОФИЛЬ ====================
@app.route('/profile')
@login_required
def profile():
    """Страница профиля пользователя"""
    return render_template('profile.html')

# ==================== API УВЕДОМЛЕНИЙ ====================
@app.route('/api/notifications')
@login_required
def api_notifications():
    """Возвращает список уведомлений пользователя (JSON)"""
    notifications = get_user_notifications(current_user.id, 10)
    return jsonify({'notifications': notifications})

@app.route('/api/notifications/unread')
@login_required
def api_unread_count():
    """Возвращает количество непрочитанных уведомлений (JSON)"""
    count = get_unread_count(current_user.id)
    return jsonify({'count': count})

@app.route('/api/notifications/read-all', methods=['POST'])
@login_required
def api_mark_all_read():
    """Отмечает все уведомления как прочитанные"""
    mark_all_as_read(current_user.id)
    return jsonify({'status': 'ok'})

# ==================== ВЛОЖЕНИЯ К ЗАДАЧАМ ====================
@app.route('/tasks/<int:id>/upload', methods=['POST'])
@login_required
def upload_file(id):
    """Загрузка файла к задаче"""
    if 'file' not in request.files:
        flash('Файл не выбран', 'danger')
        return redirect(url_for('tasks.view_task', id=id))
    
    file = request.files['file']
    if file.filename == '':
        flash('Файл не выбран', 'danger')
        return redirect(url_for('tasks.view_task', id=id))
    
    if file and allowed_file(file.filename):
        # Генерация уникального имени файла
        filename = secure_filename(file.filename)
        name_parts = filename.rsplit('.', 1)
        filename = f"{name_parts[0]}_{datetime.now().strftime('%Y%m%d%H%M%S')}.{name_parts[1]}"
        filepath = os.path.join(UPLOAD_FOLDER, filename)
        file.save(filepath)
        
        # Сохранение в БД
        execute_db("""
            INSERT INTO attachments (task_id, filename, filepath, uploaded_by)
            VALUES (%s, %s, %s, %s)
        """, [id, filename, filepath, current_user.id])
        
        flash('Файл загружен', 'success')
    else:
        flash('Недопустимый тип файла', 'danger')
    
    return redirect(url_for('tasks.view_task', id=id))

@app.route('/uploads/<filename>')
@login_required
def uploaded_file(filename):
    """Скачивание файла"""
    return send_file(os.path.join(UPLOAD_FOLDER, filename))

# ==================== УДАЛЕНИЕ ВЛОЖЕНИЯ ====================
@app.route('/attachments/<int:attachment_id>/delete', methods=['POST'])
@login_required
def delete_attachment(attachment_id):
    """Удаление вложения (файл + запись в БД)"""
    attachment = query_db("""
        SELECT a.*, t.created_by, t.assigned_to 
        FROM attachments a
        JOIN tasks t ON a.task_id = t.id
        WHERE a.id = %s
    """, [attachment_id], one=True)
    
    if not attachment:
        flash('Вложение не найдено', 'danger')
        return redirect(url_for('dashboard'))
    
    # Проверка прав: автор вложения, автор задачи или админ
    if attachment['uploaded_by'] != current_user.id and attachment['created_by'] != current_user.id and not current_user.is_admin:
        flash('Нет прав на удаление', 'danger')
        return redirect(url_for('tasks.view_task', id=attachment['task_id']))
    
    # Удаление файла с диска
    filepath = attachment['filepath']
    if os.path.exists(filepath):
        os.remove(filepath)
    
    # Удаление записи из БД
    execute_db("DELETE FROM attachments WHERE id = %s", [attachment_id])
    
    flash('Вложение удалено', 'success')
    return redirect(url_for('tasks.view_task', id=attachment['task_id']))

# ==================== КАЛЕНДАРЬ ЗАДАЧ ====================
@app.route('/calendar')
@login_required
def calendar():
    """Страница календаря задач"""
    return render_template('calendar.html')

@app.route('/api/tasks/calendar')
@login_required
def api_tasks_calendar():
    """API для получения задач с дедлайнами для календаря"""
    if current_user.is_admin:
        # Админ видит все задачи
        tasks = query_db("""
            SELECT t.id, t.title, t.code, t.deadline, t.status,
                   assignee.username as assignee_name
            FROM tasks t
            LEFT JOIN users assignee ON t.assigned_to = assignee.id
            WHERE t.deadline IS NOT NULL AND t.is_active = TRUE
            ORDER BY t.deadline
        """)
    else:
        # Обычный пользователь видит только свои задачи
        tasks = query_db("""
            SELECT t.id, t.title, t.code, t.deadline, t.status,
                   assignee.username as assignee_name
            FROM tasks t
            LEFT JOIN users assignee ON t.assigned_to = assignee.id
            WHERE t.deadline IS NOT NULL AND t.is_active = TRUE
            AND (t.assigned_to = %s OR t.created_by = %s)
            ORDER BY t.deadline
        """, [current_user.id, current_user.id])
    
    # Форматируем даты для JavaScript
    result = []
    for task in tasks:
        result.append({
            'id': task['id'],
            'title': task['title'],
            'code': task['code'],
            'deadline': task['deadline'].isoformat() if task['deadline'] else None,
            'status': task['status'],
            'assignee': task['assignee_name']
        })
    
    return jsonify({'tasks': result})

# ==================== СТРУКТУРА ПРОЕКТОВ (ДЕРЕВО) ====================
@app.route('/structure')
@login_required
def structure():
    """Страница с иерархией проектов и задач"""
    
    # Фильтруем проекты по правам
    if current_user.is_admin:
        # Админ видит все проекты
        projects = query_db("""
            SELECT p.*, 
                   creator.username as creator_name,
                   creator.first_name as creator_first_name,
                   creator.last_name as creator_last_name
            FROM projects p
            LEFT JOIN users creator ON p.created_by = creator.id
            WHERE p.is_active = TRUE
            ORDER BY p.parent_id NULLS FIRST, p.name
        """)
    else:
        # Обычный пользователь видит только свои проекты (где он создатель)
        projects = query_db("""
            SELECT p.*, 
                   creator.username as creator_name,
                   creator.first_name as creator_first_name,
                   creator.last_name as creator_last_name
            FROM projects p
            LEFT JOIN users creator ON p.created_by = creator.id
            WHERE p.is_active = TRUE AND p.created_by = %s
            ORDER BY p.parent_id NULLS FIRST, p.name
        """, [current_user.id])
    
    # Если пользователь не админ и не создал ни одного проекта
    if not projects and not current_user.is_admin:
        return render_template('structure.html', project_tree=[], no_access=True)
    
    # Получаем все задачи (только для доступных проектов)
    project_ids = [p['id'] for p in projects]
    
    if project_ids:
        placeholders = ','.join(['%s'] * len(project_ids))
        tasks = query_db(f"""
            SELECT t.id, t.title, t.code, t.status, t.priority, t.deadline,
                   t.project_id,
                   assignee.username as assignee_name,
                   assignee.first_name as assignee_first_name,
                   assignee.last_name as assignee_last_name
            FROM tasks t
            LEFT JOIN users assignee ON t.assigned_to = assignee.id
            WHERE t.is_active = TRUE AND t.project_id IN ({placeholders})
            ORDER BY t.deadline NULLS LAST
        """, project_ids)
    else:
        tasks = []
    
    # Группируем задачи по проектам
    tasks_by_project = {}
    for task in tasks:
        project_id = task['project_id']
        if project_id not in tasks_by_project:
            tasks_by_project[project_id] = []
        tasks_by_project[project_id].append(task)
    
    # Рекурсивное построение дерева проектов
    def build_tree(projects, tasks_by_project, parent_id=None):
        tree = []
        for p in projects:
            if p['parent_id'] == parent_id:
                project_tasks = tasks_by_project.get(p['id'], [])
                total_tasks = len(project_tasks)
                done_tasks = len([t for t in project_tasks if t['status'] == 'done'])
                progress = int((done_tasks / total_tasks * 100)) if total_tasks > 0 else 0
                
                node = {
                    'id': p['id'],
                    'name': p['name'],
                    'code': p['code'],
                    'description': p['description'],
                    'creator_name': p['creator_name'],
                    'creator_first_name': p['creator_first_name'],
                    'creator_last_name': p['creator_last_name'],
                    'tasks': project_tasks,
                    'total_tasks': total_tasks,
                    'done_tasks': done_tasks,
                    'progress': progress,
                    'children': build_tree(projects, tasks_by_project, p['id'])
                }
                tree.append(node)
        return tree
    
    project_tree = build_tree(projects, tasks_by_project)
    
    return render_template('structure.html', project_tree=project_tree, no_access=False)

# ==================== АДМИН-ПАНЕЛЬ ====================
@app.route('/admin/users')
@login_required
def admin_users():
    """Список пользователей для администрирования"""
    if not current_user.is_admin:
        flash('Доступ запрещен', 'danger')
        return redirect(url_for('dashboard'))
    
    users = query_db("""
        SELECT u.id, u.username, u.email, u.first_name, u.last_name, 
               u.is_admin, u.is_active, u.created_at,
               up.can_create_projects, up.can_create_tasks, up.can_assign_tasks, up.is_blocked
        FROM users u
        LEFT JOIN user_permissions up ON u.id = up.user_id
        ORDER BY u.created_at DESC
    """)
    
    return render_template('admin/users.html', users=users)

@app.route('/admin/users/<int:user_id>/toggle-block', methods=['POST'])
@login_required
def admin_toggle_block(user_id):
    """Блокировка/разблокировка пользователя"""
    if not current_user.is_admin:
        return jsonify({'error': 'Access denied'}), 403
    
    if user_id == current_user.id:
        flash('Нельзя заблокировать самого себя', 'danger')
        return redirect(url_for('admin_users'))
    
    user = query_db("SELECT is_active FROM users WHERE id = %s", [user_id], one=True)
    if user:
        new_status = not user['is_active']
        execute_db("UPDATE users SET is_active = %s WHERE id = %s", [new_status, user_id])
        flash(f'Пользователь {"заблокирован" if new_status == False else "разблокирован"}', 'success')
    
    return redirect(url_for('admin_users'))

@app.route('/admin/users/<int:user_id>/toggle-admin', methods=['POST'])
@login_required
def admin_toggle_admin(user_id):
    """Назначение/снятие прав администратора"""
    if not current_user.is_admin:
        return jsonify({'error': 'Access denied'}), 403
    
    if user_id == current_user.id:
        flash('Нельзя снять админку с самого себя', 'danger')
        return redirect(url_for('admin_users'))
    
    user = query_db("SELECT is_admin FROM users WHERE id = %s", [user_id], one=True)
    if user:
        new_status = not user['is_admin']
        execute_db("UPDATE users SET is_admin = %s WHERE id = %s", [new_status, user_id])
        flash(f'Права администратора {"назначены" if new_status else "сняты"}', 'success')
    
    return redirect(url_for('admin_users'))

@app.route('/admin/users/<int:user_id>/update-permissions', methods=['POST'])
@login_required
def admin_update_permissions(user_id):
    """Обновление прав пользователя (создание проектов/задач/назначение)"""
    if not current_user.is_admin:
        return jsonify({'error': 'Access denied'}), 403
    
    can_create_projects = 'can_create_projects' in request.form
    can_create_tasks = 'can_create_tasks' in request.form
    can_assign_tasks = 'can_assign_tasks' in request.form
    
    execute_db("""
        INSERT INTO user_permissions (user_id, can_create_projects, can_create_tasks, can_assign_tasks, updated_by)
        VALUES (%s, %s, %s, %s, %s)
        ON CONFLICT (user_id) DO UPDATE SET
            can_create_projects = EXCLUDED.can_create_projects,
            can_create_tasks = EXCLUDED.can_create_tasks,
            can_assign_tasks = EXCLUDED.can_assign_tasks,
            updated_by = EXCLUDED.updated_by,
            updated_at = NOW()
    """, [user_id, can_create_projects, can_create_tasks, can_assign_tasks, current_user.id])
    
    flash('Права пользователя обновлены', 'success')
    return redirect(url_for('admin_users'))

# ==================== AI-АССИСТЕНТ (GROQ) ====================
from utils.ai_assistant import ask_groq, analyze_task, suggest_checklist

@app.route('/api/ai/ask', methods=['POST'])
@login_required
def ai_ask():
    """Общий AI-чат"""
    data = request.get_json()
    question = data.get('question', '')
    context = data.get('context', '')
    
    if not question:
        return jsonify({'error': 'Введите вопрос'}), 400
    
    # Добавляем контекст о пользователе
    user_context = f"Пользователь: {current_user.username}. Роль: {'Администратор' if current_user.is_admin else 'Пользователь'}. {context}"
    
    answer = ask_groq(question, user_context)
    return jsonify({'answer': answer})

@app.route('/api/ai/analyze-task/<int:task_id>', methods=['GET'])
@login_required
def ai_analyze_task(task_id):
    """Анализ конкретной задачи"""
    task = query_db("""
        SELECT title, description, status, deadline 
        FROM tasks WHERE id = %s
    """, [task_id], one=True)
    
    if not task:
        return jsonify({'error': 'Задача не найдена'}), 404
    
    analysis = analyze_task(
        task['title'],
        task['description'],
        task['status'],
        task['deadline'].strftime('%d.%m.%Y %H:%M') if task['deadline'] else None
    )
    
    return jsonify({'analysis': analysis})

@app.route('/api/ai/suggest-checklist/<int:task_id>', methods=['GET'])
@login_required
def ai_suggest_checklist(task_id):
    """Генерация чек-листа для задачи"""
    task = query_db("""
        SELECT title, description 
        FROM tasks WHERE id = %s
    """, [task_id], one=True)
    
    if not task:
        return jsonify({'error': 'Задача не найдена'}), 404
    
    checklist = suggest_checklist(task['title'], task['description'])
    
    return jsonify({'checklist': checklist})

# ==================== ЗАПУСК ПРИЛОЖЕНИЯ ====================
if __name__ == '__main__':
    app.run(debug=True, host='127.0.0.1', port=5001)