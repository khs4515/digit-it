#!/usr/bin/env bash
# ScholarPulse one-command deployment for Linux (Debian/Ubuntu and RHEL/Fedora families).
# Checks and auto-installs Python 3.11+, Node.js 20+, and MySQL 8.x, creates the database
# and a least-privilege MySQL app user, writes backend/.env with strong random secrets,
# installs dependencies, builds the React frontend, and starts FastAPI serving UI + API v1.
set -Eeuo pipefail

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(cd "$SCRIPT_DIR/.." && pwd)"
BACKEND_DIR="$PROJECT_ROOT/backend"
FRONTEND_DIR="$PROJECT_ROOT/frontend"

CHECK_ONLY=0
SKIP_INSTALL=0
SKIP_START=0
USE_SQLITE_FALLBACK=0
BIND_HOST="127.0.0.1"
PORT="8000"
DB_NAME="learnanalytics_db"
DB_USER="scholarpulse_app"
DB_PASSWORD=""
MYSQL_ROOT_PASSWORD="${MYSQL_ROOT_PASSWORD:-}"
MYSQL_PORT="3306"

usage() {
    cat <<'USAGE'
ScholarPulse deployment script for Linux

Usage: ./scripts/deploy-linux.sh [options]

Options:
  --check-only              Check required software and exit. Changes nothing.
  --skip-install            Do not install missing software; fail instead.
  --skip-start              Prepare everything but do not start the server.
  --use-sqlite-fallback     Preview only: use SQLite if MySQL cannot be provisioned.
  --port <port>             Backend port (default: 8000).
  --bind-host <host>        Bind address (default: 127.0.0.1; use 0.0.0.0 for LAN).
  --db-name <name>          MySQL database name (default: learnanalytics_db).
  --db-user <name>          MySQL application user (default: scholarpulse_app).
  --db-password <password>  MySQL application password (default: random).
  --mysql-root-password <p> MySQL root password (needed if sudo socket login is unavailable).
  --mysql-port <port>       MySQL port (default: 3306).
  --help                    Show this help.
USAGE
}

while [ $# -gt 0 ]; do
    case "$1" in
        --check-only) CHECK_ONLY=1 ;;
        --skip-install) SKIP_INSTALL=1 ;;
        --skip-start) SKIP_START=1 ;;
        --use-sqlite-fallback) USE_SQLITE_FALLBACK=1 ;;
        --port) PORT="${2:?Missing value for --port}"; shift ;;
        --bind-host) BIND_HOST="${2:?Missing value for --bind-host}"; shift ;;
        --db-name) DB_NAME="${2:?Missing value for --db-name}"; shift ;;
        --db-user) DB_USER="${2:?Missing value for --db-user}"; shift ;;
        --db-password) DB_PASSWORD="${2:?Missing value for --db-password}"; shift ;;
        --mysql-root-password) MYSQL_ROOT_PASSWORD="${2:?Missing value for --mysql-root-password}"; shift ;;
        --mysql-port) MYSQL_PORT="${2:?Missing value for --mysql-port}"; shift ;;
        --help|-h) usage; exit 0 ;;
        *) echo "Unknown option: $1" >&2; usage; exit 2 ;;
    esac
    shift
done

if [[ ! "$DB_NAME" =~ ^[A-Za-z0-9_]+$ ]]; then echo "ERROR: --db-name may contain only letters, digits, underscore." >&2; exit 2; fi
if [[ ! "$DB_USER" =~ ^[A-Za-z0-9_]+$ ]]; then echo "ERROR: --db-user may contain only letters, digits, underscore." >&2; exit 2; fi
if [[ ! "$PORT" =~ ^[0-9]+$ ]] || [[ ! "$MYSQL_PORT" =~ ^[0-9]+$ ]]; then echo "ERROR: ports must be numbers." >&2; exit 2; fi

if [ "$(id -u)" -eq 0 ]; then SUDO=""; else SUDO="sudo"; fi

if [ -t 1 ]; then
    C_CYAN='\033[0;36m'; C_GREEN='\033[0;32m'; C_YELLOW='\033[0;33m'; C_RED='\033[0;31m'; C_GRAY='\033[0;90m'; C_OFF='\033[0m'
else
    C_CYAN=""; C_GREEN=""; C_YELLOW=""; C_RED=""; C_GRAY=""; C_OFF=""
