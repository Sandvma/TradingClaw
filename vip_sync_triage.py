"""
VIP Triage Sync - Synchronizes OPERATIVE tags from group chat history to vip_actions.jsonl
"""
import json
import os
import re
from datetime import datetime, timezone

ROOT = os.path.dirname(__file__)
LOGS_DIR = os.path.join(ROOT, "logs")
VIP_ACTIONS_PATH = os.path.join(LOGS_DIR, "vip_actions.jsonl")
GROUP_SESSION_PATH = os.path.join(ROOT, "129dc4b3-7dcd-4f66-9438-7fc90b25080f.jsonl")  # VIP group session


def utc_iso():
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def extract_vip_triage_from_text(text, message_ts=None):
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
    for j in range(tag_line_idx + 1, len(lines)):
        line = lines[j].strip()
        if line and not line.startswith('•') and not line.startswith('-') and not line.startswith('Verified:') and not line.startswith('Gates:') and not line.startswith('Stance:'):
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
    sources = []
    for line in lines:
        if "Verified:" in line:
            verification_status = "verified"
            # Extract source info from Verified line
            verified_part = line.replace("Verified:", "").strip()
            sources.append({"name": "analysis", "notes": verified_part})
        elif "Unverified:" in line:
            verification_status = "unverified"
            break
    
    # Extract stance info if present
    stance = []
    for line in lines:
        line = line.strip()
        if line.startswith("Stance:"):
            stance_part = line.replace("Stance:", "").strip()
            if stance_part:
                stance.append(stance_part)
        elif "stance" in line.lower() and (line.startswith("•") or line.startswith("-")):
            bullet = line[1:].strip()
            if bullet:
                stance.append(bullet)
    
    # Extract gates info if present
    gates = {}
    for line in lines:
        if "Gates:" in line:
            gates["notes"] = line.replace("Gates:", "").strip()
    
    return {
        "tag": tag,
        "title": title,
        "summary": summary,
        "verification": {
            "status": verification_status,
            "sources": sources
        },
        "stance": stance,
        "gates": gates if gates else None,
        "ts": message_ts or utc_iso()
    }


def get_existing_vip_actions():
    """Get all existing VIP actions from the log file"""
    try:
        with open(VIP_ACTIONS_PATH, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        return []
    
    actions = []
    for line in lines:
        if line.strip():
            try:
                obj = json.loads(line.strip())
                actions.append(obj)
            except json.JSONDecodeError:
                continue
    
    return actions


def find_unsynced_triages(session_path, existing_actions):
    """Find triage messages in session that aren't in existing actions"""
    try:
        with open(session_path, "r", encoding="utf-8") as f:
            lines = f.readlines()
    except FileNotFoundError:
        print(f"Session file not found: {session_path}")
        return []
    
    # Extract timestamps and content from session
    session_messages = []
    for line in lines:
        if line.strip():
            try:
                obj = json.loads(line.strip())
                if obj.get("role") == "assistant" and "Tag:" in obj.get("content", [{}])[0].get("text", ""):
                    content_text = obj["content"][0]["text"]
                    timestamp = obj.get("timestamp")
                    # Convert timestamp to ISO format if available
                    iso_timestamp = None
                    if timestamp:
                        import datetime
                        dt = datetime.datetime.fromtimestamp(timestamp/1000, tz=timezone.utc)
                        iso_timestamp = dt.isoformat().replace('+00:00', 'Z')
                    
                    session_messages.append({
                        "text": content_text,
                        "timestamp": iso_timestamp,
                        "raw_obj": obj
                    })
            except (json.JSONDecodeError, KeyError, IndexError):
                continue
    
    # Find which session messages are not in existing actions
    unsynced = []
    for msg in session_messages:
        triage_data = extract_vip_triage_from_text(msg["text"], msg["timestamp"])
        if triage_data:
            # Check if this triage already exists in the log
            exists = False
            for existing in existing_actions:
                # Simple comparison based on title and summary
                if (existing.get("title") == triage_data["title"] and 
                    existing.get("summary") == triage_data["summary"] and
                    existing.get("tag") == triage_data["tag"]):
                    exists = True
                    break
            
            if not exists:
                # Add source info to the triage data
                triage_data["source"] = {
                    "channel": "telegram",
                    "chat_id": "-5266469214",
                    "message_id": msg["raw_obj"].get("messageId"),
                    "author": "system"
                }
                
                # Add decision field to complete schema
                triage_data["decision"] = {
                    "action_taken": "logged",
                    "details": {"processing": "sync from group chat"},
                    "owner_confirmed": False
                }
                
                unsynced.append(triage_data)
    
    return unsynced


def sync_unsynced_triages():
    """Sync unsynchronized triage messages to the VIP actions log"""
    existing_actions = get_existing_vip_actions()
    unsynced_triages = find_unsynced_triages(GROUP_SESSION_PATH, existing_actions)
    
    synced_count = 0
    for triage in unsynced_triages:
        # Append to VIP actions log
        os.makedirs(LOGS_DIR, exist_ok=True)
        with open(VIP_ACTIONS_PATH, "a", encoding="utf-8") as f:
            f.write(json.dumps(triage, ensure_ascii=False) + "\n")
        synced_count += 1
        print(f"Synced {triage['tag']} action: {triage['title']}")
    
    if synced_count == 0:
        print("NO_REPLY")
    else:
        print(f"SYNCED {synced_count} triage messages to VIP actions log")
    
    return synced_count


def main():
    """Main function to sync unsynchronized triage messages"""
    try:
        synced_count = sync_unsynced_triages()
        return 0
    except Exception as e:
        print(f"Error during sync: {str(e)}")
        return 1


if __name__ == "__main__":
    raise SystemExit(main())