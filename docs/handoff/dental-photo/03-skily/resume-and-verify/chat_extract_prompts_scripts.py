"""Pull Agent prompts and script heredocs out of saved read_conversation pages."""
import glob, html, re, json, os
D = "/root/.claude/projects/-home-claude/a0f59cb7-746b-5de9-8053-59a81ec65f34/tool-results"
out = {"agents": [], "scripts": []}
for f in sorted(glob.glob(D + "/mcp-claude_ai-read_conversation-*.txt")):
    t = open(f, encoding="utf-8").read()
    rng = re.search(r'turns="(\d+-\d+)"', t); rng = rng.group(1) if rng else "?"
    body = html.unescape(t)
    for m in re.finditer(r'<tool name="Agent">(.*?)</tool>', body, re.S):
        params = dict(re.findall(r'<parameter name="(\w+)">(.*?)</parameter>', m.group(1), re.S))
        out["agents"].append({"turns": rng, "description": params.get("description", ""), "subagent_type": params.get("subagent_type", ""),
                              "prompt": params.get("prompt", "")})
    for m in re.finditer(r'<tool name="(mcp__remote-devices__device_bash|Write|Bash)">(.*?)</tool>', body, re.S):
        params = dict(re.findall(r'<parameter name="(\w+)">(.*?)</parameter>', m.group(2), re.S))
        txt = params.get("command") or params.get("content") or ""
        for name in re.findall(r"(\w+\.py)", txt):
            pass
        if m.group(1) == "Write" and params.get("file_path", "").endswith(".py"):
            out["scripts"].append({"turns": rng, "tool": "Write", "path": params["file_path"], "len": len(txt), "text": txt})
        elif m.group(1) == "mcp__remote-devices__device_bash":
            for h in re.finditer(r"cat\s*>\s*['\"]?([^\s'\"]+\.py)['\"]?\s*<<\s*'?(\w+)'?\n(.*?)\n\2\b", txt, re.S):
                out["scripts"].append({"turns": rng, "tool": "device_bash", "path": h.group(1), "len": len(h.group(3)), "text": h.group(3)})
json.dump(out, open("extracted.json", "w", encoding="utf-8"), ensure_ascii=False, indent=1)
for a in out["agents"]:
    print("AGENT", a["turns"], "|", a["description"], "|", a["subagent_type"], "|", len(a["prompt"]), "ch |", a["prompt"][:150].replace("\n", " "))
for s in out["scripts"]:
    print("SCRIPT", s["turns"], s["tool"], s["path"], s["len"])