fi
step() { printf "\n${C_CYAN}==> %s${C_OFF}\n" "$*"; }
ok()   { printf "  ${C_GREEN}[OK]${C_OFF} %s\n" "$*"; }
note() { printf "  ${C_GRAY}[INFO]${C_OFF} %s\n" "$*"; }
warn() { printf "  ${C_YELLOW}[WARN]${C_OFF} %s\n" "$*"; }
fail() { printf "  ${C_RED}[ERROR]${C_OFF} %s\n" "$*" >&2; exit 1; }

run_priv() {
    if [ -n "$SUDO" ]; then "$SUDO" "$@"; else "$@"; fi
}

detect_pkg_manager() {
    if command -v apt-get >/dev/null 2>&1; then PKG="apt"
    elif command -v dnf >/dev/null 2>&1; then PKG="dnf"
    elif command -v yum >/dev/null 2>&1; then PKG="yum"
    else PKG="none"
    fi
}

OS_ID="unknown"
if [ -f /etc/os-release ]; then
    # shellcheck disable=SC1091
    . /etc/os-release
    OS_ID="${ID:-unknown}"
fi
PKG="none"
detect_pkg_manager

gen_hex() {
    local bytes="$1"
    if command -v openssl >/dev/null 2>&1; then
        openssl rand -hex "$bytes"
    else
        od -An -N "$bytes" -tx1 /dev/urandom | tr -d ' \n'
    fi
}

find_python() {
    local candidate
    for candidate in python3.12 python3.13 python3.11 python3; do
        if command -v "$candidate" >/dev/null 2>&1; then
            if "$candidate" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
                command -v "$candidate"
                return 0
            fi
        fi
    done
    return 1
}

ensure_python() {
    local found
    if found="$(find_python)"; then
        PYTHON="$found"
        ok "Python $("$PYTHON" -c 'import sys; print("%d.%d" % sys.version_info[:2])') found ($PYTHON)"
        return 0
    fi
    if [ "$CHECK_ONLY" -eq 1 ] || [ "$SKIP_INSTALL" -eq 1 ]; then
        PYTHON=""
        return 1
    fi
    step "Installing Python 3.11+ (missing)"
    if [ "$PKG" = "apt" ]; then
        run_priv env DEBIAN_FRONTEND=noninteractive apt-get update -y
        run_priv env DEBIAN_FRONTEND=noninteractive apt-get install -y python3 python3-venv python3-pip ca-certificates curl
        if ! find_python >/dev/null 2>&1; then
            if [ "$OS_ID" = "ubuntu" ]; then
                run_priv env DEBIAN_FRONTEND=noninteractive apt-get install -y software-properties-common
                run_priv add-apt-repository -y ppa:deadsnakes/ppa
                run_priv env DEBIAN_FRONTEND=noninteractive apt-get update -y
                run_priv env DEBIAN_FRONTEND=noninteractive apt-get install -y python3.12 python3.12-venv python3.12-dev
            fi
            if ! find_python >/dev/null 2>&1; then
                run_priv env DEBIAN_FRONTEND=noninteractive apt-get install -y python3.11 python3.11-venv 2>/dev/null || true
            fi
        fi
    elif [ "$PKG" = "dnf" ] || [ "$PKG" = "yum" ]; then
        run_priv "$PKG" install -y python3 python3-pip
        if ! find_python >/dev/null 2>&1; then
            run_priv "$PKG" install -y python3.11 python3.11-pip 2>/dev/null || true
        fi
        if ! find_python >/dev/null 2>&1; then
            run_priv "$PKG" install -y python3.12 python3.12-pip 2>/dev/null || true
        fi
    else
        fail "No supported package manager (apt-get, dnf, yum) found. Install Python 3.11+ manually and run again."
    fi
    if found="$(find_python)"; then
        PYTHON="$found"
        ok "Python installed ($PYTHON)"
        return 0
    fi
    fail "Could not install Python 3.11+. Install python3.11+ with venv support manually and run again."
}

find_node() {
    if command -v node >/dev/null 2>&1 && command -v npm >/dev/null 2>&1; then
        local major
        major="$(node -p "process.versions.node.split('.')[0]" 2>/dev/null || echo 0)"
        if [ "$major" -ge 20 ] 2>/dev/null; then
            return 0
        fi
    fi
    return 1
}

