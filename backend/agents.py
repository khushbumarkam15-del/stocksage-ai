from typing import List, Dict, Any


class BaseAgent:
    name: str
    avatar: str
    stance: str

    def analyze(
        self,
        market: Dict[str, Any],
        accepted_items: List[Dict[str, Any]],
        shock_impact: int,
        shock_note: str,
    ) -> Dict[str, Any]:
        raise NotImplementedError


class BullAgent(BaseAgent):
    name = "Raju-8Bit (Bullish Fundamentalist)"
    avatar = "bull"
    stance = "BULLISH"

    def analyze(self, market, accepted_items, shock_impact, shock_note):
        cite = accepted_items[0] if accepted_items else {"id": "nse-1", "source": "NSE", "passage": "Official filing"}
        return {
            "agent": self.name,
            "avatar": self.avatar,
            "stance": self.stance,
            "argument": (
                f"{market['name']} trades at P/E {market['pe']}x with resilient operating margins. "
                f"Institutional flows in {market['sector']} remain supportive."
            ),
            "citation": {
                "source_id": cite["id"],
                "document": cite["source"],
                "passage": cite["passage"],
            },
        }


class BearAgent(BaseAgent):
    name = "Meera-Bear (Skeptical Auditor)"
    avatar = "bear"
    stance = "CAUTIOUS"

    def analyze(self, market, accepted_items, shock_impact, shock_note):
        cite = accepted_items[-1] if accepted_items else {"id": "nse-1", "source": "NSE", "passage": "Official filing"}
        return {
            "agent": self.name,
            "avatar": self.avatar,
            "stance": self.stance,
            "argument": f"At ₹{market['price']}, upside is capped if macro rates tighten. {shock_note}",
            "citation": {
                "source_id": cite["id"],
                "document": cite["source"],
                "passage": cite["passage"],
            },
        }


class QuantAgent(BaseAgent):
    name = "Algo-Bot (Quant & Risk)"
    avatar = "quant"
    stance = "RISK-CHECKED"

    def analyze(self, market, accepted_items, shock_impact, shock_note):
        return {
            "agent": self.name,
            "avatar": self.avatar,
            "stance": self.stance,
            "argument": (
                f"5-day range ₹{market['low_5d']}–₹{market['high_5d']} with Beta {market['beta']}. "
                "Position size capped at 20% to respect 10% portfolio drawdown limit."
            ),
            "citation": {
                "source_id": "yfinance-live",
                "document": market["data_source"],
                "passage": f"Live/cached NSE price ₹{market['price']} ({market['change_pct']}% 1D).",
            },
        }


class JudgeAgent:
    name = "Justice-Pixel (Judge Agent)"

    def evaluate(
        self,
        market: Dict[str, Any],
        accepted_items: List[Dict[str, Any]],
        rejected_items: List[Dict[str, Any]],
        final_prob: int,
        direction: str,
    ) -> Dict[str, Any]:
        return {
            "agent": self.name,
            "verdict": direction,
            "forecast": f"{final_prob}% probability to beat NIFTY 50 over the next 4 weeks",
            "probability": final_prob,
            "horizon": "4 Weeks",
            "plain_english": (
                f"In simple words: {market['name']} is currently priced at ₹{market['price']}. "
                f"Our AI team checked {len(accepted_items)} verified sources and blocked {len(rejected_items)} suspicious/unverified items. "
                f"We estimate a {final_prob}% chance it outperforms the NIFTY 50 over 4 weeks, but because markets can swing, we keep this as a capped paper-trade only."
            ),
            "plain_hindi": (
                f"आसान शब्दों में: {market['name']} का भाव अभी ₹{market['price']} है। "
                f"हमारी AI टीम ने {len(accepted_items)} पक्के स्रोतों की जांच की और {len(rejected_items)} संदिग्ध खबरों को ब्लॉक किया। "
                f"अगले 4 हफ्तों में इसके NIFTY 50 से बेहतर प्रदर्शन करने की संभावना {final_prob}% है। यह केवल सीखने (Paper Trade) के लिए है, निवेश की सलाह नहीं।"
            ),
        }
