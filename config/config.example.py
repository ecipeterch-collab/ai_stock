# Kiwoom Open API URLs
real_host_url = "https://api.kiwoom.com"
real_socket_url = "wss://api.kiwoom.com:10000"
paper_host_url = "https://mockapi.kiwoom.com"
paper_socket_url = "wss://mockapi.kiwoom.com:10000"

# Copy this file to config.py.
# Secrets are loaded from environment variables or config/local_secrets.py (not committed).
real_app_key = ""
real_app_secret = ""
paper_app_key = ""
paper_app_secret = ""
telegram_chat_id = ""
telegram_token = ""

use_paper = True
dmst_stex_tp = "KRX"  # 주문: KRX | NXT | SOR (모의투자는 KRX만)
# 키움 REST API (2026-06 ATS/NXT·통합 시세 반영)
kiwoom_rank_stex_tp = "3"  # 거래대금순위: 1=KRX 2=NXT 3=통합
kiwoom_execution_stex_tp = "0"  # 실전 체결조회: 0=통합 1=KRX 2=NXT (모의는 코드에서 KRX 고정)
kiwoom_chart_exchange = "KRX"  # 차트: KRX | NXT | SOR(통합=_AL 접미사)
kiwoom_paper_min_request_interval_sec = 1.05
kiwoom_real_min_request_interval_sec = 0.21

# 원금·수수료 (실계좌 기준 손익 산출)
# 모의투자 기본 5억; 실전은 본인 시작 원금으로 config.py 에 설정
initial_capital_krw = 500_000_000
# 매수·매도 각각 거래대금에 적용 (%). 키움 온라인 기준 약 0.015%
trade_commission_rate_pct = 0.015
# 매도 거래대금에 적용 (%). KOSPI/KOSDAQ 증권거래세 약 0.20%
trade_sell_tax_rate_pct = 0.20

# 차트 매수 필터 (VWAP·MA·RSI·거래량) — ka10080/ka10081
chart_filter_enabled = True
chart_minute_interval = "5"
chart_min_score = 7.0  # 완화: 8→7 (기회 확대, 일봉>20MA·RSI 하드게이트 유지)
chart_score_weight = 0.5
chart_ma_fast = 5
chart_ma_slow = 20
chart_vwap_tolerance_pct = 0.3
chart_vwap_max_above_pct = 1.5  # 추격금지: VWAP +1.5% 초과 매수 금지
chart_rsi_min = 35
chart_rsi_max = 70
chart_volume_breakout_ratio = 1.3
chart_volume_pullback_max_ratio = 0.7
chart_cache_daily_ttl_sec = 1800
chart_cache_minute_ttl_sec = 90
chart_eval_max_candidates = 5
# 차트 우선: False면 모멘텀·점수 채널이 본결정
chart_primary_mode = True
chart_primary_eval_max_candidates = 10
strategy_chart_primary_max_flu_rt = 2.0  # 추격금지: 당일 +2% 초과 차트우선 매수 금지

# Opening Range Breakout (시초 15분 고가 돌파)
orb_enabled = True
orb_range_start = "09:00"
orb_range_end = "09:15"
orb_trade_end = "10:00"
orb_volume_breakout_ratio = 1.3
orb_require_above_vwap = True
orb_min_range_pct = 0.2
orb_max_range_pct = 6.0
orb_score_bonus = 4.0
orb_wait_for_range = True
orb_morning_momentum_only = True

# 노트 기본 매매법 (MA 기울기·캔들·차트형) — 차트 필터 가점/하드게이트
notebook_strategy_enabled = True
notebook_require_ma_uptrend = False  # 장기MA 상승 하드차단 OFF (5MA≥20MA 유지)
notebook_ma_slope_lookback = 3
notebook_candle_bonus_enabled = True
notebook_pattern_block_bearish = True
notebook_max_bonus = 5.0
notebook_bonus_big_bull = 2.0
notebook_bonus_doji_reversal = 1.5
notebook_bonus_hammer_harami = 2.0
notebook_bonus_engulfing = 2.5
notebook_bonus_morning_star = 3.0
notebook_bonus_double_bottom = 2.5
notebook_bonus_inv_head_shoulders = 2.0
notebook_bonus_bull_flag = 2.0
notebook_bonus_asc_triangle = 2.0

