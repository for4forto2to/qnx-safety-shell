#!/usr/bin/env bash
# Install QNX SDP 8.0 and the QSTI for QEMU with the QSC command-line tool.
#
# Prerequisite: the QNX SDP 8.0 Named User license must already be deployed to
# your myQNX account (myQNX License Manager -> Users -> Deploy).
#
# Credentials are read from MYQNX_USER / MYQNX_PASS, or prompted for if unset.
# QSC 2.0.4 logs command-line arguments, so clean the logs after setup and
# consider rotating the myQNX password.
set -eu

QSC_CLT=${QSC_CLT:-$HOME/qnx/qnxsoftwarecenter/qnxsoftwarecenter_clt}
INSTALL_DIR=${QNX_INSTALL_DIR:-$HOME/qnx800}
BASELINE=${QNX_BASELINE:-com.qnx.qnx800/8.0.0.00141T202311271501L}
QSTI_PACKAGE=${QNX_QSTI_PACKAGE:-com.qnx.qnx800.quickstart.qemu}

if [ ! -x "$QSC_CLT" ]; then
    echo "QSC command-line launcher not found: $QSC_CLT" >&2
    exit 1
fi

if [ -z "${MYQNX_USER:-}" ]; then
    printf 'myQNX email: '
    IFS= read -r MYQNX_USER
fi
if [ -z "${MYQNX_PASS:-}" ]; then
    printf 'myQNX password: '
    stty -echo 2>/dev/null || true
    IFS= read -r MYQNX_PASS
    stty echo 2>/dev/null || true
    printf '\n'
fi
export MYQNX_USER MYQNX_PASS

qsc() {
    "$QSC_CLT" -myqnx.user "$MYQNX_USER" -myqnx.password "$MYQNX_PASS" "$@"
}

echo "== syncing license keys =="
qsc -syncLicenseKeys
qsc -activateAll || true

if [ ! -d "$HOME/.qnx/license" ] || \
   [ -z "$(find "$HOME/.qnx/license" -maxdepth 1 -type f \
        ! -name '*.xlsx' ! -name '*.pdf' -print -quit)" ]; then
    cat >&2 <<'EOF'
No QNX license keys are deployed to this account.

In myQNX License Manager:
  1. Find the QNX Software Development Platform 8.0 Named User license.
  2. Its Status must be "Available".
  3. Click its Users field -> Deploy, enter your myQNX email, and Save.
  4. Wait a few minutes for deployment to complete.
  5. Re-run this script.

If the install later reports
"License key is not activated", run:
  qnxsoftwarecenter_clt -myqnx.user ... -myqnx.password ... \
    -addLicenseKey <the key printed in the error>
then re-run this script.
EOF
    exit 1
fi

echo "== mirroring package metadata =="
qsc -mirror

echo "== installing QNX SDP baseline: $BASELINE =="
qsc -installBaseline "$BASELINE" -destination "$INSTALL_DIR"

echo "== installing QSTI for QEMU: $QSTI_PACKAGE =="
qsc -installPackage "$QSTI_PACKAGE" -destination "$INSTALL_DIR"

echo "== checking the QNX environment =="
# shellcheck disable=SC1091
source "$INSTALL_DIR/qnxsdp-env.sh"
command -v qcc
qcc --version | head -3

echo
echo "QNX SDP installed at $INSTALL_DIR."
echo "Next: ./qnx/check_host.sh, then ./qnx/run_demo.sh inside QSTI."
