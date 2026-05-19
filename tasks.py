# УПРАВЛЕНИЕ ЗАДАЧАМИ: СПИСОК, СОЗДАНИЕ, ПРОСМОТР, СТАТУС, КОММЕНТАРИИ, ЧЕК-ЛИСТ
from flask import Blueprint, render_template, redirect, url_for, request, flash, jsonify
from flask_login import login_required, current_user
from models import query_db, execute_db, get_db
from datetime import datetime
from utils.notifications import notify_task_assigned, notify_task_commented, notify_task_status_changed
from utils.helpers import generate_task_code

tasks_bp = Blueprint('tasks', __name__, url_prefix='/tasks')

# ==================== СПИСОК ЗАДАЧ С ФИЛЬТРАМИ ====================
@tasks_bp.route('/')
@login_required
def list_tasks():
    """Список задач"""
    # Проверка на блокировку
    perm = query_db("SELECT is_blocked FROM user_permissions WHERE user_id = %s", [current_user.id], one=True)
    if perm and perm['is_blocked']:
        flash('Ваш аккаунт заблокирован', 'danger')
        return redirect(url_for('dashboard'))
    
    project_id = request.args.get('project_id', '')
    status = request.args.get('status', '')
    assigned_to = request.args.get('assigned_to', '')
    
    if current_user.is_admin:
        query = """
            SELECT t.*, 
                   p.name as project_name,
                   creator.username as creator_name,
                   assignee.username as assignee_name,
                   CASE 
                       WHEN t.deadline < NOW() AND t.status NOT IN ('done', 'cancelled') THEN 'overdue'
                       WHEN t.deadline BETWEEN NOW() AND NOW() + INTERVAL '1 day' AND t.status NOT IN ('done', 'cancelled') THEN 'soon'
                       ELSE 'normal'
                   END as deadline_status
            FROM tasks t
            LEFT JOIN projects p ON t.project_id = p.id
            LEFT JOIN users creator ON t.created_by = creator.id
            LEFT JOIN users assignee ON t.assigned_to = assignee.id
            WHERE t.is_active = TRUE
        """
        params = []
    else:
        query = """
            SELECT t.*, 
                   p.name as project_name,
                   creator.username as creator_name,
                   assignee.username as assignee_name,
                   CASE 
                       WHEN t.deadline < NOW() AND t.status NOT IN ('done', 'cancelled') THEN 'overdue'
                       WHEN t.deadline BETWEEN NOW() AND NOW() + INTERVAL '1 day' AND t.status NOT IN ('done', 'cancelled') THEN 'soon'
                       ELSE 'normal'
                   END as deadline_status
            FROM tasks t
            LEFT JOIN projects p ON t.project_id = p.id
            LEFT JOIN users creator ON t.created_by = creator.id
            LEFT JOIN users assignee ON t.assigned_to = assignee.id
            WHERE t.is_active = TRUE
            AND (t.assigned_to = %s OR t.created_by = %s OR t.id IN (
                SELECT task_id FROM task_observers WHERE user_id = %s
            ))
        """
        params = [current_user.id, current_user.id, current_user.id]
    
    if project_id:
        query += " AND t.project_id = %s"
        params.append(project_id)
    if status:
        query += " AND t.status = %s"
        params.append(status)
    if assigned_to:
        query += " AND t.assigned_to = %s"
        params.append(assigned_to)
    
    query += " ORDER BY t.deadline NULLS LAST, t.created_at DESC"
    
    tasks = query_db(query, params)
    
    projects = query_db("SELECT id, name FROM projects WHERE is_active = TRUE")
    users = query_db("SELECT id, username, first_name, last_name FROM users WHERE is_active = TRUE")
    
    return render_template('tasks/list.html',
                         tasks=tasks,
                         projects=projects,
                         users=users,
                         filters={'project_id': project_id, 'status': status, 'assigned_to': assigned_to},
                         now=datetime.now())

