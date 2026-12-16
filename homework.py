import logging
import os
import random
import sys
import time
from http import HTTPStatus

import requests
import vk_api
from dotenv import load_dotenv
from requests.exceptions import RequestException

from constants import ENDPOINT, HOMEWORK_VERDICTS, RETRY_PERIOD
from exceptions import (
    MissingEnvironmentVariableError,
    UnexpectedStatusCodeError,
)

load_dotenv()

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

    missing_tokens = []

    for name, value in tokens.items():
        if not value:
            missing_tokens.append(name)

    if missing_tokens:
        message = (
            f'Отсутствуют обязательные переменные: {", ".join(missing_tokens)}'
        )
        logging.critical(message)
        raise MissingEnvironmentVariableError(message)


def send_message(vk, message):
    """Отправляет сообщения VK."""
    try:
        logging.debug('Отправка сообщения в VK')
        vk.messages.send(
            user_id=VK_USER_ID,
            message=message,
            random_id=random.randint(0, 100000),
        )
        logging.debug(f'Бот отправил сообщение: {message}')
        return True
    except (vk_api.exceptions.ApiError, RequestException) as error:
        logging.error(f'Сбой при отправке сообщения в VK: {error}')
        return False


def get_api_answer(timestamp):
    """Получает данные от API."""
    payload = {'from_date': timestamp}
    request_params = {'url': ENDPOINT, 'headers': HEADERS, 'params': payload}
    try:
        logging.debug(
            'Начало запроса на получение данных от API: '
            'URL={url}, параметры={params}'.format(**request_params)
        )
        response = requests.get(**request_params)

    except RequestException as error:
        raise ConnectionError(f'Сбой при обращении к API: {error}')

    if response.status_code != HTTPStatus.OK:
        raise UnexpectedStatusCodeError(
            f'Эндпоинт {ENDPOINT} вернул неожиданный '
            f'код ответа: {response.status_code}'
        )
    return response.json()


def check_response(response):
    """Проверяет, соответствует ли полученный ответ ожидаемой структуре."""
    if not isinstance(response, dict):
        raise TypeError(
            f'Ожидался словарь, а получили {type(response).__name__}'
        )

    if 'homeworks' not in response:
        raise KeyError('Ответ API должен содержать ключ homeworks')

    homeworks = response.get('homeworks')
    current_date = response.get('current_date')

    if not isinstance(homeworks, list):
        raise TypeError(
            f'Ожидался список, а получили {type(homeworks).__name__}'
        )

    if 'current_date' not in response:
        logging.warning('Ответ API должен содержать ключ current_date')
    elif not isinstance(current_date, int):
        logging.warning(
            f'Ожидалось целое число, а получили {type(current_date).__name__}'
        )

    return homeworks


def parse_status(homework):
    """Формирует сообщение о статусе домашней работы."""
    if not isinstance(homework, dict):
        raise TypeError(
            f'Ожидался словарь, а получили {type(homework).__name__}'
        )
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
                if send_message(vk, message):
                    current_date = response.get('current_date', timestamp)
                    if isinstance(current_date, int):
                        timestamp = current_date
            else:
                logging.debug('Отсутствие в ответе новых статусов')

        except Exception as error:
            message = f'Сбой в работе программы: {error}'
            logging.error(message)

            if message != last_error and send_message(vk, message):
                last_error = message

        finally:
            time.sleep(RETRY_PERIOD)


if __name__ == '__main__':
    logging.basicConfig(
        level=logging.DEBUG,
        handlers=[
            logging.FileHandler('homework.log', mode='a'),
            logging.StreamHandler(sys.stdout),
        ],
        format='%(asctime)s, %(levelname)s, %(message)s, %(name)s',
    )
    try:
        main()
    except MissingEnvironmentVariableError:
        sys.exit(1)