default_order_qty = 1
auto_interval_sec = 90
auto_max_buys_per_day = 10
fill_poll_wait_sec = 30
fill_poll_interval_sec = 2

strategy_mode = "swing"  # "scalping" | "swing" — /mode 로 런타임 변경 가능

strategy_scan_rank_top = 15
strategy_max_positions = 10
strategy_min_score = 19.0  # 진입 품질 강화 (17→19)
# 점수 묶음 상한 (추세·모멘텀·거래량·뉴스)
score_cap_trend = 10.0
score_cap_momentum = 25.0
score_cap_volume = 5.0
# 리스크: 1회 최대 손실(보수적 손절 4% 가정) 상한 + 월 손실 한도
max_risk_per_trade_pct = 0.1
monthly_loss_stop_pct = 2.0
monthly_cache_ttl_sec = 600  # 월 손익 캐시 갱신 주기(초)
top_volume_rank_n = 30

# 포지션 사이징: 1주 고정 대신 종목당 목표 금액으로 수량 산정
position_sizing_enabled = True
position_target_krw = 1_000_000  # 종목당 목표 투입 금액(원)
position_min_qty = 1
position_max_qty = 100
# 하루 매수 합계·1회 매수 금액은 보유자금(결제 예수금+보유평가)의 %.
# 실행 중 변경: /budget 10  ·  /budget order 2
daily_trade_pct = 10
order_size_pct = 10
position_addon_enabled = True
position_addon_min_drop_pct = 5.0
position_addon_quality_max_rank = 15
position_addon_momentum_min_peak_pct = 0.5
position_addon_max_per_day = 2
position_addon_max_qty_multiplier = 3.0