# ==================== СОЗДАНИЕ ЗАДАЧИ ====================
@tasks_bp.route('/create', methods=['GET', 'POST'])
@login_required
def create_task():
    """Создание задачи"""
    # Проверка прав на создание задач
    perm = query_db("""
        SELECT can_create_tasks, can_assign_tasks, is_blocked 
        FROM user_permissions 
        WHERE user_id = %s
    """, [current_user.id], one=True)
    
    if perm and perm['is_blocked']:
        flash('Ваш аккаунт заблокирован. Обратитесь к администратору.', 'danger')
        return redirect(url_for('dashboard'))
    
    if perm and perm['can_create_tasks'] == False:
        flash('У вас нет прав на создание задач', 'danger')
        return redirect(url_for('tasks.list_tasks'))
    
    if request.method == 'POST':
        title = request.form['title']
        description = request.form.get('description', '')
        project_id = request.form.get('project_id') or None
        assigned_to = request.form.get('assigned_to') or None
        deadline = request.form.get('deadline') or None
        priority = request.form.get('priority', 2)
        estimated_hours = request.form.get('estimated_hours') or None
        
        # Проверка права на назначение исполнителя
        if assigned_to and perm and perm['can_assign_tasks'] == False:
            flash('У вас нет прав на назначение исполнителей', 'danger')
            return redirect(url_for('tasks.list_tasks'))
        
        conn = get_db()
        cur = conn.cursor()
        
        cur.execute("""
            INSERT INTO tasks (title, description, project_id, created_by, assigned_to, 
                              deadline, priority, estimated_hours, status)
            VALUES (%s, %s, %s, %s, %s, %s, %s, %s, 'new')
            RETURNING id
        """, [title, description, project_id, current_user.id, assigned_to, 
              deadline, priority, estimated_hours])
        
        task_id = cur.fetchone()[0]
        
        # Генерируем код задачи
        code = generate_task_code(task_id)
        cur.execute("UPDATE tasks SET code = %s WHERE id = %s", [code, task_id])
        
        # Добавляем наблюдателей
        observers = request.form.getlist('observers')
        for obs_id in observers:
            cur.execute(
                "INSERT INTO task_observers (task_id, user_id) VALUES (%s, %s)",
                [task_id, obs_id]
            )
        
        conn.commit()
        cur.close()
        conn.close()
        
        if assigned_to:
            notify_task_assigned(task_id, title, int(assigned_to), current_user.username)
        
        flash(f'✅ Задача {code} создана', 'success')
        return redirect(url_for('tasks.view_task', id=task_id))
    
    projects = query_db("SELECT id, name FROM projects WHERE is_active = TRUE")
    users = query_db("SELECT id, username, first_name, last_name FROM users WHERE is_active = TRUE")
    
    return render_template('tasks/form.html', projects=projects, users=users)

# ==================== ПРОСМОТР ЗАДАЧИ ====================
@tasks_bp.route('/<int:id>')
@login_required
def view_task(id):
    """Просмотр задачи"""
    # Проверка на блокировку
    perm = query_db("SELECT is_blocked FROM user_permissions WHERE user_id = %s", [current_user.id], one=True)
    if perm and perm['is_blocked']:
        flash('Ваш аккаунт заблокирован', 'danger')
        return redirect(url_for('dashboard'))
    
    task = query_db("""
        SELECT t.*, 
               p.name as project_name,
               creator.username as creator_name,
               creator.first_name as creator_first_name,
               creator.last_name as creator_last_name,
               assignee.username as assignee_name,
               assignee.first_name as assignee_first_name,
               assignee.last_name as assignee_last_name
        FROM tasks t
        LEFT JOIN projects p ON t.project_id = p.id
        LEFT JOIN users creator ON t.created_by = creator.id
        LEFT JOIN users assignee ON t.assigned_to = assignee.id
        WHERE t.id = %s
    """, [id], one=True)
    
    if not task:
        flash('Задача не найдена', 'danger')
        return redirect(url_for('tasks.list_tasks'))
    
    observers = query_db("""
        SELECT u.id, u.username, u.first_name, u.last_name
        FROM task_observers o
        JOIN users u ON o.user_id = u.id
        WHERE o.task_id = %s
    """, [id])
    
    checklist = query_db("""
        SELECT * FROM task_checklist 
        WHERE task_id = %s 
        ORDER BY position
    """, [id])
    
    comments = query_db("""
        SELECT c.*, u.username, u.first_name, u.last_name
        FROM comments c
        JOIN users u ON c.author_id = u.id
        WHERE c.task_id = %s
        ORDER BY c.created_at
    """, [id])
    
    history = query_db("""
        SELECT h.*, u.username
        FROM task_history h
        JOIN users u ON h.user_id = u.id
        WHERE h.task_id = %s
        ORDER BY h.changed_at DESC
        LIMIT 20
    """, [id])
    
    # Вложения
    attachments = query_db("""
        SELECT id, filename, filepath, uploaded_at
        FROM attachments 
        WHERE task_id = %s 
        ORDER BY uploaded_at DESC
    """, [id])
    
    task['attachments'] = attachments
    
    return render_template('tasks/view.html',
                         task=task,
                         observers=observers,
                         checklist=checklist,
                         comments=comments,
                         history=history,
                         now=datetime.now())

