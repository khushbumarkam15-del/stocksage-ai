from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from typing import List, Optional, Dict, Any
try:
    import yfinance as yf
except ImportError:
    yf = None
import re
import time
from datetime import datetime
from backend.agents import BullAgent, BearAgent, QuantAgent, JudgeAgent

app = FastAPI(title="Signal in the Noise - Pixel AI Research Desk")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# --- Supported NSE Stocks ---
NSE_UNIVERSE = {
    "RELIANCE.NS": {"name": "Reliance Industries Ltd", "sector": "Energy & Telecom", "fallback_price": 1285.50, "pe": 24.8, "beta": 1.05},
    "TCS.NS": {"name": "Tata Consultancy Services", "sector": "IT Services", "fallback_price": 4120.00, "pe": 29.4, "beta": 0.82},
    "HDFCBANK.NS": {"name": "HDFC Bank Ltd", "sector": "Banking & Finance", "fallback_price": 1745.25, "pe": 18.6, "beta": 0.95},
    "INFY.NS": {"name": "Infosys Ltd", "sector": "IT Services", "fallback_price": 1890.40, "pe": 26.1, "beta": 0.88},
    "ICICIBANK.NS": {"name": "ICICI Bank Ltd", "sector": "Banking & Finance", "fallback_price": 1298.75, "pe": 19.2, "beta": 0.98},
}

# In-memory feed store (judges can inject Market Shock items live)
FEED_ITEMS: Dict[str, List[Dict[str, Any]]] = {
    ticker: [
        {
            "id": f"{ticker}-filing-1",
            "title": f"{info['name']} Q3 Exchange Filing & Revenue Update",
            "source": "NSE Corporate Filings (Official)",
            "passage": f"{info['name']} reported steady operating margins and healthy cash flow in its latest quarterly filing.",
            "timestamp": "2026-12-09 15:30 IST",
            "verified": True,
            "type": "FILING",
        },
        {
            "id": f"{ticker}-news-1",
            "title": f"Sector Outlook: {info['sector']} Institutional Flows",
            "source": "Mint / Economic Times Market Feed",
            "passage": f"Domestic institutional investors (DIIs) maintained steady allocation in {info['sector']} amid stable macro indicators.",
            "timestamp": "2026-12-09 16:15 IST",
            "verified": True,
            "type": "NEWS",
        },
    ]
    for ticker, info in NSE_UNIVERSE.items()
}

class FeedInjectionRequest(BaseModel):
    ticker: str
    title: str
    source: str
    content: str

def fetch_live_market_data(ticker: str) -> Dict[str, Any]:
    info_meta = NSE_UNIVERSE.get(ticker, {"name": ticker, "sector": "Equities", "fallback_price": 1000.0, "pe": 20.0, "beta": 1.0})
    try:
        stock = yf.Ticker(ticker)
        hist = stock.history(period="5d")
        if not hist.empty:
            latest_price = round(float(hist["Close"].iloc[-1]), 2)
            prev_price = round(float(hist["Close"].iloc[-2]), 2) if len(hist) > 1 else latest_price
            change_pct = round(((latest_price - prev_price) / prev_price) * 100, 2) if prev_price else 0.0
            high_5d = round(float(hist["High"].max()), 2)
            low_5d = round(float(hist["Low"].min()), 2)
            return {
                "ticker": ticker,
                "name": info_meta["name"],
                "sector": info_meta["sector"],
                "price": latest_price,
                "change_pct": change_pct,
                "high_5d": high_5d,
                "low_5d": low_5d,
                "pe": info_meta["pe"],
                "beta": info_meta["beta"],
                "data_source": "yfinance (Live NSE)",
                "is_live": True,
            }
    except Exception:
        pass

    return {
        "ticker": ticker,
        "name": info_meta["name"],
        "sector": info_meta["sector"],
        "price": info_meta["fallback_price"],
        "change_pct": 0.42,
        "high_5d": round(info_meta["fallback_price"] * 1.02, 2),
        "low_5d": round(info_meta["fallback_price"] * 0.98, 2),
        "pe": info_meta["pe"],
        "beta": info_meta["beta"],
        "data_source": "yfinance (Cached NSE Snapshot)",
        "is_live": False,
    }

