# ВСПОМОГАТЕЛЬНЫЕ ФУНКЦИИ ДЛЯ РАБОТЫ С ДАННЫМИ
from datetime import datetime

# ГЕНЕРАЦИЯ УНИКАЛЬНЫХ КОДОВ ДЛЯ ЗАДАЧ
def generate_task_code(task_id):
    """Генерация кода задачи в формате TASK-YYYY-XXXX"""
    year = datetime.now().year
    return f"TASK-{year}-{task_id:04d}"