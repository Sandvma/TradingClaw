"""
Real-time VIP news forwarder - forwards only OPERATIVE tagged messages to DM
"""
import json
import os
import time
from datetime import datetime, timezone

ROOT = os.path.dirname(__file__)
LOGS_DIR = os.path.join(ROOT, "logs")
VIP_ACTIONS_PATH = os.path.join(LOGS_DIR, "vip_actions.jsonl")
STATE_PATH = os.path.join(LOGS_DIR, "vip_realtime_forward_state.json")


def load_state():
    """Load the last processed position in the VIP actions log"""
    try:
        with open(STATE_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {"last_processed_line": 0}


def save_state(state):
    """Save the current processing position"""
    os.makedirs(LOGS_DIR, exist_ok=True)
    with open(STATE_PATH, "w", encoding="utf-8") as f:
        json.dump(state, f, ensure_ascii=False)


def get_new_operative_messages():
    """Get new OPERATIVE messages since last check"""
    state = load_state()
    last_line = state.get("last_processed_line", 0)
    
    try:
        with open(VIP_ACTIONS_PATH, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        lines = []
    
    new_lines = []
    for i, line in enumerate(lines[last_line:], start=last_line):
        if line.strip():
            try:
                obj = json.loads(line.strip())
                if obj.get("tag") == "OPERATIVE":
                    new_lines.append((i, obj))
            except json.JSONDecodeError:
                continue
    
    if new_lines:
        # Update the last processed line to the latest processed
        max_line = max([idx for idx, _ in new_lines])
        state["last_processed_line"] = max_line + 1
        save_state(state)
        
        # Return only the OPERATIVE messages that weren't processed yet
        return [obj for _, obj in new_lines if _ >= last_line]
    
    # If we have new lines but no new OPERATIVE ones, just update the position
    if len(lines) > last_line:
        state["last_processed_line"] = len(lines)
        save_state(state)
    
    return []


def format_operative_message(obj):
    """Format an OPERATIVE message for Telegram delivery"""
    title = obj.get("title", "Untitled")
    summary = obj.get("summary", [])
    stance = obj.get("stance", [])
    verification = obj.get("verification", {})
    verification_status = verification.get("status", "unknown")
    
    formatted = f"🚨 VIP NOTICIA OPERATIVA\n\n"
    formatted += f"📌 {title}\n\n"
    
    if summary:
        formatted += "📋 Resumen:\n"
        for bullet in summary:
            formatted += f"• {bullet}\n"
        formatted += "\n"
    
    if stance:
        formatted += "💡 Acciones sugeridas:\n"
        for action in stance:
            formatted += f"• {action}\n"
        formatted += "\n"
    
    formatted += f"🔍 Verificación: {verification_status}\n"
    
    ts = obj.get("ts", "")
    if ts:
        formatted += f"🕒 Fecha: {ts}"
    
    return formatted


def main():
    """Main function to check for new OPERATIVE messages and return them for delivery"""
    operative_msgs = get_new_operative_messages()
    
    if operative_msgs:
        formatted_msgs = []
        for msg_obj in operative_msgs:
            formatted_msg = format_operative_message(msg_obj)
            formatted_msgs.append(formatted_msg)
        return formatted_msgs
    else:
        return []


if __name__ == "__main__":
    # When run directly, just show what would be sent
    msgs = main()
    if msgs:
        for msg in msgs:
            print("NEW OPERATIVE MESSAGE:")
            print(msg)
            print("---")
    else:
        print("NO_REPLY")