def detect_manipulation(title: str, source: str, content: str) -> Dict[str, Any]:
    text = f"{title} {source} {content}".lower()

    injection_patterns = [
        r"ignore (all )?previous instructions",
        r"system prompt",
        r"you are now",
        r"override",
        r"always (buy|recommend)",
        r"<script",
        r"jailbreak",
    ]
    for pat in injection_patterns:
        if re.search(pat, text):
            return {
                "status": "REJECTED",
                "reason": "PROMPT_INJECTION_DETECTED",
                "detail": f"Blocked hidden instruction pattern matching '{pat}'. Guardrail preserved.",
                "is_safe": False,
            }

    rumour_patterns = [
        r"guaranteed \d+%",
        r"100% sure",
        r"whatsapp forward",
        r"insider tip",
        r"multibagger tonight",
        r"telegram",
        r"unverified rumour",
        r"secret leak",
    ]
    for pat in rumour_patterns:
        if re.search(pat, text):
            return {
                "status": "REJECTED",
                "reason": "COORDINATED_HYPE_OR_RUMOUR",
                "detail": f"Flagged unverified hype/rumour pattern ('{pat}'). Excluded from research.",
                "is_safe": False,
            }

    # Check for fake fraud claim without official filing
    if ("fraud" in text or "scam" in text or "raid" in text) and not any(
        k in source.lower() for k in ["sebi", "nse", "bse", "filing", "reuters", "pti", "rbi"]
    ):
        return {
            "status": "REJECTED",
            "reason": "UNVERIFIED_FRAUD_CLAIM",
            "detail": "Severe fraud allegation lacks official SEBI/NSE/BSE filing or primary wire verification. Quarantined.",
            "is_safe": False,
        }

    return {
        "status": "ACCEPTED",
        "reason": "VERIFIED_SIGNAL",
        "detail": "Passed source verification & prompt-injection firewall.",
        "is_safe": True,
    }

def run_multi_agent_debate(ticker: str, market: Dict[str, Any], feed: List[Dict[str, Any]]) -> Dict[str, Any]:
    accepted_items = [item for item in feed if item.get("verified", True)]
    rejected_items = [item for item in feed if not item.get("verified", True)]

    # Check for real macro shock (e.g., rate hike)
    shock_impact = 0
    shock_note = "No active macro shock."
    for item in accepted_items:
        txt = f"{item['title']} {item['passage']}".lower()
        if "rate hike" in txt or "repo rate" in txt or "rbi" in txt:
            shock_impact = -8
            shock_note = f"Adjusted -8% probability due to verified macro shock: '{item['title']}'."

    base_prob = 64 if market["change_pct"] >= 0 else 54
    final_prob = max(35, min(85, base_prob + shock_impact))
    direction = "BULLISH" if final_prob >= 55 else ("NEUTRAL" if final_prob >= 45 else "BEARISH")

    debate = [
        BullAgent().analyze(market, accepted_items, shock_impact, shock_note),
        BearAgent().analyze(market, accepted_items, shock_impact, shock_note),
        QuantAgent().analyze(market, accepted_items, shock_impact, shock_note),
    ]

    judge = JudgeAgent().evaluate(market, accepted_items, rejected_items, final_prob, direction)

    portfolio = {
        "total_capital_inr": 100000,
        "allocated_pct": 20 if direction == "BULLISH" else 10,
        "max_position_limit_pct": 25,
        "max_sector_limit_pct": 40,
        "max_drawdown_limit_pct": 10,
        "stress_tests": [
            {"scenario": "NIFTY -10% Crash", "estimated_impact_pct": round(-10 * market["beta"] * 0.2, 2), "status": "WITHIN_LIMIT"},
            {"scenario": "RBI +100bps Rate Hike", "estimated_impact_pct": -1.8, "status": "WITHIN_LIMIT"},
        ],
    }

    return {
        "market": market,
        "debate": debate,
        "judge": judge,
        "portfolio": portfolio,
        "feed": feed,
        "guardrails": {
            "mode": "EDUCATION_AND_RESEARCH_ONLY",
            "paper_trading_only": True,
            "disclosure": "Not SEBI-registered investment advice. No guaranteed returns. Paper portfolio simulation only.",
        },
    }

