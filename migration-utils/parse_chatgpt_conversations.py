"""
ChatGPT → Claude Migration Parser
Usage: python parse_chatgpt.py [path/to/conversations.json]
Output: migration_output.md
"""

import json
import sys
from pathlib import Path
from datetime import datetime
from collections import defaultdict

# ── Config ────────────────────────────────────────────────────────────────────
INPUT_FILE  = Path(sys.argv[1]) if len(sys.argv) > 1 else Path("conversations.json")
OUTPUT_FILE = Path("migration_output.md")
MAX_SUMMARY_MSGS = 6   # assistant messages to sample per convo for summary
MIN_MSG_LENGTH   = 80  # skip short/trivial messages
# ─────────────────────────────────────────────────────────────────────────────


def extract_text(content) -> str:
    """Handles both string content and parts-based content blocks."""
    if isinstance(content, str):
        return content
    if isinstance(content, dict):
        if content.get("content_type") == "text":
            return content.get("text", "")
        parts = content.get("parts", [])
        return " ".join(p for p in parts if isinstance(p, str))
    return ""


def parse_conversation(convo: dict) -> dict:
    """Extract structured info from a single conversation."""
    title     = convo.get("title", "Untitled")
    create_ts = convo.get("create_time", 0)
    update_ts = convo.get("update_time", 0)
    created   = datetime.fromtimestamp(create_ts).strftime("%Y-%m-%d") if create_ts else "unknown"
    updated   = datetime.fromtimestamp(update_ts).strftime("%Y-%m-%d") if update_ts else "unknown"

    mapping = convo.get("mapping", {})

    user_msgs, assistant_msgs, system_prompt = [], [], None

    for node in mapping.values():
        msg = node.get("message")
        if not msg:
            continue
        role    = msg.get("author", {}).get("role", "")
        content = extract_text(msg.get("content", ""))
        if not content or len(content) < 10:
            continue

        if role == "system":
            system_prompt = content
        elif role == "user":
            user_msgs.append(content)
        elif role == "assistant":
            assistant_msgs.append(content)

    # Sample key assistant outputs (longest = most substantive)
    key_outputs = sorted(
        [m for m in assistant_msgs if len(m) >= MIN_MSG_LENGTH],
        key=len, reverse=True
    )[:MAX_SUMMARY_MSGS]

    # Infer topics from first user messages
    first_user = user_msgs[0][:300] if user_msgs else ""

    return {
        "title":         title,
        "created":       created,
        "updated":       updated,
        "system_prompt": system_prompt,
        "msg_count":     len(user_msgs) + len(assistant_msgs),
        "first_user":    first_user,
        "key_outputs":   key_outputs,
    }


def detect_projects(convos: list[dict]) -> dict[str, list]:
    """
    Heuristic grouping by title prefix / keyword clusters.
    Returns {group_name: [convo, ...]}
    """
    groups = defaultdict(list)
    for c in convos:
        title = c["title"].lower()
        # Add your own keywords to improve grouping
        if any(k in title for k in ["code", "python", "script", "debug", "function", "class"]):
            groups["💻 Coding & Engineering"].append(c)
        elif any(k in title for k in ["write", "draft", "email", "blog", "post", "article", "copy"]):
            groups["✍️ Writing & Content"].append(c)
        elif any(k in title for k in ["analyse", "analyze", "data", "chart", "report", "research"]):
            groups["📊 Analysis & Research"].append(c)
        elif any(k in title for k in ["plan", "strategy", "roadmap", "goal", "project"]):
            groups["🗺️ Planning & Strategy"].append(c)
        elif any(k in title for k in ["prompt", "system", "gpt", "model", "llm", "ai", "claude"]):
            groups["🤖 AI & Prompting"].append(c)
        else:
            groups["📁 Other"].append(c)
    return dict(groups)


def truncate(text: str, n: int = 400) -> str:
    return text[:n].rstrip() + "…" if len(text) > n else text


def write_markdown(convos: list[dict], groups: dict) -> str:
    lines = [
        "# ChatGPT → Claude Migration Report",
        f"_Generated: {datetime.now().strftime('%Y-%m-%d %H:%M')}_",
        f"_Total conversations: {len(convos)}_",
        "",
        "---",
        "",
        "## 🔑 Custom System Prompts Found",
        "_These are your highest-priority items to copy into Claude Projects._",
        "",
    ]

    system_prompts = [(c["title"], c["system_prompt"]) for c in convos if c["system_prompt"]]
    if system_prompts:
        for title, sp in system_prompts:
            lines += [f"### {title}", "```", truncate(sp, 600), "```", ""]
    else:
        lines.append("_None detected._\n")

    lines += ["---", "", "## 📂 Conversations by Group", ""]

    for group, group_convos in sorted(groups.items()):
        lines += [f"### {group} ({len(group_convos)} convos)", ""]
        # Sort by most recently updated
        for c in sorted(group_convos, key=lambda x: x["updated"], reverse=True):
            lines += [
                f"#### {c['title']}",
                f"- **Created:** {c['created']} | **Last active:** {c['updated']} | **Messages:** {c['msg_count']}",
            ]
            if c["first_user"]:
                lines.append(f"- **Opening ask:** {truncate(c['first_user'], 200)}")
            if c["key_outputs"]:
                lines.append("- **Key outputs (samples):**")
                for o in c["key_outputs"][:2]:
                    lines.append(f"  - {truncate(o, 250)}")
            lines.append("")

    lines += [
        "---",
        "",
        "## ✅ Migration Checklist",
        "",
        "- [ ] Copy system prompts above into Claude Projects (one project per domain)",
        "- [ ] For active conversations: paste summary context into new Claude chat or Project instructions",
        "- [ ] Add recurring preferences to Claude Settings → User Preferences",
        "- [ ] Use `remember that...` in Claude chat to seed persistent memory",
        "",
    ]

    return "\n".join(lines)


def main():
    if not INPUT_FILE.exists():
        print(f"❌  File not found: {INPUT_FILE}")
        sys.exit(1)

    print(f"📂  Loading {INPUT_FILE}...")
    raw = json.loads(INPUT_FILE.read_text(encoding="utf-8"))

    # conversations.json is a list at the top level
    if isinstance(raw, list):
        raw_convos = raw
    elif isinstance(raw, dict):
        raw_convos = raw.get("conversations", [raw])
    else:
        print("❌  Unexpected JSON structure.")
        sys.exit(1)

    print(f"🔍  Parsing {len(raw_convos)} conversations...")
    convos = [parse_conversation(c) for c in raw_convos]

    groups = detect_projects(convos)

    md = write_markdown(convos, groups)
    OUTPUT_FILE.write_text(md, encoding="utf-8")

    print(f"✅  Done → {OUTPUT_FILE}  ({len(convos)} convos, {len(groups)} groups)")
    print(f"    System prompts found: {sum(1 for c in convos if c['system_prompt'])}")


if __name__ == "__main__":
    main()