ensure_node() {
    if find_node; then
        ok "Node.js v$(node -v | sed 's/^v//') and npm found"
        return 0
    fi
    if [ "$CHECK_ONLY" -eq 1 ] || [ "$SKIP_INSTALL" -eq 1 ]; then
        return 1
    fi
    step "Installing Node.js 20 LTS (missing or older than 20)"
    if [ "$PKG" = "apt" ]; then
        run_priv env DEBIAN_FRONTEND=noninteractive apt-get update -y
        run_priv env DEBIAN_FRONTEND=noninteractive apt-get install -y curl ca-certificates gnupg
        run_priv env DEBIAN_FRONTEND=noninteractive apt-get install -y nodejs 2>/dev/null || true
        if ! find_node; then
            note "Distribution Node.js is too old. Adding the official NodeSource 20.x repository..."
            run_priv env DEBIAN_FRONTEND=noninteractive apt-get remove -y npm nodejs >/dev/null 2>&1 || true
            curl -fsSL https://deb.nodesource.com/setup_20.x -o /tmp/scholarpulse_nodesource_setup.sh
            run_priv bash /tmp/scholarpulse_nodesource_setup.sh
            rm -f /tmp/scholarpulse_nodesource_setup.sh
            run_priv env DEBIAN_FRONTEND=noninteractive apt-get install -y nodejs
        fi
    elif [ "$PKG" = "dnf" ] || [ "$PKG" = "yum" ]; then
        run_priv "$PKG" install -y curl ca-certificates
        run_priv "$PKG" module reset -y nodejs >/dev/null 2>&1 || true
        run_priv "$PKG" module enable -y nodejs:20 >/dev/null 2>&1 || true
        run_priv "$PKG" install -y nodejs 2>/dev/null || true
        if ! find_node; then
            note "Adding the official NodeSource 20.x repository..."
            curl -fsSL https://rpm.nodesource.com/setup_20.x -o /tmp/scholarpulse_nodesource_setup.sh
            run_priv bash /tmp/scholarpulse_nodesource_setup.sh
            rm -f /tmp/scholarpulse_nodesource_setup.sh
            run_priv "$PKG" install -y nodejs
        fi
    else
        fail "No supported package manager found. Install Node.js 20+ manually and run again."
    fi
    if find_node; then
        ok "Node.js v$(node -v | sed 's/^v//') installed"
        return 0
    fi
    fail "Could not install Node.js 20+. Install Node.js 20+ manually and run again."
}

port_open() {
    local port="$1"
    (exec 3<>"/dev/tcp/127.0.0.1/${port}") 2>/dev/null
}

wait_for_port() {
    local port="$1" attempts="${2:-60}" i
    for ((i = 0; i < attempts; i++)); do
        if port_open "$port"; then return 0; fi
        sleep 1
    done
    return 1
}

ensure_mysql_server() {
    if port_open "$MYSQL_PORT"; then
        if command -v mysql >/dev/null 2>&1; then
            ok "MySQL server is already running on port $MYSQL_PORT"
            MYSQL_READY=1
            return 0
        fi
        if [ "$CHECK_ONLY" -eq 1 ] || [ "$SKIP_INSTALL" -eq 1 ]; then
            MYSQL_READY=0
            return 1
        fi
        step "Installing MySQL client tools"
        if [ "$PKG" = "apt" ]; then
            run_priv env DEBIAN_FRONTEND=noninteractive apt-get update -y
            run_priv env DEBIAN_FRONTEND=noninteractive apt-get install -y default-mysql-client 2>/dev/null || run_priv env DEBIAN_FRONTEND=noninteractive apt-get install -y mysql-client
        elif [ "$PKG" = "dnf" ] || [ "$PKG" = "yum" ]; then
            run_priv "$PKG" install -y mysql
        fi
        if command -v mysql >/dev/null 2>&1; then
            ok "MySQL client installed"
            MYSQL_READY=1
            return 0
        fi
        fail "A MySQL server is running on port $MYSQL_PORT, but the mysql client is missing."
    fi

    if [ "$CHECK_ONLY" -eq 1 ] || [ "$SKIP_INSTALL" -eq 1 ]; then
        MYSQL_READY=0
        return 1
    fi

    step "Installing MySQL 8.x server (missing)"
    if [ "$PKG" = "apt" ]; then
        run_priv env DEBIAN_FRONTEND=noninteractive apt-get update -y
        run_priv env DEBIAN_FRONTEND=noninteractive apt-get install -y mysql-server || \
            run_priv env DEBIAN_FRONTEND=noninteractive apt-get install -y default-mysql-server
        if command -v systemctl >/dev/null 2>&1; then
            run_priv systemctl enable --now mysql 2>/dev/null || run_priv systemctl enable --now mariadb 2>/dev/null || true
        fi
        if ! port_open "$MYSQL_PORT"; then
            run_priv service mysql start 2>/dev/null || run_priv service mariadb start 2>/dev/null || true
        fi
    elif [ "$PKG" = "dnf" ] || [ "$PKG" = "yum" ]; then
        run_priv "$PKG" install -y mysql-server
        if command -v systemctl >/dev/null 2>&1; then
            run_priv systemctl enable --now mysqld 2>/dev/null || true
        fi
        if ! port_open "$MYSQL_PORT"; then
            run_priv service mysqld start 2>/dev/null || true
        fi
    else
        fail "No supported package manager found. Install MySQL 8.x manually and run again."
    fi
    if ! command -v mysql >/dev/null 2>&1; then
        if [ "$PKG" = "apt" ]; then
            run_priv env DEBIAN_FRONTEND=noninteractive apt-get install -y default-mysql-client 2>/dev/null || true
        elif [ "$PKG" = "dnf" ] || [ "$PKG" = "yum" ]; then
            run_priv "$PKG" install -y mysql 2>/dev/null || true
        fi
    fi
    if ! wait_for_port "$MYSQL_PORT" 60; then
        fail "MySQL did not start on port $MYSQL_PORT. Start the database service and run the script again."
    fi
    ok "MySQL server installed and running on port $MYSQL_PORT"
    MYSQL_READY=1
    return 0
}