strategy_stop_loss_pct = 4.0  # 시총 대형 손절 (%)
strategy_swing_stop_confirm_cycles = 2  # 손절 확인: 연속 N회 충족 시 매도 (장중 눌림 오손절 방지)
# 고정 시총 대형 유니버스 — 이 종목만 오버나잇·넓은 손절·본전스탑
mega_cap_codes = (
    "005930",  # 삼성전자
    "005935",  # 삼성전자우
    "000660",  # SK하이닉스
    "005380",  # 현대차
    "000270",  # 기아
    "035420",  # NAVER
    "068270",  # 셀트리온
    "105560",  # KB금융
    "055550",  # 신한지주
    "373220",  # LG에너지솔루션
)
strategy_other_stop_loss_pct = 2.5
strategy_other_trail_activate_pct = 1.5
strategy_other_trail_drawdown_pct = 1.0
strategy_other_eod_sell_all = True
strategy_other_flatten_overnight = True
# 스윙 매도: 재해 손절(−5%)은 항상 자동.
# 4시간봉 신호는 /sellask 로 지정한 종목만 텔레그램 문의하고, 나머지는 자동 매도.
advise_sells_enabled = True
strategy_disaster_stop_pct = 5.0
advise_sell_ignore_cooldown_min = 20
# 아침 모멘텀 채널: 장 초반 순위 급등 + 상승 중 종목 허용 (러너 포착)
strategy_momentum_buy_enabled = False  # 추격금지: 아침 모멘텀(+2~+4% 추격) 채널 OFF
strategy_momentum_window_end = "10:00"
strategy_momentum_min_flu_rt = 2.0
strategy_momentum_max_flu_rt = 4.0
strategy_momentum_optimal_flu_rt = 3.0
strategy_momentum_min_rank_improve = 10
# 본전스탑/수익보호: 1주 포지션도 작동 (부분익절 게이트 없음)
# 본전스탑은 2주+이면 50%만 매도하고 잔량은 더 넓은 폭으로 트레일
# 본전스탑·수익보호는 한 번 터치로 안 팔고 다음 점검까지 확인
# 분봉 거래량: 평균 대비 낮으면 대기, 높으면 즉시 청산
strategy_swing_breakeven_activate_pct = 3.0
strategy_swing_breakeven_floor_pct = 0.5
strategy_swing_protect_trailing_activate_pct = 5.0
strategy_swing_protect_trailing_drawdown_pct = 1.5
strategy_swing_be_remainder_drawdown_pct = 3.0
strategy_swing_exit_confirm_cycles = 2
strategy_swing_exit_vol_lookback = 20
strategy_swing_exit_vol_light_ratio = 0.8
strategy_swing_exit_vol_heavy_ratio = 1.5
# 정체 청산(time-stop): 0이면 비활성 (손절·익절·트레일·장마감만 사용)
strategy_swing_stagnation_minutes = 0
strategy_swing_stagnation_max_profit_pct = 0.5
# 손실 종목 재진입 차단: 최근 손실 청산 종목은 일정 시간 재매수 금지
strategy_loser_reentry_cooldown_hours = 48.0
strategy_swing_take_profit_pct = 4.0  # 구 설정(미사용). 아래 손절 1.5배 익절을 사용.
strategy_swing_tp_mega_pct = 6.0  # 대형 익절: 손절 -4% x 1.5
strategy_swing_tp_other_pct = 3.75  # 그외 익절: 손절 -2.5% x 1.5
strategy_swing_top_volume_tp1_pct = 15.0
strategy_swing_top_volume_tp2_pct = 20.0
strategy_swing_trailing_activate_pct = 12.0
strategy_swing_trailing_drawdown_pct = 2.0
strategy_exit_use_limit_orders = True
strategy_exit_limit_price_ticks = 2
strategy_take_profit_pct = 10.0
strategy_take_profit_partial_pct = 10.0
strategy_partial_sell_ratio = 0.5
strategy_trailing_activate_pct = 12.0
strategy_trailing_drawdown_pct = 2.0
strategy_breakeven_activate_pct = 12.0
strategy_breakeven_floor_pct = 5.0
# 눌림목 구간 집중 (flu -3~+1%, optimal 0.0) — 대형주 횡보·과열추격 차단
strategy_min_flu_rt = -2.5
strategy_max_flu_rt = 0.5
strategy_optimal_flu_rt = 0.0
strategy_min_rank_improve = 1
strategy_min_bullish_count = 8
strategy_weak_market_sentiment = -0.50
strategy_weak_market_min_bullish_count = 3
strategy_block_etf = True  # KODEX/TIGER 등 일반 ETF·ETN 전체 자동매수 제외
strategy_block_leveraged_etf = True  # block_etf=False 일 때만 레버리지/인버스만 제외
strategy_defensive_min_hold_minutes = 45
strategy_defensive_trailing_min_peak_pct = 3.0
strategy_defensive_skip_overnight = True  # 전일 잔량은 방어모드 제외, 손절만
strategy_reentry_cooldown_minutes = 45
strategy_trend_max_buys_per_day = 5

# 하락장 우량주 급락 매수 (스윙 전용, 약세장에서만)
strategy_crash_buy_enabled = True
strategy_crash_scan_rank_top = 30
strategy_crash_max_rank = 12
strategy_crash_min_flu_rt = -12.0
strategy_crash_max_flu_rt = -5.0
strategy_crash_optimal_flu_rt = -7.0
strategy_crash_min_score = 20.0
strategy_crash_max_buys_per_day = 3
strategy_crash_max_bullish_count = 2
strategy_crash_max_news_risk = 0.50
strategy_crash_reentry_cooldown_minutes = 90
strategy_circuit_recent_sells = 5
strategy_circuit_max_losses = 4
strategy_circuit_consecutive_losses = 3
strategy_circuit_cooldown_minutes = 60
strategy_circuit_stop_for_day_consecutive_losses = 5
# 매수 시간: 09:30~10:00 모멘텀, 10:00~14:00 국면 허용 채널만 (횡보는 신규매수 없음)
strategy_buy_morning_start = "09:10"
strategy_buy_morning_end = "10:00"
strategy_buy_afternoon_start = "10:00"
strategy_buy_afternoon_end = "14:00"
strategy_eod_cut_loss_time = "15:10"
strategy_eod_cut_loss_enabled = False  # False: 장마감 손실 강제청산 안 함
strategy_eod_sell_time = "15:20"
strategy_eod_sell_enabled = True
strategy_swing_eod_sell_all = False
strategy_swing_eod_sell_if_below_pct = 0.0
strategy_eod_profit_min_pct = 1.0  # 장마감 강제 익절이 켜져 있을 때 기준(순수 스윙은 OFF라 미사용)
strategy_eod_profit_take_enabled = False  # 순수 스윙: 장마감 강제 익절 OFF
strategy_position_sync_grace_minutes = 15
strategy_portfolio_heat_limit = 2
strategy_portfolio_heat_pct = -1.0

