"""
MT5 notifier with VIP triage integration
This extends the existing mt5_notifier.py to include VIP triage logging functionality
"""
import asyncio
import json
import os
import sys
from datetime import datetime, timezone

# Import the vip_actions_append functionality
ROOT = os.path.dirname(__file__)
VIP_LOG_PATH = os.path.join(ROOT, "logs", "vip_actions.jsonl")


def log_vip_action(action_data):
    """
    Log a VIP action to the jsonl file using the same mechanism as vip_actions_append.py
    """
    # Ensure required fields
    action_data.setdefault("ts", datetime.now(timezone.utc).isoformat().replace("+00:00", "Z"))
    
    # Create directory if needed
    os.makedirs(os.path.dirname(VIP_LOG_PATH), exist_ok=True)
    
    # Append to the log file
    with open(VIP_LOG_PATH, "a", encoding="utf-8") as f:
        f.write(json.dumps(action_data, ensure_ascii=False) + "\n")
    
    print(f"VIP action logged to {VIP_LOG_PATH}")
    return True


def extract_vip_triage_from_text(text):
    """
    Extract VIP triage information from text that contains Tag: OPERATIVE/ROBUSTNESS/DISCARD
    """
    lines = text.split('\n')
    
    # Look for Tag line
    tag_line_idx = None
    for i, line in enumerate(lines):
        if line.strip().startswith('Tag:'):
            tag_line_idx = i
            break
    
    if tag_line_idx is None:
        return None  # No triage tag found
    
    # Extract tag
    tag_line = lines[tag_line_idx].strip()
    if 'OPERATIVE' in tag_line:
        tag = 'OPERATIVE'
    elif 'ROBUSTNESS' in tag_line:
        tag = 'ROBUSTNESS'
    elif 'DISCARD' in tag_line:
        tag = 'DISCARD'
    else:
        return None  # Unknown tag
    
    # Extract title (first meaningful line after Tag)
    title = ""
    if tag_line_idx + 1 < len(lines):
        for j in range(tag_line_idx + 1, len(lines)):
            line = lines[j].strip()
            if line and not line.startswith('•') and not line.startswith('-'):
                title = line
                break
    
    if not title:
        title = f"Message classified as {tag}"
    
    # Extract summary bullets (lines starting with •)
    summary = []
    for j in range(tag_line_idx + 1, len(lines)):
        line = lines[j].strip()
        if line.startswith('•') or line.startswith('-'):
            bullet = line[1:].strip()  # Remove bullet character
            if bullet:
                summary.append(bullet)
    
    # Extract verification info if present
    verification_status = "partial"
    for line in lines:
        if "Verified:" in line:
            verification_status = "verified"
            break
        elif "Unverified:" in line:
            verification_status = "unverified"
            break
    
    # Extract stance info if present
    stance = []
    in_stance_section = False
    for line in lines:
        line = line.strip()
        if line.startswith("Stance:") or "stance" in line.lower():
            in_stance_section = True
            stance_line = line[7:].strip() if line.startswith("Stance:") else line
            if stance_line:
                stance.append(stance_line)
        elif in_stance_section and (line.startswith("•") or line.startswith("-")):
            bullet = line[1:].strip()
            if bullet:
                stance.append(bullet)
        elif line and not line.startswith("•") and not line.startswith("-"):
            # End stance section when we encounter non-bullet line
            if in_stance_section and not line.startswith("Gates:") and not line.startswith("Verified:"):
                in_stance_section = False
    
    return {
        "tag": tag,
        "title": title,
        "summary": summary,
        "verification": {
            "status": verification_status,
            "sources": []
        },
        "stance": stance
    }


async def process_message_for_vip_logging(message_text, source_info=None):
    """
    Process a message to check if it contains VIP triage and log it if it does
    """
    triage_data = extract_vip_triage_from_text(message_text)
    
    if triage_data:
        # Add source information if provided
        if source_info:
            triage_data["source"] = source_info
        
        # Log the action
        success = log_vip_action(triage_data)
        
        if success:
            print(f"Logged VIP {triage_data['tag']} action: {triage_data['title']}")
            return triage_data
    
    return None


def main():
    """
    Main function to handle command line usage
    Can be called to process a message and log VIP triage if present
    """
    if len(sys.argv) < 2:
        print("Usage: python mt5_notifier.py \"message text\" [channel] [chat_id] [message_id]")
        return 0
    
    message_text = sys.argv[1]
    
    # Create source info from command line args if provided
    source_info = {
        "channel": sys.argv[2] if len(sys.argv) > 2 else "telegram",
        "chat_id": sys.argv[3] if len(sys.argv) > 3 else "-5266469214",  # Default VIP group
        "message_id": sys.argv[4] if len(sys.argv) > 4 else None,
        "author": sys.argv[5] if len(sys.argv) > 5 else "system"
    }
    
    # Process the message
    result = asyncio.run(process_message_for_vip_logging(message_text, source_info))
    
    if result:
        print(f"Successfully logged VIP action: {result['tag']} - {result['title']}")
    else:
        print("NO_REPLY")  # No VIP triage found in message
    
    return 0


if __name__ == "__main__":
    raise SystemExit(main())