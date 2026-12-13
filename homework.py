import logging
import os
import random
import sys
import time
from http import HTTPStatus

import requests
import vk_api
from dotenv import load_dotenv
from requests.exceptions import HTTPError, RequestException

from constants import ENDPOINT, HOMEWORK_VERDICTS, RETRY_PERIOD

load_dotenv()

logging.basicConfig(
    level=logging.DEBUG,
    handlers=[
        logging.FileHandler('homework.log', mode='a'),
        logging.StreamHandler(sys.stdout),
    ],
    format='%(asctime)s, %(levelname)s, %(message)s, %(name)s',
)

PRACTICUM_TOKEN = os.getenv('PRACTICUM_TOKEN')
VK_TOKEN = os.getenv('VK_TOKEN')
VK_USER_ID = os.getenv('VK_USER_ID')

HEADERS = {'Authorization': f'OAuth {PRACTICUM_TOKEN}'}


def check_tokens():
    """Проверяет, что программа получила необходимые данные для запуска."""
    tokens = {
        'VK_TOKEN': VK_TOKEN,
        'VK_USER_ID': VK_USER_ID,
        'PRACTICUM_TOKEN': PRACTICUM_TOKEN,
    }

    for name, value in tokens.items():
        if not value:
            logging.critical(
                f'Отсутствует обязательная переменная окружения: {name}.'
                'Программа принудительно остановлена.'
            )
            sys.exit(1)


def send_message(vk, message):
    """Метод отвечает за отправку сообщения VK."""
    try:
        vk.messages.send(
            user_id=VK_USER_ID,
            message=message,
            random_id=random.randint(0, 100000),
        )
        logging.debug(f'Бот отправил сообщение: {message}')
    except Exception as error:
        logging.error(f'Сбой при отправке сообщения в VK: {error}')
        raise


def get_api_answer(timestamp):
    """Метод отвечает за получение данных от API."""
    payload = {'from_date': timestamp}
    try:
        response = requests.get(ENDPOINT, headers=HEADERS, params=payload)

    except RequestException as error:
        message = f'Сбой при обращении к API: {error}'
        logging.error(message)
        raise RuntimeError(message)

    if response.status_code != HTTPStatus.OK:
        raise HTTPError(
            'Сбой в работе программы: '
            f'Эндпоинт {ENDPOINT} недоступен. '
            f'Код ответа API: {response.status_code}'
        )
    return response.json()


def check_response(response):
    """Проверяет, соответствует ли полученный ответ ожидаемой структуре."""
    try:
        if not isinstance(response, dict):
            raise TypeError('Ответ API должен быть словарем')

        if not all(('homeworks' in response, 'current_date' in response)):
            raise KeyError(
                'Ответ API должен содержать ключи homeworks и current_date'
            )

        homeworks = response.get('homeworks')
        current_date = response.get('current_date')

        if not isinstance(homeworks, list):
            raise TypeError('Значение ключа должно быть списком')

        if not isinstance(current_date, int):
            raise TypeError('Значение ключа должно быть целым числом')

    except (TypeError, KeyError) as error:
        logging.error(f'Некорректный ответ API: {error}')
        raise

    return homeworks


def parse_status(homework):
    """Формирует сообщение о статусе домашней работы."""
    if 'homework_name' not in homework:
        raise KeyError('В ответе API нет ключа homework_name')

    if 'status' not in homework:
        raise KeyError('В ответе API нет ключа status')

    homework_name = homework['homework_name']
    homework_status = homework['status']

    if homework_status not in HOMEWORK_VERDICTS:
        raise ValueError(f'Неожиданный статус: {homework_status}')

    verdict = HOMEWORK_VERDICTS[homework_status]

    return f'Изменился статус проверки работы "{homework_name}". {verdict}'


def main():
    """Основная логика работы бота."""
    check_tokens()

    # Создаем сессию для бота
    vk_session = vk_api.VkApi(token=VK_TOKEN)
    vk = vk_session.get_api()
    timestamp = int(time.time())
    last_error = None

    while True:

        try:
            response = get_api_answer(timestamp)
            homeworks = check_response(response)

            if homeworks:
                message = parse_status(homeworks[0])
                send_message(vk, message)
            else:
                logging.debug('Отсутствие в ответе новых статусов')

            timestamp = response['current_date']

        except Exception as error:
            message = f'Сбой в работе программы: {error}'
            logging.error(message)

            if message != last_error:
                try:
                    send_message(vk, message)
                    last_error = message
                except Exception:
                    logging.exception('Не удалось отправить уведомление')

        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    main()
