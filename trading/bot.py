from __future__ import annotations

import json
import threading
import time
from typing import Callable

import requests

from config.config import (
    default_order_qty,
    dmst_stex_tp,
    notify_on_auto_events_only,
    position_max_qty,
    position_target_krw,
    strategy_mode as config_strategy_mode,
    telegram_chat_id,
    telegram_token,
    use_paper,
)
from kiwoom.client import KiwoomAPIError, KiwoomClient, get_shared_client
from trading.strategy import AutoTradingStrategy, _is_token_auth_error
from telegram.tel_send import answer_callback_query, send_message
from trading.mode_settings import (
    SETTINGS_FILE,
    get_auto_trading_enabled,
    get_sell_ask_codes,
    set_auto_trading_enabled,
    set_strategy_mode,
)
from trading.runtime_config import (
    effective_auto_interval_sec,
    effective_max_buys_per_day,
    get_strategy_mode,
    mode_label,
    set_strategy_mode,
)
from trading.market_utils import is_market_open, market_status_text


def _get_updates_url() -> str:
    if not telegram_token:
        return ""
    return f"https://api.telegram.org/bot{telegram_token}/getUpdates"


def _target_chat_id() -> int | None:
    try:
        return int(str(telegram_chat_id).strip())
    except (TypeError, ValueError):
        return None


GET_UPDATES_URL = _get_updates_url()
TARGET_CHAT_ID = _target_chat_id()
POLL_TIMEOUT = 30


