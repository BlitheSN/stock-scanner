import yfinance as yf
import pandas as pd
import requests
import os
from datetime import datetime, timezone, timedelta

def get_hkt_now():
    return datetime.now(timezone.utc) + timedelta(hours=8)

def get_scan_mode():
    mode = os.getenv("SCAN_MODE", "").upper()
    if mode in ["US", "HK", "BOTH"]:
        return mode
    hkt_hour = get_hkt_now().hour
    if hkt_hour == 9:
        return "US"
    if hkt_hour == 16:
        return "HK"
    return "BOTH"

with open('tickers.txt') as f:
    all_tickers = [t.strip() for t in f if t.strip()]

HK_TICKERS = [t for t in all_tickers if t.endswith(".HK")]
US_TICKERS = [t for t in all_tickers if not t.endswith(".HK")]

def scan_list(tickers, is_hk=False):
    results = []
    for t in tickers:
        try:
            stock = yf.Ticker(t)
            df = stock.history(period="100d", auto_adjust=True)
            if len(df) < 30:
                continue
            if isinstance(df.columns, pd.MultiIndex):
                df.columns = df.columns.get_level_values(0)

            # 港股過濾細市值
            if is_hk:
                try:
                    mcap = stock.info.get('marketCap', 0) or 0
                    if mcap and mcap < 20000000000:
                        continue
                except:
                    pass

            close = df['Close']
            vol = df['Volume']
            ema12 = close.ewm(span=12, adjust=False).mean()
            ema25 = close.ewm(span=25, adjust=False).mean()

            avg_vol = vol.iloc[-21:-1].mean()
            vol_ratio = vol.iloc[-1] / avg_vol if avg_vol > 0 else 0
            cross = (ema12.iloc[-2] < ema25.iloc[-2]) and (ema12.iloc[-1] > ema25.iloc[-1])

            if vol_ratio > 1.5 and cross:
                results.append({
                    'date': get_hkt_now().strftime("%Y-%m-%d"),
                    'Ticker': t,
                    'Close': round(float(close.iloc[-1]), 2),
                    'EMA12': round(float(ema12.iloc[-1]), 2),
                    'EMA25': round(float(ema25.iloc[-1]), 2),
                    'Vol_Ratio': round(float(vol_ratio), 2),
                    'Volume': int(vol.iloc[-1])
                })
        except Exception as e:
            print(f"{t} error: {e}")
            continue
    return results

MODE = get_scan_mode()
print(f"Mode: {MODE} | HKT: {get_hkt_now().strftime('%Y-%m-%d %H:%M')}")

us_results = []
hk_results = []
if MODE in ["US", "BOTH"]:
    us_results = scan_list(US_TICKERS, is_hk=False)
if MODE in ["HK", "BOTH"]:
    hk_results = scan_list(HK_TICKERS, is_hk=True)

# 寫 history - 用 append，唔會洗晒舊紀錄
for file, rows in [("ema_triggers_history_us.csv", us_results), ("ema_triggers_history_hk.csv", hk_results)]:
    if rows:
        df_new = pd.DataFrame(rows)
        if os.path.exists(file):
            df_all = pd.concat([pd.read_csv(file), df_new], ignore_index=True)
            df_all = df_all.drop_duplicates(subset=["date", "Ticker"], keep="last")
        else:
            df_all = df_new
        df_all.to_csv(file, index=False)

msg = f"🚀 EMA金叉觸發 {get_hkt_now().strftime('%Y-%m-%d %H:%M HKT')} ({MODE})\n"
if MODE in ["US", "BOTH"]:
    msg += f"\n🇺🇸 美股: {len(us_results)}隻\n"
    msg += "\n".join([f"{r['Ticker']} {r['Close']:.2f} 量{r['Vol_Ratio']:.2f}x" for r in sorted(us_results, key=lambda x: x['Vol_Ratio'], reverse=True)]) if us_results else "今日0隻"
    msg += "\n"
if MODE in ["HK", "BOTH"]:
    msg += f"\n🇭🇰 港股: {len(hk_results)}隻\n"
    msg += "\n".join([f"{r['Ticker']} {r['Close']:.2f} 量{r['Vol_Ratio']:.2f}x" for r in sorted(hk_results, key=lambda x: x['Vol_Ratio'], reverse=True)]) if hk_results else "今日0隻"

print(msg)

phone = os.environ.get('CALLMEBOT_PHONE')
apikey = os.environ.get('CALLMEBOT_APIKEY')
if phone and apikey:
    url = f"https://api.callmebot.com/whatsapp.php?phone={phone}&text={requests.utils.quote(msg)}&apikey={apikey}"
    requests.get(url, timeout=20)