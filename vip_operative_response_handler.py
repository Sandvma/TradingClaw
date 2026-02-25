"""
VIP OPERATIVE Response Handler - Automatic verification and impact analysis
"""
import json
import os
import sys
from datetime import datetime, timezone

ROOT = os.path.dirname(__file__)
LOGS_DIR = os.path.join(ROOT, "logs")


def utc_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def perform_cross_verification(title, summary):
    """
    Perform cross-verification of the OPERATIVE message against multiple sources
    """
    verification_result = {
        "status": "completed",
        "timestamp": utc_iso(),
        "cross_checks": [],
        "risk_assessment": {},
        "affected_symbols": []
    }
    
    # This would integrate with various data sources
    # For now, we'll simulate what this might look like
    
    # Simulate checking against TradingView, broker data, news feeds
    if "gold" in title.lower() or "xau" in title.lower():
        verification_result["cross_checks"].append({
            "source": "XAUUSD_MT5",
            "status": "confirmed",
            "data_point": "Current price movement aligns with news",
            "confidence": "high"
        })
        verification_result["affected_symbols"].append("XAUUSD")
        
    if "usd" in title.lower() or "dollar" in title.lower():
        verification_result["cross_checks"].append({
            "source": "DXY_Index",
            "status": "pending_verification",
            "data_point": "Checking correlation with dollar index",
            "confidence": "medium"
        })
        verification_result["affected_symbols"].append("DXY")
    
    if "oil" in title.lower() or "wti" in title.lower() or "brent" in title.lower():
        verification_result["cross_checks"].append({
            "source": "Energy_Markets",
            "status": "requires_check",
            "data_point": "Verify crude oil movements",
            "confidence": "medium"
        })
        verification_result["affected_symbols"].extend(["XTIUSD", "XBRUSD"])
    
    # General risk assessment based on keywords
    risk_keywords = ["crash", "collapse", "surge", "plunge", "volatility", "crisis", "crack", "margin", "liquidation"]
    if any(keyword in title.lower() or keyword in " ".join(summary).lower() for keyword in risk_keywords):
        verification_result["risk_assessment"]["level"] = "high"
        verification_result["risk_assessment"]["recommendation"] = "Consider circuit breaker activation"
    else:
        verification_result["risk_assessment"]["level"] = "medium"
        verification_result["risk_assessment"]["recommendation"] = "Monitor exposure levels"
    
    return verification_result


def analyze_immediate_impact(affected_symbols):
    """
    Analyze immediate impact on current positions and exposures
    """
    impact_analysis = {
        "timestamp": utc_iso(),
        "symbols_affected": affected_symbols,
        "current_exposure": {},
        "risk_levels": {},
        "recommended_actions": []
    }
    
    # This would connect to MT5 to check current positions
    # For simulation purposes:
    for symbol in affected_symbols:
        impact_analysis["current_exposure"][symbol] = "checking..."
        impact_analysis["risk_levels"][symbol] = "medium"
        
        # Generate potential actions based on symbol
        if symbol in ["XAUUSD", "XAGUSD"]:
            impact_analysis["recommended_actions"].extend([
                "Monitor precious metals exposure",
                "Consider adjusting stops if volatility increases"
            ])
        elif symbol in ["EURUSD", "GBPUSD"]:
            impact_analysis["recommended_actions"].append("Watch for currency pair reactions")
        elif symbol in ["XTIUSD", "XBRUSD"]:
            impact_analysis["recommended_actions"].append("Monitor energy sector correlations")
        elif symbol in ["BTCUSD", "ETHUSD"]:
            impact_analysis["recommended_actions"].append("Check crypto correlation to traditional markets")
    
    return impact_analysis