news_enabled = True
news_cache_minutes = 20
news_max_headlines = 24
# 복합 뉴스 필터: 고위험·극단부정·(부정+리스크) 동반 시 차단
news_block_buy_sentiment = -0.70
news_block_buy_sentiment_hard = -0.90
news_block_buy_risk_floor = 0.20
news_block_buy_risk_score = 0.70
news_defensive_sell_sentiment = -0.45
news_force_reduce_risk_score = 0.75
news_score_boost_positive = 3.0
news_score_penalty_negative = -4.0
news_score_min = -6.0  # 뉴스 점수 하한
news_score_max = 3.0  # 뉴스 점수 상한
news_defensive_loss_pct = -2.0

news_override_when_market_bullish = True
# 강세장 오버라이드는 키워드 리스크 점수와 무관 (지정학 RSS 노이즈 대응)
news_override_max_risk_score = 1.0
news_override_min_bullish_ratio = 0.25
news_override_allow_buy_sentiment_floor = -0.75
news_override_disable_defensive_mode = True
news_override_disable_buy_block = False  # 매수 차단 완화 폐지(하드블록). 미사용 플래그.
# 뉴스 필터 차순위: 기술 신호 우선, 뉴스는 점수 페널티·극단 차단만
news_filter_secondary = True
news_secondary_extra_penalty = -6.0

# 시장 국면 감지 — 채널별 매수 on/off (trading/market_regime.py)
regime_enabled = True
regime_scan_top = 30
regime_bull_min_bullish_ratio = 0.50
regime_bear_max_bullish_ratio = 0.30
regime_high_vol_min_avg_abs_flu_rt = 2.5
regime_high_vol_min_news_risk = 0.65
# 모멘텀·차트 집중: 눌림/트렌드 공회전(횡보·고변동) 축소
regime_bull_channels = ("momentum", "pullback", "addon")
regime_sideways_channels = ("addon",)  # 횡보: 신규매수 없음, 추가매수만
regime_bear_channels = ("crash", "addon")
regime_high_vol_channels = ("momentum", "crash", "addon")  # 눌림 제거
# 약세장 눌림 매수 완화: 약세에도 눌림 채널을 열되 엄격 조건 적용
strategy_bear_pullback_enabled = True  # False면 종전대로 약세 신규매수 차단
strategy_bear_max_buys_per_day = 2
strategy_bear_chart_min_score = 12.0  # 일반 7.0보다 엄격 (만점 15)
strategy_bear_pullback_max_qty = 1  # 약세 눌림 1회 최대 수량 (안전장치)
# 횡보·고변동 눌림 완화: 눌림 채널을 열되 약세와 같은 엄격 조건 적용
strategy_chop_pullback_enabled = True  # False면 종전대로 횡보·고변동 신규매수 차단
strategy_chop_max_buys_per_day = 2
strategy_chop_chart_min_score = 12.0  # 일반 7.0보다 엄격 (만점 15)
# 장마감 매수 0건 알림
strategy_eod_nobuy_alert_enabled = True

# 드로다운 스케일 매수 — 벤치마크 MDD에 따른 포지션 배수
drawdown_scale_enabled = True
drawdown_benchmark_code = "069500"  # KODEX 200
drawdown_lookback_days = 60
drawdown_mdd_tier1_pct = 5.0
drawdown_mdd_tier2_pct = 10.0
drawdown_mdd_tier3_pct = 20.0
drawdown_scale_tier1_mult = 1.0
drawdown_scale_tier2_mult = 1.25
drawdown_scale_tier3_mult = 1.5
drawdown_scale_tier4_mult = 2.0
drawdown_scale_max_mult = 2.5
drawdown_scale_channel_boost = ("crash",)
drawdown_scale_momentum_mult_cap = 1.0