ROOT_MODE=""
ROOT_PASSWORD=""

detect_root_auth() {
    if [ -n "$MYSQL_ROOT_PASSWORD" ]; then
        if MYSQL_PWD="$MYSQL_ROOT_PASSWORD" mysql -h 127.0.0.1 -P "$MYSQL_PORT" -u root -e "SELECT 1" >/dev/null 2>&1; then
            ROOT_MODE="password"; ROOT_PASSWORD="$MYSQL_ROOT_PASSWORD"; return 0
        fi
    fi
    if run_priv mysql --protocol=socket -u root -e "SELECT 1" >/dev/null 2>&1; then
        ROOT_MODE="sudo_socket"; return 0
    fi
    if mysql -h 127.0.0.1 -P "$MYSQL_PORT" -u root -e "SELECT 1" >/dev/null 2>&1; then
        ROOT_MODE="local_blank"; return 0
    fi
    return 1
}

run_root_sql() {
    local sql="$1"
    case "$ROOT_MODE" in
        password) MYSQL_PWD="$ROOT_PASSWORD" mysql -h 127.0.0.1 -P "$MYSQL_PORT" -u root -e "$sql" ;;
        sudo_socket) run_priv mysql --protocol=socket -u root -e "$sql" ;;
        local_blank) mysql -h 127.0.0.1 -P "$MYSQL_PORT" -u root -e "$sql" ;;
        *) return 1 ;;
    esac
}

sql_escape() {
    local value="${1//\\/\\\\}"
    value="${value//\'/\'\'}"
    printf '%s' "$value"
}

setup_database() {
    step "Creating database and least-privilege application user"
    if ! detect_root_auth; then
        fail "Could not log in to MySQL as root. Run the script with sudo, or pass --mysql-root-password."
    fi
    local escaped_pw
    escaped_pw="$(sql_escape "$DB_PASSWORD")"
    run_root_sql "CREATE DATABASE IF NOT EXISTS \`$DB_NAME\` CHARACTER SET utf8mb4 COLLATE utf8mb4_unicode_ci;"
    run_root_sql "CREATE USER IF NOT EXISTS '$DB_USER'@'localhost' IDENTIFIED BY '$escaped_pw';"
    run_root_sql "ALTER USER '$DB_USER'@'localhost' IDENTIFIED BY '$escaped_pw';"
    run_root_sql "CREATE USER IF NOT EXISTS '$DB_USER'@'127.0.0.1' IDENTIFIED BY '$escaped_pw';"
    run_root_sql "ALTER USER '$DB_USER'@'127.0.0.1' IDENTIFIED BY '$escaped_pw';"
    for host in localhost 127.0.0.1; do
        run_root_sql "GRANT SELECT, INSERT, UPDATE, DELETE, CREATE, ALTER, INDEX, REFERENCES ON \`$DB_NAME\`.* TO '$DB_USER'@'$host';"
    done
    run_root_sql "FLUSH PRIVILEGES;"
    if ! MYSQL_PWD="$DB_PASSWORD" mysql -h 127.0.0.1 -P "$MYSQL_PORT" -u "$DB_USER" "$DB_NAME" -e "SELECT 1" >/dev/null 2>&1; then
        fail "Application database user could not connect to '$DB_NAME'."
    fi
    ok "Database '$DB_NAME' and user '$DB_USER' ready (no DROP/GRANT/FILE/SUPER privileges)"
}

