# AI-АССИСТЕНТ НА БАЗЕ GROQ
import requests
from config import Config

GROQ_API_URL = "https://api.groq.com/openai/v1/chat/completions"

def ask_groq(question, context=""):
    """
    Отправляет запрос к Groq API и возвращает ответ.
    context - дополнительная информация о пользователе/задаче/странице
    """
    try:
        headers = {
            "Authorization": f"Bearer {Config.GROQ_API_KEY}",
            "Content-Type": "application/json"
        }
        
        data = {
            "model": "llama-3.3-70b-versatile",  # ← заменили на актуальную модель
            "messages": [
                {
                    "role": "system",
                    "content": (
                        "Ты — AI-ассистент системы управления задачами TaskManager.\n\n"
                        "Твои возможности:\n"
                        "- Отвечать на вопросы о работе в системе (как создать проект, задачу, назначить исполнителя)\n"
                        "- Давать советы по продуктивности и управлению временем\n"
                        "- Помогать с декомпозицией задач\n"
                        "- Анализировать задачи и давать рекомендации\n"
                        "- Отвечать на общие вопросы\n\n"
                        "Правила:\n"
                        "- Отвечай кратко (2-4 предложения)\n"
                        "- Будь дружелюбным, используй смайлики где уместно\n"
                        "- Если не знаешь ответа — скажи честно\n"
                        "- Не придумывай несуществующие функции"
                    )
                },
                {
                    "role": "user",
                    "content": f"Контекст: {context}\n\nВопрос: {question}"
                }
            ],
            "max_tokens": 500,
            "temperature": 0.7
        }
        
        response = requests.post(GROQ_API_URL, headers=headers, json=data, timeout=30)
        result = response.json()
        
        if 'choices' in result:
            return result['choices'][0]['message']['content']
        else:
            error_msg = result.get('error', {}).get('message', 'Неизвестная ошибка')
            return f"❌ Ошибка: {error_msg}"
            
    except requests.exceptions.Timeout:
        return "❌ Превышено время ожидания. Попробуйте позже."
    except requests.exceptions.ConnectionError:
        return "❌ Ошибка соединения. Проверьте интернет."
    except Exception as e:
        return f"❌ Ошибка: {str(e)}"

def analyze_task(task_title, task_description, task_status, task_deadline):
    """Анализ задачи и выдача рекомендаций"""
    context = f"""
    Задача: {task_title}
    Описание: {task_description or 'Нет описания'}
    Статус: {task_status}
    Дедлайн: {task_deadline or 'Не указан'}
    """
    
    question = "Проанализируй эту задачу. Дай краткие рекомендации: что хорошо, что можно улучшить, как лучше организовать работу над ней."
    
    return ask_groq(question, context)

def suggest_checklist(task_title, task_description):
    """Генерация чек-листа для задачи"""
    context = f"""
    Задача: {task_title}
    Описание: {task_description or 'Нет описания'}
    """
    
    question = "Предложи чек-лист из 5-7 пунктов для выполнения этой задачи. Отвечай только пунктами, без лишнего текста. Каждый пункт с новой строки и начинается с дефиса."
    
    return ask_groq(question, context)