notify_on_auto_events_only = True
# 매수 후보 텔레그램: 같은 목록은 생략, 목록이 바뀌어도 이 간격 안에는 재알림 없음.
buy_watchlist_notify_interval_min = 15
# 체결·잔고 조회 실패 텔레그램 반복 알림 간격(초). 같은 오류는 이 시간 동안 생략.
api_error_notify_cooldown_sec = 1800

# Web dashboard (run_web.py) — 외부 접속 시 반드시 강한 비밀번호·HTTPS/VPN 사용
# Tailscale Serve / Caddy 사용 시 127.0.0.1 권장 (docs/REMOTE_ACCESS.md)
web_host = "127.0.0.1"
web_port = 8081  # ai_coin(8080)과 동시 실행 — docs/MULTI_APP.md
futures_data_dir = "/home/ubuntu/apps/ai_coin_futures/data"  # 선물 봇 파일 브리지 (VM 기본값, PC 개발 시 로컬 경로로)
web_token_expire_hours = 24
web_tunnel_enabled = True  # OCI 실서비스는 False (nginx+Cloudflare). 이 PC 개발용만 True
web_tunnel_provider = "cloudflared"  # cloudflared | ngrok
# 고정 URL (named tunnel). 비우면 trycloudflare 임시 주소가 재시작마다 바뀜.
web_public_url = "https://stock.jhunnet.com"
web_tunnel_name = "ai-stock"  # scripts/setup-named-tunnel.ps1 로 생성

trend_auto_buy_enabled = False  # 트렌드 채널 공회전 방지 (모멘텀·차트 집중)
trend_min_theme_hits = 2
trend_dip_min_flu_rt = -5.0
trend_dip_max_flu_rt = 3.0
trend_min_pick_score = 12.0
trend_news_cache_minutes = 25
trend_use_fallback_themes = True
trend_fallback_theme_count = 3

scalping_auto_interval_sec = 30
scalping_max_buys_per_day = 10
scalping_max_positions = 5
scalping_scan_rank_top = 30
scalping_min_score = 15.0
scalping_take_profit_pct = 0.9
scalping_quick_profit_pct = 0.45
scalping_stop_loss_pct = 1.0
hard_stop_loss_pct = 5.0
daily_loss_stop_pct = 5.0
scalping_trailing_activate_pct = 0.55
scalping_trailing_drawdown_pct = 0.3
scalping_breakeven_activate_pct = 0.4
scalping_breakeven_floor_pct = 0.08
scalping_momentum_stall_min_peak_pct = 0.35
scalping_momentum_stall_drop_pct = 0.25
scalping_min_flu_rt = 0.3
scalping_max_flu_rt = 7.0
scalping_optimal_flu_rt = 2.2
scalping_min_rank_improve = 1
scalping_min_bullish_count = 3
scalping_max_hold_minutes = 25
scalping_min_hold_minutes_for_quick_exit = 2
scalping_min_hold_seconds_for_stop_loss = 60
scalping_emergency_stop_loss_multiple = 3.0
scalping_buy_morning_start = "09:00"
scalping_buy_morning_end = "11:30"
scalping_buy_afternoon_start = "13:00"
scalping_buy_afternoon_end = "15:00"
scalping_eod_cut_loss_time = "15:08"
scalping_eod_sell_time = "15:15"
scalping_portfolio_heat_limit = 3
scalping_portfolio_heat_pct = -1.0
scalping_disable_trend_buy = False

scalping_reentry_cooldown_minutes = 8
scalping_trend_max_buys_per_day = 1

scalping_circuit_recent_sells = 5
scalping_circuit_max_losses = 5
scalping_circuit_consecutive_losses = 5
scalping_circuit_cooldown_minutes = 15
scalping_circuit_stop_for_day_consecutive_losses = 8

scalping_exit_use_limit_orders = True
scalping_exit_limit_price_ticks = 2