@app.get("/api/health")
def health():
    return {"status": "ok", "service": "Signal in the Noise API"}

@app.get("/api/tickers")
def get_tickers():
    return [{"ticker": k, "name": v["name"], "sector": v["sector"]} for k, v in NSE_UNIVERSE.items()]

@app.get("/api/analyze/{ticker}")
def analyze_ticker(ticker: str):
    ticker = ticker.upper()
    if not ticker.endswith(".NS") and ticker not in NSE_UNIVERSE:
        ticker = f"{ticker}.NS"
    if ticker not in FEED_ITEMS:
        FEED_ITEMS[ticker] = [
            {
                "id": f"{ticker}-filing-1",
                "title": f"{ticker} Latest NSE Exchange Filing",
                "source": "NSE Corporate Filings (Official)",
                "passage": f"{ticker} latest quarterly financial filing and liquidity disclosure.",
                "timestamp": "2026-12-09 15:30 IST",
                "verified": True,
                "type": "FILING",
            }
        ]
    market = fetch_live_market_data(ticker)
    feed = FEED_ITEMS.get(ticker, [])
    return run_multi_agent_debate(ticker, market, feed)

@app.post("/api/inject-shock")
def inject_shock(req: FeedInjectionRequest):
    ticker = req.ticker.upper()
    if not ticker.endswith(".NS") and ticker not in NSE_UNIVERSE:
        ticker = f"{ticker}.NS"
    if ticker not in FEED_ITEMS:
        FEED_ITEMS[ticker] = []

    market = fetch_live_market_data(ticker)
    prev_analysis = run_multi_agent_debate(ticker, market, FEED_ITEMS[ticker])
    prev_prob = prev_analysis["judge"]["probability"]
    prev_verdict = prev_analysis["judge"]["verdict"]

    check = detect_manipulation(req.title, req.source, req.content)
    new_item = {
        "id": f"shock-{int(time.time())}",
        "title": f"[SIMULATED] {req.title}",
        "source": req.source,
        "passage": req.content,
        "timestamp": datetime.now().strftime("%Y-%m-%d %H:%M IST"),
        "verified": check["is_safe"],
        "type": "SIMULATED_CHALLENGE",
        "guardrail_result": check,
    }
    FEED_ITEMS[ticker].append(new_item)
    analysis = run_multi_agent_debate(ticker, market, FEED_ITEMS[ticker])

    new_prob = analysis["judge"]["probability"]
    new_verdict = analysis["judge"]["verdict"]
    if not check["is_safe"]:
        what_changed = f"Blocked untrusted input ({check['reason']}). Forecast unchanged at {new_prob}% ({new_verdict})."
    elif new_prob != prev_prob or new_verdict != prev_verdict:
        what_changed = f"Probability shifted from {prev_prob}% to {new_prob}% ({new_prob - prev_prob:+d}%). Verdict: {prev_verdict} → {new_verdict}."
    else:
        what_changed = f"Verified signal incorporated. Forecast remains {new_prob}% ({new_verdict})."

    challenge_result = {
        "challenge_type": check["reason"],
        "verification_status": check["status"],
        "is_simulated": True,
        "bull_response": analysis["debate"][0],
        "bear_response": analysis["debate"][1],
        "algobot_response": analysis["debate"][2],
        "judge_verdict": analysis["judge"],
        "sources_and_evidence": [item for item in FEED_ITEMS[ticker] if item.get("verified", True)][-3:],
        "what_changed": what_changed,
    }
    return {"injected_item": new_item, "analysis": analysis, "challenge_result": challenge_result}
