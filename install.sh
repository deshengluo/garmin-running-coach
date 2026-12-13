#!/usr/bin/env bash
set -euo pipefail

SKILL_NAME="garmin-running-coach"
REPO="${GARMIN_COACH_REPO:-deshengluo/garmin-running-coach}"
REF="${GARMIN_COACH_REF:-main}"
TARGET="all"
SCOPE="project"
PROJECT_DIR="${PWD}"

usage() {
  cat <<'EOF'
Install the garmin-running-coach Agent Skill.

Usage:
  ./install.sh [options]
  curl -fsSL https://raw.githubusercontent.com/deshengluo/garmin-running-coach/main/install.sh | bash -s -- [options]

Options:
  --target <name>       Target agent: antigravity | claude | codex | workbuddy | all (default: all)
  --scope <scope>       Installation scope: project | global (default: project)
  --project-dir <path>  Project root when --scope project (default: current directory)
  --repo <owner/repo>   GitHub repository for remote install (default: $GARMIN_COACH_REPO)
  --ref <branch|tag>    Git branch or tag for remote install (default: main)
  -h, --help            Show this help message
EOF
}

while [[ $# -gt 0 ]]; do
  case "$1" in
    --target)
      [[ $# -ge 2 ]] || { echo "Error: --target requires a value." >&2; exit 1; }
      TARGET="$2"
      shift 2
      ;;
    --scope)
      [[ $# -ge 2 ]] || { echo "Error: --scope requires a value." >&2; exit 1; }
      SCOPE="$2"
      shift 2
      ;;
    --project-dir)
      [[ $# -ge 2 ]] || { echo "Error: --project-dir requires a value." >&2; exit 1; }
      PROJECT_DIR="$2"
      shift 2
      ;;
    --repo)
      [[ $# -ge 2 ]] || { echo "Error: --repo requires a value." >&2; exit 1; }
      REPO="$2"
      shift 2
      ;;
    --ref)
      [[ $# -ge 2 ]] || { echo "Error: --ref requires a value." >&2; exit 1; }
      REF="$2"
      shift 2
      ;;
    -h|--help)
      usage
      exit 0
      ;;
    *)
      echo "Error: Unknown option '$1'" >&2
      usage >&2
      exit 1
      ;;
  esac
done

case "$TARGET" in
  antigravity|claude|codex|workbuddy|all) ;;
  *)
    echo "Error: --target must be one of: antigravity, claude, codex, workbuddy, all" >&2
    exit 1
    ;;
esac

case "$SCOPE" in
  global|project) ;;
  *)
    echo "Error: --scope must be 'global' or 'project'" >&2
    exit 1
    ;;
esac

TMP_DIR=""
cleanup() {
  if [[ -n "$TMP_DIR" && -d "$TMP_DIR" ]]; then
    rm -rf "$TMP_DIR"
  fi
}
trap cleanup EXIT

# Resolve source skill directory: prefer local checkout, otherwise download from GitHub
SCRIPT_DIR=""
if [[ -n "${BASH_SOURCE[0]:-}" && -f "${BASH_SOURCE[0]}" ]]; then
  SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
fi

SOURCE_SKILL_DIR=""
if [[ -n "$SCRIPT_DIR" && -f "$SCRIPT_DIR/skills/$SKILL_NAME/SKILL.md" ]]; then
  SOURCE_SKILL_DIR="$SCRIPT_DIR/skills/$SKILL_NAME"
else
  if [[ "$REPO" == *"<owner>"* ]]; then
    echo "Error: Replace '<owner>' with the actual GitHub owner via --repo <owner>/garmin-running-coach (or GARMIN_COACH_REPO)." >&2
    exit 1
  fi
  TMP_DIR="$(mktemp -d)"
  if command -v curl >/dev/null 2>&1 && command -v tar >/dev/null 2>&1; then
    TAR_URL="https://github.com/${REPO}/archive/refs/heads/${REF}.tar.gz"
    echo "Downloading ${SKILL_NAME} from ${TAR_URL}..."
    if ! curl -fsSL "$TAR_URL" -o "$TMP_DIR/repo.tar.gz"; then
      TAR_URL="https://github.com/${REPO}/archive/refs/tags/${REF}.tar.gz"
      curl -fsSL "$TAR_URL" -o "$TMP_DIR/repo.tar.gz"
    fi
    tar -xzf "$TMP_DIR/repo.tar.gz" -C "$TMP_DIR"
    SKILL_MD_FOUND="$(find "$TMP_DIR" -maxdepth 4 -type f -path "*/skills/$SKILL_NAME/SKILL.md" | head -n 1 || true)"
    if [[ -n "$SKILL_MD_FOUND" ]]; then
      SOURCE_SKILL_DIR="$(dirname "$SKILL_MD_FOUND")"
    fi
  elif command -v git >/dev/null 2>&1; then
    echo "Cloning https://github.com/${REPO}.git (${REF})..."
    git clone --depth 1 --branch "$REF" "https://github.com/${REPO}.git" "$TMP_DIR/repo"
    SOURCE_SKILL_DIR="$TMP_DIR/repo/skills/$SKILL_NAME"
  else
    echo "Error: Either curl+tar or git is required for remote installation." >&2
    exit 1
  fi
fi

if [[ -z "$SOURCE_SKILL_DIR" || ! -f "$SOURCE_SKILL_DIR/SKILL.md" ]]; then
  echo "Error: Could not locate skills/$SKILL_NAME/SKILL.md in source." >&2
  exit 1
fi

install_to() {
  local dest="$1"
  mkdir -p "$(dirname "$dest")"
  rm -rf "$dest"
  cp -R "$SOURCE_SKILL_DIR" "$dest"
  # Remove any local Python bytecode caches
  find "$dest" -type d -name "__pycache__" -exec rm -rf {} + 2>/dev/null || true
  if [[ ! -f "$dest/SKILL.md" || ! -f "$dest/scripts/analyze_runner.py" ]]; then
    echo "Error: Verification failed for $dest" >&2
    exit 1
  fi
  echo "Installed $SKILL_NAME -> $dest"
}

targets_to_install=()
if [[ "$TARGET" == "all" ]]; then
  targets_to_install=(antigravity claude codex workbuddy)
else
  targets_to_install=("$TARGET")
fi

for t in "${targets_to_install[@]}"; do
  case "$t:$SCOPE" in
    antigravity:global)  install_to "$HOME/.gemini/config/skills/$SKILL_NAME" ;;
    antigravity:project) install_to "$PROJECT_DIR/.agents/skills/$SKILL_NAME" ;;
    claude:global)       install_to "$HOME/.claude/skills/$SKILL_NAME" ;;
    claude:project)      install_to "$PROJECT_DIR/.claude/skills/$SKILL_NAME" ;;
    codex:global)        install_to "$HOME/.codex/skills/$SKILL_NAME" ;;
    codex:project)       install_to "$PROJECT_DIR/.codex/skills/$SKILL_NAME" ;;
    workbuddy:global)    install_to "$HOME/.workbuddy/skills/$SKILL_NAME" ;;
    workbuddy:project)   install_to "$PROJECT_DIR/.workbuddy/skills/$SKILL_NAME" ;;
  esac
done

echo "Done. Start a new chat session to activate the '$SKILL_NAME' skill."