printf "\n==========================================================\n"
printf "  ScholarPulse Deployment - Linux\n"
printf "==========================================================\n"
if [ "$CHECK_ONLY" -eq 1 ]; then printf "Mode: CHECK ONLY (no files or packages will change)\n\n"; fi

# ------------------------- 1. Environment checks -------------------------
step "Checking required software"
PYTHON=""
PYTHON_OK=0
if ensure_python; then PYTHON_OK=1; elif [ -n "$PYTHON" ]; then PYTHON_OK=1; fi
NODE_OK=0
if ensure_node; then NODE_OK=1; fi
MYSQL_READY=0
if ensure_mysql_server; then MYSQL_READY=1; fi

if [ "$CHECK_ONLY" -eq 1 ]; then
    printf "\nCheck summary:\n"
    if [ "$PYTHON_OK" -eq 1 ]; then printf "  Python 3.11+ : OK (%s)\n" "$PYTHON"; else printf "  Python 3.11+ : MISSING\n"; fi
    if [ "$NODE_OK" -eq 1 ]; then printf "  Node.js 20+  : OK (v%s)\n" "$(node -v | sed 's/^v//')"; else printf "  Node.js 20+  : MISSING\n"; fi
    if [ "$MYSQL_READY" -eq 1 ]; then printf "  MySQL 8.x    : RUNNING\n"; else printf "  MySQL 8.x    : NOT RUNNING / NOT INSTALLED (client: %s)\n" "$(command -v mysql || echo missing)"; fi
    printf "\nRun without --check-only to install what is missing and deploy.\n"
    exit 0
fi

if [ "$PYTHON_OK" -ne 1 ] || [ -z "$PYTHON" ]; then
    fail "Python 3.11+ is required. Remove --skip-install or install Python manually, then run again."
fi
if [ "$NODE_OK" -ne 1 ]; then
    fail "Node.js 20+ is required. Remove --skip-install or install Node.js manually, then run again."
fi
if [ "$MYSQL_READY" -ne 1 ] && [ "$USE_SQLITE_FALLBACK" -ne 1 ]; then
    fail "MySQL 8.x is required. Remove --skip-install, install MySQL, or use --use-sqlite-fallback for preview only."
fi

# ------------------------- 2. Secrets & database -------------------------
step "Preparing secrets and configuration"
if [ -z "$DB_PASSWORD" ]; then DB_PASSWORD="$(gen_hex 24)"; fi
JWT_SECRET="$(gen_hex 48)"

if [ "$MYSQL_READY" -eq 1 ]; then
    if [ "$USE_SQLITE_FALLBACK" -eq 1 ]; then note "MySQL is available; using MySQL (SQLite fallback ignored)."; fi
    setup_database
    ENCODED_DB_PASSWORD="$("$PYTHON" -c 'import sys, urllib.parse; print(urllib.parse.quote(sys.argv[1], safe=""))' "$DB_PASSWORD")"
    DATABASE_URL="mysql+pymysql://${DB_USER}:${ENCODED_DB_PASSWORD}@127.0.0.1:${MYSQL_PORT}/${DB_NAME}"
else
    warn "Using SQLite fallback. This is not recommended for the final submission."
    DATABASE_URL="sqlite:///./scholarpulse_preview.db"
fi

ENV_PATH="$BACKEND_DIR/.env"
if [ -f "$ENV_PATH" ]; then
    BACKUP="$ENV_PATH.bak-$(date +%Y%m%d-%H%M%S)"
    cp "$ENV_PATH" "$BACKUP"
    note "Existing backend/.env backed up to $BACKUP"
