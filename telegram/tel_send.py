import json

import requests

from config.config import telegram_chat_id, telegram_token

SEND_MESSAGE_URL = f"https://api.telegram.org/bot{telegram_token}/sendMessage"
ANSWER_CALLBACK_URL = (
    f"https://api.telegram.org/bot{telegram_token}/answerCallbackQuery"
)

MAX_MESSAGE_LENGTH = 4000


def split_message(message: str, *, limit: int = MAX_MESSAGE_LENGTH) -> list[str]:
    """텔레그램 전송 제한(4096자)을 넘지 않게 메시지를 나눈다.

    개행 위치에서 우선 절단하고, 개행이 없으면 limit 길이로 강제 절단한다.
    """
    if len(message) <= limit:
        return [message]
    chunks: list[str] = []
    rest = message
    while len(rest) > limit:
        cut = rest.rfind("\n", 0, limit)
        if cut <= 0:
            cut = limit
            chunks.append(rest[:cut])
            rest = rest[cut:]
        else:
            chunks.append(rest[:cut])
            rest = rest[cut + 1:]
    if rest:
        chunks.append(rest)
    return chunks



def send_message(
    message: str,
    *,
    parse_mode: str | None = None,
    disable_notification: bool = False,
    timeout: float = 10,
    reply_markup: dict | None = None,
) -> dict:
    """config.config의 telegram_chat_id, telegram_token으로 메시지를 전송한다.

    Args:
        message: 전송할 텍스트.
        parse_mode: Telegram parse_mode (예: "HTML", "MarkdownV2").
        disable_notification: True이면 무음 알림으로 전송.
        timeout: HTTP 요청 타임아웃(초).
        reply_markup: Telegram inline keyboard 등 reply_markup JSON.

    긴 메시지는 전송 제한(4096자) 안에 들어가게 나눠서 순서대로 전송한다.

    Returns:
        마지막 조각의 Telegram API 응답 JSON.

    Raises:
        requests.HTTPError: HTTP 오류 시.
        RuntimeError: Telegram API가 ok=False를 반환할 때.
    """
    if not message:
        raise ValueError("message는 비어 있을 수 없습니다.")

    chunks = split_message(message)
    data: dict = {}
    for index, chunk in enumerate(chunks):
        payload: dict = {
            "chat_id": telegram_chat_id,
            "text": chunk,
            "disable_notification": disable_notification,
        }
        if parse_mode is not None:
            payload["parse_mode"] = parse_mode
        if reply_markup is not None and index == len(chunks) - 1:
            payload["reply_markup"] = reply_markup

        response = requests.post(SEND_MESSAGE_URL, json=payload, timeout=timeout)
        response.raise_for_status()

        data = response.json()
        if not data.get("ok"):
            raise RuntimeError(f"Telegram API 오류: {json.dumps(data, ensure_ascii=False)}")

    return data


def answer_callback_query(
    callback_query_id: str,
    text: str = "",
    *,
    show_alert: bool = False,
    timeout: float = 10,
) -> dict:
    """인라인 버튼 탭에 대한 callback_query 응답."""
    if not callback_query_id:
        raise ValueError("callback_query_id는 비어 있을 수 없습니다.")
    payload: dict = {
        "callback_query_id": callback_query_id,
        "show_alert": show_alert,
    }
    if text:
        payload["text"] = text[:200]
    response = requests.post(ANSWER_CALLBACK_URL, json=payload, timeout=timeout)
    response.raise_for_status()
    data = response.json()
    if not data.get("ok"):
        raise RuntimeError(f"Telegram API 오류: {json.dumps(data, ensure_ascii=False)}")
    return data


def main() -> None:
    result = send_message("텔레그램 전송 테스트")
    print(json.dumps(result, indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
