# СИСТЕМА УВЕДОМЛЕНИЙ (СОХРАНЕНИЕ В БД)
from models import query_db, execute_db
from flask import url_for

def create_notification(user_id, type, title, message, link=None):
    """Создать запись в БД (для истории)"""
    execute_db("""
        INSERT INTO notifications (user_id, type, title, message, link)
        VALUES (%s, %s, %s, %s, %s)
    """, [user_id, type, title, message, link])

# ==================== УВЕДОМЛЕНИЯ ПО СОБЫТИЯМ ====================

def notify_task_assigned(task_id, task_title, assigned_to, assigned_by):
    """Уведомление о назначении задачи (только в БД)"""
    task_link = url_for('tasks.view_task', id=task_id)
    
    create_notification(
        user_id=assigned_to,
        type='task_assigned',
        title='📋 Новая задача',
        message=f'Вам назначена задача: {task_title} (автор: {assigned_by})',
        link=task_link
    )

def notify_task_status_changed(task_id, task_title, old_status, new_status, changed_by):
    """Уведомление об изменении статуса"""
    task_link = url_for('tasks.view_task', id=task_id)
    
    # Получаем всех заинтересованных
    task = query_db("SELECT created_by, assigned_to FROM tasks WHERE id = %s", [task_id], one=True)
    if not task:
        return
    
    users_to_notify = set()
    if task['created_by']:
        users_to_notify.add(task['created_by'])
    if task['assigned_to']:
        users_to_notify.add(task['assigned_to'])
    
    # Убираем того, кто изменил
    users_to_notify.discard(changed_by)
    
    status_names = {
        'new': '🆕 Новая',
        'assigned': '👤 Назначена',
        'in_progress': '🔄 В работе',
        'review': '📋 На проверке',
        'done': '✅ Готова',
        'cancelled': '❌ Отменена'
    }
    new = status_names.get(new_status, new_status)
    
    for user_id in users_to_notify:
        create_notification(
            user_id=user_id,
            type='task_status',
            title='📊 Статус задачи изменен',
            message=f'Задача "{task_title}" теперь: {new}',
            link=task_link
        )

def notify_task_commented(task_id, task_title, comment_author, comment_text):
    """Уведомление о новом комментарии"""
    task_link = url_for('tasks.view_task', id=task_id)
    
    # Получаем всех участников
    task = query_db("SELECT created_by, assigned_to FROM tasks WHERE id = %s", [task_id], one=True)
    if not task:
        return
    
    # Наблюдатели
    observers = query_db("SELECT user_id FROM task_observers WHERE task_id = %s", [task_id])
    
    users_to_notify = set()
    if task['created_by']:
        users_to_notify.add(task['created_by'])
    if task['assigned_to']:
        users_to_notify.add(task['assigned_to'])
    for obs in observers:
        users_to_notify.add(obs['user_id'])
    
    # Убираем автора комментария
    users_to_notify.discard(comment_author)
    
    for user_id in users_to_notify:
        create_notification(
            user_id=user_id,
            type='comment',
            title='💬 Новый комментарий',
            message=f'{comment_author} к задаче "{task_title}": {comment_text[:100]}...',
            link=task_link
        )

# ==================== ФУНКЦИИ ДЛЯ API ====================

def get_user_notifications(user_id, limit=10):
    """Получить последние уведомления пользователя"""
    return query_db("""
        SELECT id, title, message, link, is_read, 
               to_char(created_at, 'DD.MM.YYYY HH24:MI') as created_at
        FROM notifications 
        WHERE user_id = %s 
        ORDER BY created_at DESC 
        LIMIT %s
    """, [user_id, limit])

def get_unread_count(user_id):
    """Получить количество непрочитанных уведомлений"""
    result = query_db("""
        SELECT COUNT(*) as count FROM notifications 
        WHERE user_id = %s AND is_read = FALSE
    """, [user_id], one=True)
    return result['count'] if result else 0

def mark_all_as_read(user_id):
    """Отметить все уведомления как прочитанные"""
    execute_db("""
        UPDATE notifications SET is_read = TRUE, read_at = NOW()
        WHERE user_id = %s AND is_read = FALSE
    """, [user_id])