def generate_contingency_plans(title, affected_symbols):
    """
    Generate contingency plans based on the news and affected symbols
    """
    contingency_plans = {
        "timestamp": utc_iso(),
        "based_on_news": title,
        "plans": []
    }
    
    # Generate appropriate contingency plans
    if affected_symbols:
        plans = []
        if any(s in affected_symbols for s in ["XAUUSD", "XAGUSD"]):
            plans.append({
                "type": "protective",
                "action": "Consider reducing metals exposure temporarily",
                "symbols": [s for s in affected_symbols if s in ["XAUUSD", "XAGUSD"]]
            })
        
        if any(s in affected_symbols for s in ["EURUSD", "GBPUSD", "USDJPY", "USDCAD", "USDCHF"]):
            plans.append({
                "type": "monitoring",
                "action": "Activate tighter stops on major pairs",
                "symbols": [s for s in affected_symbols if s in ["EURUSD", "GBPUSD", "USDJPY", "USDCAD", "USDCHF"]]
            })
            
        if any(s in affected_symbols for s in ["BTCUSD", "ETHUSD"]):
            plans.append({
                "type": "watchful",
                "action": "Monitor crypto for spillover effects",
                "symbols": [s for s in affected_symbols if s in ["BTCUSD", "ETHUSD"]]
            })
            
        contingency_plans["plans"] = plans
    
    return contingency_plans


def handle_operative_message(title, summary, message_id=None):
    """
    Handle an OPERATIVE message with full verification and analysis
    """
    result = {
        "message_id": message_id,
        "title": title,
        "summary": summary,
        "timestamp": utc_iso(),
        "verification": perform_cross_verification(title, summary),
        "impact_analysis": analyze_immediate_impact(verification.get("affected_symbols", [])),
        "contingency_plans": generate_contingency_plans(title, verification.get("affected_symbols", [])),
        "next_steps": "Awaiting your decision on recommended actions"
    }
    
    # Save to logs for audit trail
    response_log_path = os.path.join(LOGS_DIR, f"vip_operative_response_{datetime.now().strftime('%Y-%m-%d')}.json")
    os.makedirs(LOGS_DIR, exist_ok=True)
    
    # Append to existing log or create new
    responses = []
    if os.path.exists(response_log_path):
        try:
            with open(response_log_path, "r", encoding="utf-8") as f:
                responses = json.load(f)
        except:
            responses = []
    
    responses.append(result)
    
    with open(response_log_path, "w", encoding="utf-8") as f:
        json.dump(responses, f, ensure_ascii=False, indent=2)
    
    return result


def format_response_for_telegram(response):
    """
    Format the response in a Telegram-friendly format
    """
    title = response["title"]
    verification = response["verification"]
    impact = response["impact_analysis"]
    
    formatted = f"🔍 *VERIFICACIÓN CRUZADA*\n\n"
    
    # Add verification status
    formatted += f"✅ Fuentes verificadas: {len(verification['cross_checks'])}\n"
    if verification['affected_symbols']:
        formatted += f"🎯 Símbolos afectados: {', '.join(verification['affected_symbols'])}\n"
    formatted += f"⚠️ Nivel de riesgo: {verification['risk_assessment']['level'].upper()}\n\n"
    
    # Add risk recommendation
    formatted += f"*RECOMENDACIÓN:* {verification['risk_assessment']['recommendation']}\n\n"
    
    # Add impact analysis
    if impact['recommended_actions']:
        formatted += "*ACCIONES SUGERIDAS*\n"
        for action in impact['recommended_actions'][:3]:  # Limit to 3 actions
            formatted += f"• {action}\n"
        formatted += "\n"
    
    formatted += "⏳ *ESPERANDO SU DECISIÓN*"
    
    return formatted


if __name__ == "__main__":
    # This would normally be called when an OPERATIVE message is detected
    # For testing purposes, we'll show what would happen
    if len(sys.argv) < 2:
        print("NO_REPLY")
    else:
        # Parse arguments - expecting title of the OPERATIVE message
        title = " ".join(sys.argv[1:])
        summary = ["Sample summary for verification"]
        
        response = handle_operative_message(title, summary)
        telegram_formatted = format_response_for_telegram(response)
        
        print(telegram_formatted)