# ==================== ИЗМЕНЕНИЕ СТАТУСА ====================
@tasks_bp.route('/<int:id>/status', methods=['POST'])
@login_required
def update_status(id):
    """Обновление статуса"""
    new_status = request.form['status']
    
    old = query_db("SELECT status, title, code FROM tasks WHERE id = %s", [id], one=True)
    
    if old['status'] == new_status:
        flash('Статус не изменился', 'info')
        return redirect(url_for('tasks.view_task', id=id))
    
    execute_db("""
        UPDATE tasks 
        SET status = %s, updated_at = NOW() 
        WHERE id = %s
    """, [new_status, id])
    
    # Русские названия для истории
    status_names = {
        'new': 'Новая',
        'assigned': 'Назначена',
        'in_progress': 'В работе',
        'review': 'На проверке',
        'done': 'Выполнена',
        'cancelled': 'Отменена'
    }
    
    old_name = status_names.get(old['status'], old['status'])
    new_name = status_names.get(new_status, new_status)
    
    execute_db("""
        INSERT INTO task_history (task_id, user_id, field_name, old_value, new_value)
        VALUES (%s, %s, 'Статус', %s, %s)
    """, [id, current_user.id, old_name, new_name])
    
    if new_status == 'done':
        execute_db("UPDATE tasks SET completed_date = NOW() WHERE id = %s", [id])
    
    notify_task_status_changed(
        task_id=id,
        task_title=old['title'],
        old_status=old['status'],
        new_status=new_status,
        changed_by=current_user.id
    )
    
    flash(f'✅ Статус изменен: {old_name} → {new_name}', 'success')
    return redirect(url_for('tasks.view_task', id=id))

# ==================== ДОБАВЛЕНИЕ КОММЕНТАРИЯ ====================
@tasks_bp.route('/<int:id>/comment', methods=['POST'])
@login_required
def add_comment(id):
    """Добавление комментария"""
    content = request.form['content']
    
    if content:
        execute_db("""
            INSERT INTO comments (task_id, author_id, content)
            VALUES (%s, %s, %s)
        """, [id, current_user.id, content])
        
        task = query_db("SELECT title, code FROM tasks WHERE id = %s", [id], one=True)
        
        notify_task_commented(id, task['title'], current_user.username, content)
        
        flash('💬 Комментарий добавлен', 'success')
    
    return redirect(url_for('tasks.view_task', id=id))

# ==================== ЧЕК-ЛИСТ ====================
@tasks_bp.route('/<int:id>/checklist/add', methods=['POST'])
@login_required
def add_checklist_item(id):
    """Добавить пункт в чек-лист"""
    item_text = request.form['item_text']
    
    max_pos = query_db("""
        SELECT COALESCE(MAX(position), -1) as pos 
        FROM task_checklist WHERE task_id = %s
    """, [id], one=True)
    
    execute_db("""
        INSERT INTO task_checklist (task_id, item_text, position)
        VALUES (%s, %s, %s)
    """, [id, item_text, max_pos['pos'] + 1])
    
    return redirect(url_for('tasks.view_task', id=id))

@tasks_bp.route('/checklist/<int:item_id>/toggle', methods=['POST'])
@login_required
def toggle_checklist(item_id):
    """Отметить/снять пункт чек-листа"""
    item = query_db("SELECT task_id, is_completed FROM task_checklist WHERE id = %s", [item_id], one=True)
    
    if item:
        new_status = not item['is_completed']
        if new_status:
            execute_db("""
                UPDATE task_checklist 
                SET is_completed = TRUE, completed_by = %s, completed_at = NOW()
                WHERE id = %s
            """, [current_user.id, item_id])
        else:
            execute_db("""
                UPDATE task_checklist 
                SET is_completed = FALSE, completed_by = NULL, completed_at = NULL
                WHERE id = %s
            """, [item_id])
        
        total = query_db("SELECT COUNT(*) as cnt FROM task_checklist WHERE task_id = %s", [item['task_id']], one=True)
        done = query_db("SELECT COUNT(*) as cnt FROM task_checklist WHERE task_id = %s AND is_completed = TRUE", [item['task_id']], one=True)
        
        if total['cnt'] > 0:
            progress = int((done['cnt'] / total['cnt']) * 100)
            execute_db("UPDATE tasks SET progress = %s WHERE id = %s", [progress, item['task_id']])
    
    return redirect(url_for('tasks.view_task', id=item['task_id']))