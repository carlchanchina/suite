#!/usr/bin/env bash
set -euo pipefail

# Only these disposable GitHub Actions jobs use a MariaDB 10.6 service without
# TLS. Cover both explicit setup commands and Frappe's restore subprocesses
# without changing ~/.my.cnf, /etc/mysql or any application/production setting.
[[ "${GITHUB_ACTIONS:-}" == true ]] || { echo 'GitHub Actions only' >&2; exit 1; }
: "${RUNNER_TEMP:?}" "${GITHUB_PATH:?}"
client=$(command -v mariadb)
client_bin="$RUNNER_TEMP/suite-ci-mariadb-bin"
mkdir -p "$client_bin"
printf '#!/usr/bin/env bash\nexec %q --skip-ssl "$@"\n' "$client" > "$client_bin/mariadb"
chmod 700 "$client_bin/mariadb"
printf '%s\n' "$client_bin" >> "$GITHUB_PATH"
"$client" --version
