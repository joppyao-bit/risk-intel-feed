# Mac Mini Safe Cleanup Tool - Research & Design Document

**Date:** 2026-06-22
**Author:** Opus Agent (OpenClaw)
**Status:** Design-only CLI → Functional diagnostic tool (read-only)

## 1. Purpose

A production-safe diagnostic and cleanup planning tool for a Mac mini running critical services:
- OpenClaw Gateway
- Claude Code / Claude CLI
- Risk Intel pipeline
- oMLX (local ML inference)
- Docker (intermittent)
- 土星通信 / Clash / mihomo / sing-box
- SSH remote access

**Design philosophy:** Observe first, plan second, clean never (in this version).

## 2. Risk Classification System

### Green (Safe to Clean)
Items that can be deleted without affecting any running service:
- Homebrew download cache (`~/Library/Caches/Homebrew`)
- npm cache (`~/.npm/_cacache`)
- pip cache (`~/Library/Caches/pip`)
- cargo registry cache (`~/.cargo/registry`)
- Go build cache (`~/Library/Caches/go-build`)
- `.DS_Store` files (macOS metadata)
- macOS Trash (`~/.Trash`)
- Old installers in `~/Downloads` (`.dmg`, `.zip`, `.pkg` older than 30 days)
- Browser caches (Chrome, VSCode)

### Yellow (Needs Confirmation)
Items that may be safe but require human review:
- Docker dangling images
- Large log files (> 100MB) in `~/Library/Logs`
- Old non-installer files in `~/Downloads` (> 60 days)

### Red (NEVER Clean - Display Only)
Critical paths that must never be touched:
- `~/.openclaw` — OpenClaw workspace and configuration
- `~/.claude` — Claude CLI configuration
- `~/.ssh` — SSH keys and config
- Shell rc files (`.zshrc`, `.bashrc`, `.profile`, etc.)
- API keys and `.env` files
- Model files (HuggingFace, LM Studio, Ollama, `~/models`, `.omlx`)
- Docker volumes
- `~/Library/Application Support/tidalab` — Clash/土星通信 data
- Active project folders

## 3. Safety Boundaries

### Hard Rules
1. **No deletions** in the current version
2. **No process killing** — never terminate openclaw, claude, clash, mihomo, sing-box
3. **No sudo purge** — can cause system instability
4. **No reboot** — production environment
5. **Protected path check** — every operation validates against `PROTECTED_PATHS`
6. **Dry-run only** — `clean --apply` is hardcoded to refuse

### Lessons Learned (from prior incidents)
- Previous cleanup attempts caused OpenClaw/Claude link anomalies
- The Mac mini is a production environment, not a dev machine
- Conservative approach is mandatory

## 4. Implementation Status

| Feature | Status |
|---------|--------|
| `doctor` — system health check | ✅ Implemented |
| `scan` — disk usage scan | ✅ Implemented |
| `plan` — cleanup plan (G/Y/R) | ✅ Implemented |
| `clean --dry-run` — simulate | ✅ Implemented |
| `clean --apply` — real cleanup | ⛔ Blocked (by design) |

## 5. Technical Notes

- Python 3 stdlib only (no pip dependencies)
- ANSI color output for readability
- Graceful error handling (missing commands, permissions)
- No external dependencies or network calls