class TelegramTradingBot:
    """텔레그램 명령으로 키움 API 매매를 제어하는 봇."""

    def __init__(self, *, start_auto: bool = True) -> None:
        self.client = get_shared_client()
        self.strategy = AutoTradingStrategy(self.client)
        self._auto_thread: threading.Thread | None = None
        self._stop_auto = threading.Event()
        self._owns_auto_loop = start_auto
        if not SETTINGS_FILE.exists():
            set_strategy_mode(config_strategy_mode)
        if start_auto:
            self.restore_auto_trading_from_settings()
        elif get_auto_trading_enabled():
            self.strategy.enable()

    def restore_auto_trading_from_settings(self) -> bool:
        """runtime_settings 의 auto_trading_enabled=True 이면 재기동 후에도 루프 복원."""
        if not get_auto_trading_enabled():
            return False
        self.strategy.enable()
        self._start_auto_loop()
        threading.Thread(
            target=self._run_auto_cycle_silent_check,
            daemon=True,
        ).start()
        return True

    def notify(self, text: str, *, reply_markup: dict | None = None) -> None:
        try:
            send_message(text, reply_markup=reply_markup)
        except requests.RequestException:
            pass

    def _notify_cycle_events(self, result) -> None:
        button_map = {
            msg: markup
            for msg, markup in getattr(result, "button_events", []) or []
        }
        messages = (
            result.events
            if notify_on_auto_events_only
            else result.messages
        )
        for message in messages:
            self.notify(message, reply_markup=button_map.get(message))

    def _run_auto_cycle_silent_check(self) -> None:
        """주기 점검: 이벤트(체결·주문·실패)만 텔레그램 전송."""
        try:
            result = self.strategy.run_cycle()
            self._notify_cycle_events(result)
        except (KiwoomAPIError, requests.RequestException) as exc:
            text = f"자동매매 통신 오류: {exc}"
            if _is_token_auth_error(text):
                print(text)
            else:
                self.notify(text)
        except Exception as exc:
            self.notify(f"자동매매 점검 오류: {exc}")

    def _commands(self) -> dict[str, Callable[[list[str]], str]]:
        return {
            "/help": self._cmd_help,
            "/도움": self._cmd_help,
            "/status": self._cmd_status,
            "/상태": self._cmd_status,
            "/balance": self._cmd_balance,
            "/잔고": self._cmd_balance,
            "/portfolio": self._cmd_portfolio,
            "/포트폴리오": self._cmd_portfolio,
            "/현황": self._cmd_portfolio,
            "/rank": self._cmd_rank,
            "/순위": self._cmd_rank,
            "/buy": self._cmd_buy,
            "/매수": self._cmd_buy,
            "/buyok": self._cmd_buyok,
            "/sell": self._cmd_sell,
            "/매도": self._cmd_sell,
            "/sellok": self._cmd_sellok,
            "/sellhold": self._cmd_sellhold,
            "/sellask": self._cmd_sellask,
            "/매도문의": self._cmd_sellask,
            "/budget": self._cmd_budget,
            "/자금": self._cmd_budget,
            "/거래비율": self._cmd_budget,
            "/auto": self._cmd_auto,
            "/자동": self._cmd_auto,
            "/strategy": self._cmd_strategy,
            "/전략": self._cmd_strategy,
            "/mode": self._cmd_mode,
            "/모드": self._cmd_mode,
            "/news": self._cmd_news,
            "/뉴스": self._cmd_news,
            "/report": self._cmd_report,
            "/리포트": self._cmd_report,
            "/pnl": self._cmd_pnl,
            "/손익": self._cmd_pnl,
            "/account": self._cmd_account,
            "/원금": self._cmd_account,
            "/capital": self._cmd_capital,
            "/trend": self._cmd_trend,
            "/트렌드": self._cmd_trend,
            "/trendbuy": self._cmd_trend_buy,
            "/트렌드매수": self._cmd_trend_buy,
            "/resetbuys": self._cmd_reset_buys,
            "/리셋": self._cmd_reset_buys,
            "/reset": self._cmd_reset_buys,
        }

    def _cmd_help(self, _args: list[str]) -> str:
        mode = "모의투자" if use_paper else "실전투자"
        strat = mode_label()
        interval = effective_auto_interval_sec()
        return (
            f"키움 자동매매 봇 ({mode} · {strat})\n\n"
            "/status - 예수금·자동매매 상태\n"
            "/balance - 보유 종목 (진입가·수익률)\n"
            "/portfolio - 계좌·보유·매수상태·최근거래\n"
            "/rank - 거래대금 상위 5\n"
            f"/mode - 전략 모드 (현재: {strat})\n"
            f"/strategy - {strat} 매매 규칙\n"
            "/news - 시장·경제·지정학 뉴스 브리핑\n"
            "/buy 종목코드 [수량] - 시장가 매수\n"
            "/buyok 종목코드 수량 - 한도 초과 매수 확인\n"
            "/sell 종목코드 [수량] - 시장가 매도\n"
            "/sellask - 매도 문의 종목 (이 종목만 승인 후 매도)\n"
            "/sellask 종목코드 - 문의 종목 추가\n"
            "/sellask off 종목코드 - 문의 종목 해제\n"
            "/budget - 보유자금 대비 하루·1회 매수 비율\n"
            "/budget 10 - 하루 매수 한도를 보유자금의 10%로\n"
            "/budget order 2 - 1회 매수를 보유자금의 2%로\n"
            "/sellok 종목코드 - 매도 제안 승인\n"
            "/sellhold 종목코드 - 매도 제안 오늘 보류\n"
            f"/auto on|off - 자동매매 ({interval}초 주기, 이벤트만 알림)\n"
            "/report - 뉴스·잔고·점검 수동 리포트\n"
            "/pnl [YYYY-MM-DD] - 매매·손익 요약 (기본: 오늘)\n"
            "/account - 원금 대비 실계좌 손익 (수수료·세금 포함)\n"
            "/capital 금액 - 시작 원금 설정 (예: /capital 500000000)\n"
            "/trend - 글로벌 트렌드·저가 후보 소개\n"
            "/trendbuy - 트렌드 1위 종목 매수\n"
            "/resetbuys - 일일 매수 제한 리셋\n"
            "/help - 명령어 목록"
        )

    def _cmd_reset_buys(self, _args: list[str]) -> str:
        self.strategy.reset_daily_buy_limits()
        return (
            "일일 매수 제한을 리셋했습니다.\n"
            "- 매수 카운터: 0\n"
            "- 트렌드 매수 카운터: 0\n"
            "- 급락 매수 카운터: 0\n"
            "- 연속손실 브레이커: 해제\n"
            "- 일일 손실 상한: 해제"
        )

    def _cmd_trend(self, args: list[str]) -> str:
        if args and args[0].lower() in ("buy", "매수"):
            return self._cmd_trend_buy([])
        return self.strategy.get_trend_report()

    def _cmd_trend_buy(self, _args: list[str]) -> str:
        return self.strategy.trend_buy_best()

    def _cmd_report(self, _args: list[str]) -> str:
        return self.strategy.build_manual_report()

    def _cmd_pnl(self, args: list[str]) -> str:
        from datetime import date as date_cls

        target: date_cls | None = None
        if args:
            try:
                target = date_cls.fromisoformat(args[0])
            except ValueError:
                return "사용법: /pnl 또는 /pnl 2026-06-17"
        return self.strategy.get_daily_pnl_summary(target_date=target)

    def _cmd_account(self, _args: list[str]) -> str:
        return self.strategy.get_account_summary()

    def _cmd_capital(self, args: list[str]) -> str:
        from trading.account_settings import get_initial_capital, set_initial_capital

        if not args:
            current = get_initial_capital()
            return (
                f"【시작 원금】 {current:,}원\n"
                "변경: /capital 500000000"
            )
        try:
            value = int(args[0].replace(",", "").replace("_", ""))
        except ValueError:
            return "사용법: /capital 500000000"
        if value <= 0:
            return "원금은 0보다 커야 합니다."
        set_initial_capital(value)
        return f"시작 원금을 {value:,}원으로 설정했습니다.\n/account 로 손익을 확인하세요."

    def _cmd_mode(self, args: list[str]) -> str:
        if not args:
            mode = get_strategy_mode()
            interval = effective_auto_interval_sec()
            return (
                f"【전략 모드】 {mode_label(mode)} ({mode})\n"
                f"점검 주기: {interval}초\n"
                f"일일 매수: 최대 {effective_max_buys_per_day()}회\n\n"
                "변경: /mode swing 또는 /mode scalping\n"
                "(한글: /mode 스윙 · /mode 스캘핑)"
            )

        try:
            new_mode = set_strategy_mode(args[0])
        except ValueError as exc:
            return str(exc)

        was_running = self.strategy.enabled
        if was_running:
            self._restart_auto_loop()

        label = mode_label(new_mode)
        interval = effective_auto_interval_sec()
        lines = [
            f"전략 모드를 {label}({new_mode})로 변경했습니다.",
            f"점검 주기: {interval}초",
        ]
        if was_running:
            lines.append("자동매매 루프를 새 모드로 재시작했습니다.")
        else:
            lines.append("/auto on 으로 자동매매를 시작하세요.")
        return "\n".join(lines)

    def _holding_code_menu(self) -> str:
        strat = getattr(self, "strategy", None)
        menu = getattr(strat, "holding_code_menu", None)
        if not callable(menu):
            return ""
        try:
            return str(menu() or "")
        except Exception:
            return ""

    def _named_ask_lines(self, codes: list[str]) -> str:
        names: dict[str, str] = {}
        strat = getattr(self, "strategy", None)
        parser = getattr(strat, "_parse_holdings", None)
        if callable(parser):
            try:
                for holding in parser():
                    names[holding.code] = holding.name
            except Exception:
                names = {}
        lines = []
        for code in codes:
            name = names.get(code)
            lines.append(f"- {name} {code}" if name else f"- {code}")
        return "\n".join(lines)

    def _cmd_sellask(self, args: list[str]) -> str:
        from trading.mode_settings import (
            add_sell_ask_code,
            remove_sell_ask_code,
        )

        if not args:
            codes = get_sell_ask_codes()
            menu = self._holding_code_menu()
            if not codes:
                return (
                    "【매도 문의】 지정 종목 없음\n"
                    "매도 신호는 전부 자동으로 진행합니다.\n"
                    "추가: /sellask 005930\n\n"
                    + menu
                )
            lines = self._named_ask_lines(codes)
            return (
                "【매도 문의 종목】\n"
                f"{lines}\n"
                "이 종목만 승인 후 매도합니다. 나머지는 자동 매도입니다.\n"
                "재해 손절(−5%)은 지정 종목도 바로 매도합니다.\n"
                "해제: /sellask off 종목코드\n\n"
                + menu
            )
        head = args[0].lower()
        if head in ("off", "del", "remove", "해제"):
            if len(args) < 2:
                return "사용법: /sellask off 005930"
            try:
                left = remove_sell_ask_code(args[1])
            except ValueError as exc:
                return str(exc)
            shown = ", ".join(left) if left else "없음"
            return f"매도 문의에서 제외했습니다.\n남은 종목: {shown}"
        try:
            codes = add_sell_ask_code(args[0])
        except ValueError as exc:
            return str(exc)
        shown = ", ".join(codes)
        return (
            f"매도 문의 종목: {shown}\n"
            "이 종목만 텔레그램 승인 후 매도하고, 나머지는 자동으로 진행합니다."
        )

    def _cmd_budget(self, args: list[str]) -> str:
        from trading.account_settings import set_daily_trade_pct, set_order_size_pct

        if not args:
            return self.strategy.budget_text()
        head = args[0].lower()
        if head in ("order", "buy", "주문", "매수"):
            if len(args) < 2:
                return "사용법: /budget order 2"
            try:
                pct = set_order_size_pct(args[1])
            except ValueError as exc:
                return str(exc)
            return f"1회 매수 {pct:g}% 로 설정했습니다.\n" + self.strategy.budget_text()
        if head in ("day", "daily", "하루"):
            if len(args) < 2:
                return "사용법: /budget 10"
            target = args[1]
        else:
            target = args[0]
        try:
            pct = set_daily_trade_pct(target)
        except ValueError as exc:
            return str(exc)
        return f"하루 한도 {pct:g}% 로 설정했습니다.\n" + self.strategy.budget_text()

    def _cmd_strategy(self, _args: list[str]) -> str:
        return self.strategy.get_rules_summary()

    def _cmd_news(self, _args: list[str]) -> str:
        return self.strategy.get_news_briefing()

    def _cmd_status(self, _args: list[str]) -> str:
        return self.strategy.build_account_status()

    def _cmd_balance(self, _args: list[str]) -> str:
        return self.strategy.build_balance_detail()

    def _cmd_portfolio(self, _args: list[str]) -> str:
        return self.strategy.build_account_dashboard()

    def _cmd_rank(self, _args: list[str]) -> str:
        items = self.client.get_trade_value_rank(top_n=5)
        if not items:
            return "순위 데이터가 없습니다."

        lines = ["【거래대금 상위 5】"]
        for item in items:
            rank = item.get("now_rank", "?")
            name = item.get("stk_nm", "")
            code = self.client.normalize_stock_code(item.get("stk_cd", ""))
            price = item.get("cur_prc", "")
            amount = item.get("trde_prica", "")
            lines.append(f"{rank}. {name}({code}) {price} / {amount}")
        return "\n".join(lines)

    def _manual_order_market_guard(self, action: str) -> str | None:
        """모의/정규장 시장가 주문은 장중에만 허용."""
        if is_market_open():
            return None
        status = market_status_text()
        return (
            f"【{action} 불가】 현재 {status}입니다.\n"
            "모의투자는 정규장(09:00~15:30)에만 시장가 주문이 가능합니다.\n"
            "인자 예: /buy 005930 1  ·  /sell 035420 1"
        )

    def _manual_buy_needs_confirm(self, code: str, qty: int) -> bool:
        if qty > int(position_max_qty):
            return True
        price = self._last_known_price(code)
        if price > 0 and qty * price > int(position_target_krw) * 3:
            return True
        return False

    def _last_known_price(self, code: str) -> int:
        parse_price = getattr(self.client, "parse_price", None)
        try:
            holdings = self.client.get_holdings() or []
        except Exception:
            return 0
        for item in holdings:
            item_code = self.client.normalize_stock_code(item.get("stk_cd", ""))
            if item_code != code:
                continue
            raw = item.get("cur_prc", "0")
            if callable(parse_price):
                try:
                    return int(parse_price(raw) or 0)
                except Exception:
                    return 0
            try:
                return abs(int(str(raw).replace(",", "") or 0))
            except (TypeError, ValueError):
                return 0
        return 0

    def _cmd_buy(self, args: list[str], *, confirmed: bool = False) -> str:
        if not args:
            return "사용법: /buy 종목코드 [수량]\n\n" + self._holding_code_menu()
        blocked = self._manual_order_market_guard("매수")
        if blocked:
            return blocked
        code = self.client.normalize_stock_code(args[0])
        try:
            qty = int(args[1]) if len(args) > 1 else int(default_order_qty)
        except ValueError:
            return "사용법: /buy 종목코드 [수량]  (수량은 정수)"
        if qty <= 0:
            return "수량은 1주 이상이어야 합니다."
        price = self._last_known_price(code)
        blocked_budget = self.strategy.manual_buy_block(qty, price)
        if blocked_budget:
            return blocked_budget
        if not confirmed and self._manual_buy_needs_confirm(code, qty):
            return (
                f"확인: `/buyok {code} {qty}`\n"
                f"수량이 자동 한도를 넘습니다 ({qty}주)."
            )

        result = self.client.buy_market(code, qty, dmst_stex_tp=dmst_stex_tp)
        ord_no = result.get("ord_no", "")
        lines = [
            f"[매수] {code} {qty}주",
            f"{result.get('return_msg', '')} (주문번호: {ord_no})",
        ]
        fill_msg = self.strategy.check_order_fill(ord_no, code)
        if fill_msg:
            lines.append(fill_msg)
            threading.Thread(target=self.notify, args=(fill_msg,), daemon=True).start()
        fill_price = self.strategy.latest_fill_price(ord_no) or price
        try:
            self.strategy.journal.log(
                "buy_order",
                code=code,
                name=code,
                qty=qty,
                price=fill_price,
                reason="수동매수(웹/텔레그램)",
                ord_no=ord_no,
            )
        except Exception:
            pass
        self.strategy._note_buy_notional(qty, fill_price or 0)
        try:
            self.strategy.positions.register(
                code, code, fill_price or 0, entry_qty=qty
            )
        except Exception:
            pass
        self.strategy._invalidate_holdings_cache()
        return "\n".join(lines)

    def _cmd_buyok(self, args: list[str]) -> str:
        if len(args) < 2:
            return "사용법: /buyok 종목코드 수량"
        return self._cmd_buy(args, confirmed=True)

    def _cmd_sell(self, args: list[str]) -> str:
        if not args:
            return "사용법: /sell 종목코드 [수량]\n\n" + self._holding_code_menu()
        blocked = self._manual_order_market_guard("매도")
        if blocked:
            return blocked
        code = self.client.normalize_stock_code(args[0])
        try:
            qty = int(args[1]) if len(args) > 1 else int(default_order_qty)
        except ValueError:
            return "사용법: /sell 종목코드 [수량]  (수량은 정수)"
        if qty <= 0:
            return "수량은 1주 이상이어야 합니다."

        holdings = self.client.get_holdings()
        sellable = 0
        name = code
        purchase_price = 0
        current_price = 0
        for item in holdings:
            if self.client.normalize_stock_code(item.get("stk_cd", "")) == code:
                sellable = self.client.parse_qty(item.get("trde_able_qty", "0"))
                name = item.get("stk_nm", code) or code
                purchase_price = self.client.parse_price(item.get("pur_pric", "0"))
                current_price = self.client.parse_price(item.get("cur_prc", "0"))
                break
        if sellable <= 0:
            return (
                f"【매도 불가】 {code}\n"
                "매매가능수량 0주입니다. (결제 대기·미체결 확인)"
            )
        if qty > sellable:
            qty = sellable

        result = self.client.sell_market(code, qty, dmst_stex_tp=dmst_stex_tp)
        ord_no = result.get("ord_no", "")
        state = self.strategy.positions.get(code)
        entry_price = (
            state.entry_price
            if state and state.entry_price > 0
            else purchase_price
        )
        profit_pct = None
        if entry_price > 0 and current_price > 0:
            from trading.market_utils import calc_profit_pct

            profit_pct = calc_profit_pct(entry_price, current_price)
        try:
            self.strategy.journal.log(
                "sell_order",
                code=code,
                name=name,
                qty=qty,
                price=current_price or None,
                profit_pct=profit_pct,
                reason="수동매도(웹/텔레그램)",
                ord_no=ord_no,
            )
        except Exception:
            pass
        if qty >= sellable:
            try:
                self.strategy.positions.mark_exit(code)
                self.strategy.positions.remove(code)
            except Exception:
                pass
        self.strategy._invalidate_holdings_cache()
        lines = [
            f"[매도] {name}({code}) {qty}주",
            f"{result.get('return_msg', '')} (주문번호: {ord_no})",
        ]
        fill_msg = self.strategy.check_order_fill(
            ord_no, code, sell_tp="1", stk_nm=name
        )
        if fill_msg:
            lines.append(fill_msg)
            threading.Thread(target=self.notify, args=(fill_msg,), daemon=True).start()
        return "\n".join(lines)

    def _cmd_sellok(self, args: list[str]) -> str:
        if not args:
            return "사용법: /sellok 종목코드"
        blocked = self._manual_order_market_guard("매도")
        if blocked:
            return blocked
        code = self.client.normalize_stock_code(args[0])
        getter = getattr(self.strategy.proposals, "get_pending", None)
        prop = getter(code) if callable(getter) else None
        if prop is None:
            return f"【매도 제안】 {code} 대기 중인 제안이 없습니다."
        return self.strategy.execute_approved_sell(prop.id)

    def _cmd_sellhold(self, args: list[str]) -> str:
        if not args:
            return "사용법: /sellhold 종목코드"
        code = self.client.normalize_stock_code(args[0])
        getter = getattr(self.strategy.proposals, "get_pending", None)
        prop = getter(code) if callable(getter) else None
        if prop is None:
            return f"【매도 제안】 {code} 대기 중인 제안이 없습니다."
        return self.strategy.hold_sell_proposal(prop.id)

    def handle_callback_data(self, data: str) -> str:
        parts = (data or "").split(":")
        if len(parts) != 3 or parts[0] != "sell":
            return "알 수 없는 버튼입니다."
        action, pid = parts[1], parts[2]
        if action == "ok":
            return self.strategy.execute_approved_sell(pid)
        if action == "hold":
            return self.strategy.hold_sell_proposal(pid)
        if action == "no":
            return self.strategy.ignore_sell_proposal(pid)
        return "알 수 없는 버튼입니다."

    def _cmd_auto(self, args: list[str]) -> str:
        if not args:
            state = "ON" if self.strategy.enabled else "OFF"
            return f"자동매매: {state}\n사용법: /auto on 또는 /auto off"

        action = args[0].lower()
        if action in ("on", "start", "1"):
            self.strategy.enable()
            set_auto_trading_enabled(True)
            if getattr(self, "_owns_auto_loop", True):
                self._start_auto_loop()
                threading.Thread(
                    target=self._run_auto_cycle_silent_check,
                    daemon=True,
                ).start()
                return (
                    f"자동매매 시작 ({effective_auto_interval_sec()}초 · "
                    f"{mode_label()})\n"
                    "알림: 체결·매수·매도·실패 시에만 전송\n"
                    "계좌·보유: /portfolio"
                )
            return (
                "자동매매 설정 ON\n"
                "매매 루프는 봇 프로세스(ai-stock-bot)가 수행합니다."
            )
        if action in ("off", "stop", "0"):
            self.strategy.disable()
            set_auto_trading_enabled(False)
            if getattr(self, "_owns_auto_loop", True):
                self._stop_auto_loop()
            return "자동매매 중지"
        return "사용법: /auto on 또는 /auto off"

    def _start_auto_loop(self) -> None:
        if self._auto_thread and self._auto_thread.is_alive():
            return
        self._stop_auto.clear()

        def loop() -> None:
            while not self._stop_auto.is_set():
                if self._stop_auto.wait(effective_auto_interval_sec()):
                    break
                saved = get_auto_trading_enabled()
                if saved is False:
                    self.strategy.disable()
                elif saved is True:
                    self.strategy.enable()
                if self.strategy.enabled:
                    self._run_auto_cycle_silent_check()

        self._auto_thread = threading.Thread(target=loop, daemon=True)
        self._auto_thread.start()

    def _stop_auto_loop(self) -> None:
        self._stop_auto.set()

    def _restart_auto_loop(self) -> None:
        """모드 변경 등으로 점검 주기가 바뀔 때 자동 루프 재시작."""
        self._stop_auto_loop()
        if self._auto_thread and self._auto_thread.is_alive():
            self._auto_thread.join(timeout=5)
        self._auto_thread = None
        if self.strategy.enabled:
            self._start_auto_loop()

    def handle_command(self, text: str) -> str | None:
        text = text.strip()
        if not text.startswith("/"):
            return None

        parts = text.split()
        command = parts[0].split("@")[0]
        args = parts[1:]

        handler = self._commands().get(command)
        if not handler:
            return f"알 수 없는 명령: {command}\n/help 로 명령어를 확인하세요."

        try:
            return handler(args)
        except KiwoomAPIError as exc:
            return f"API 오류: {exc}"
        except requests.HTTPError as exc:
            status = exc.response.status_code if exc.response is not None else "?"
            return f"HTTP 오류 ({status}): {exc}"
        except requests.RequestException as exc:
            return f"네트워크 오류: {exc}"
        except (ValueError, IndexError) as exc:
            return f"입력 오류: {exc}"
        except Exception as exc:
            return f"처리 오류: {exc}"

    def _fetch_updates(self, offset: int | None) -> list[dict]:
        if not GET_UPDATES_URL:
            raise RuntimeError("Telegram token 미설정")
        params: dict = {"timeout": POLL_TIMEOUT}
        if offset is not None:
            params["offset"] = offset

        response = requests.get(
            GET_UPDATES_URL,
            params=params,
            timeout=POLL_TIMEOUT + 10,
        )
        response.raise_for_status()
        data = response.json()
        if not data.get("ok"):
            raise RuntimeError(f"Telegram API 오류: {json.dumps(data, ensure_ascii=False)}")
        return data.get("result", [])

    def _skip_backlog(self) -> int | None:
        updates = self._fetch_updates(offset=None)
        if not updates:
            return None
        return updates[-1]["update_id"] + 1

    def _handle_update(self, update: dict) -> None:
        cq = update.get("callback_query")
        if cq:
            self._handle_callback_query(cq)
            return
        message = update.get("message")
        if not message:
            return
        if TARGET_CHAT_ID is None or message.get("chat", {}).get("id") != TARGET_CHAT_ID:
            return
        if (message.get("from") or {}).get("is_bot"):
            return

        text = message.get("text")
        if not text:
            return

        print(f"수신: {text!r}")
        reply = self.handle_command(text)
        if reply:
            print(f"응답: {reply[:80]}...")
            send_message(reply)

    def _handle_callback_query(self, cq: dict) -> None:
        message = cq.get("message") or {}
        chat = message.get("chat") or {}
        if TARGET_CHAT_ID is None or chat.get("id") != TARGET_CHAT_ID:
            return
        data = str(cq.get("data") or "")
        cq_id = str(cq.get("id") or "")
        reply = self.handle_callback_data(data)
        try:
            if cq_id:
                answer_callback_query(cq_id, text=(reply or "")[:200])
        except requests.RequestException:
            pass
        if reply:
            send_message(reply)

    def run(self) -> None:
        if not telegram_token or TARGET_CHAT_ID is None:
            raise RuntimeError(
                "텔레그램 설정이 비어 있습니다. "
                "config/local_secrets.py 또는 환경변수(TELEGRAM_CHAT_ID, TELEGRAM_BOT_TOKEN)를 설정하세요."
            )
        offset = self._skip_backlog()
        mode = "모의투자" if use_paper else "실전투자"
        strat = mode_label()
        startup = (
            f"키움 자동매매 봇 시작 ({mode} · {strat})\n"
            "/help 로 명령어를 확인하세요."
        )
        print(startup)
        self.notify(startup)
        print(f"채팅 {TARGET_CHAT_ID} 명령 대기 중... (종료: Ctrl+C)")

        while True:
            try:
                updates = self._fetch_updates(offset)
                for update in updates:
                    try:
                        self._handle_update(update)
                    except Exception as exc:
                        print(f"업데이트 처리 오류, 건너뜀: {exc}")
                    offset = update["update_id"] + 1
            except KeyboardInterrupt:
                self.strategy.disable()
                self._stop_auto_loop()
                self.client.revoke_token()
                self.notify("자동매매 봇을 종료합니다.")
                print("\n종료합니다.")
                break
            except requests.RequestException as exc:
                print(f"요청 오류, 5초 후 재시도: {exc}")
                time.sleep(5)