fi
umask 077
cat > "$ENV_PATH" <<EOF
# Generated by scripts/deploy-linux.sh on $(date -u +%Y-%m-%dT%H:%M:%SZ)
# Keep this file private. Never commit it to GitHub.
APP_NAME=ScholarPulse
ENVIRONMENT=production
API_VERSION=v1
DATABASE_URL=$DATABASE_URL
JWT_SECRET_KEY=$JWT_SECRET
JWT_ALGORITHM=HS256
JWT_ACCESS_EXPIRE_MINUTES=30
JWT_ISSUER=scholarpulse-api
JWT_AUDIENCE=scholarpulse-clients
BCRYPT_ROUNDS=12
MAX_FAILED_LOGIN_ATTEMPTS=5
ACCOUNT_LOCKOUT_MINUTES=15
ENFORCE_CAPTCHA=true
CAPTCHA_TTL_SECONDS=300
AUTH_RATE_LIMIT_PER_MIN=20
AI_RATE_LIMIT_PER_MIN=15
CORS_ORIGINS=http://localhost:${PORT},http://127.0.0.1:${PORT},http://localhost:5173,http://127.0.0.1:5173
LOG_DIR=logs
LOG_RETENTION_DAYS=7
UPLOAD_DIR=uploads
GEMINI_API_KEY=
GEMINI_MODEL=gemini-2.0-flash
AUTO_SEED=true
EOF
umask 022
ok "Configuration written to backend/.env (strong random JWT + DB secrets generated)"

# ------------------------- 3. Backend virtualenv -------------------------
step "Setting up Python virtual environment"
VENV_DIR="$BACKEND_DIR/.venv"
VENV_PY="$VENV_DIR/bin/python"
if [ -x "$VENV_PY" ] && "$VENV_PY" -c 'import sys; raise SystemExit(0 if sys.version_info >= (3, 11) else 1)' >/dev/null 2>&1; then
    note "Reusing existing backend/.venv"
else
    rm -rf "$VENV_DIR"
    "$PYTHON" -m venv "$VENV_DIR" || fail "Could not create Python virtual environment. Install python3-venv (or python3.12-venv) and run again."
    ok "Virtual environment created in backend/.venv"
fi

step "Installing Python dependencies"
"$VENV_PY" -m pip install --quiet --disable-pip-version-check --upgrade pip
"$VENV_PY" -m pip install --quiet --disable-pip-version-check -r "$BACKEND_DIR/requirements.txt"
ok "Python dependencies installed"

# ------------------------- 4. Frontend build -------------------------
step "Installing frontend dependencies and building the React app"
(
    cd "$FRONTEND_DIR"
    export VITE_API_URL="/api/v1"
    printf 'VITE_API_URL=/api/v1\n' > .env
    npm ci --no-audit --no-fund || npm install --no-audit --no-fund
    npm run build
)
if [ ! -f "$FRONTEND_DIR/dist/index.html" ]; then
    fail "Frontend build output was not created."
fi
ok "Frontend built at frontend/dist (served automatically by FastAPI)"

# ------------------------- 5. Start -------------------------
printf "\n==========================================================\n"
printf "  ScholarPulse deployment finished\n"
printf "==========================================================\n"
printf "  App URL      : http://localhost:%s\n" "$PORT"
printf "  API health   : http://localhost:%s/api/v1/health\n" "$PORT"
printf "  API docs     : http://localhost:%s/docs\n" "$PORT"
printf "  Demo Admin   : admin@scholarpulse.edu / Admin@123\n"
printf "  Demo Teacher : rajesh.kulkarni@scholarpulse.edu / Instructor@123\n"
printf "  IT Teacher   : anirudh@scholarpulse.edu / Instructor@123\n"
printf "  Demo Student : aarav.sharma@gmail.com / Student@123\n"
printf "  Reminder     : Change all demo passwords before real use.\n"
if [ "$MYSQL_READY" -eq 1 ]; then
    printf "  Database     : MySQL (%s, app user: %s, port %s)\n" "$DB_NAME" "$DB_USER" "$MYSQL_PORT"
else
    printf "  Database     : SQLite preview fallback\n"
fi
printf "\n"

if [ "$SKIP_START" -eq 1 ]; then
    note "Server not started (--skip-start). Start it later with:"
    printf "  cd \"%s\" && \"%s\" -m uvicorn app.main:app --host %s --port %s\n" "$BACKEND_DIR" "$VENV_PY" "$BIND_HOST" "$PORT"
    exit 0
fi

note "Starting ScholarPulse at http://localhost:$PORT (press Ctrl+C to stop)"
cd "$BACKEND_DIR"
exec "$VENV_PY" -m uvicorn app.main:app --host "$BIND_HOST" --port "$PORT"
