#!/usr/bin/env bash
# Host-side readiness check for the QNX 8.0 / QSTI path.
set -u

if [ -f "$HOME/qnx800/qnxsdp-env.sh" ]; then
    set +u
    # shellcheck disable=SC1091
    source "$HOME/qnx800/qnxsdp-env.sh" >/dev/null 2>&1 || true
    set -u
fi

ok=0

echo "QNX host readiness"
echo "------------------"

if command -v qemu-system-x86_64 >/dev/null 2>&1; then
    echo "QEMU: $(qemu-system-x86_64 --version | head -1)"
else
    echo "QEMU: MISSING (install qemu-system-x86)"
    ok=1
fi

if [ -e /dev/kvm ]; then
    echo "KVM: present"
else
    echo "KVM: absent (TCG will work but is slower)"
fi

if command -v qcc >/dev/null 2>&1; then
    echo "qcc: $(command -v qcc)"
else
    echo "qcc: not found. Source ~/qnx800/qnxsdp-env.sh or install QNX SDP 8.0."
    ok=1
fi

QSC_CLT=${QSC_CLT:-$HOME/qnx/qnxsoftwarecenter/qnxsoftwarecenter_clt}
if [ -x "$QSC_CLT" ]; then
    echo "QSC: $QSC_CLT"
else
    echo "QSC: launcher not found at $QSC_CLT"
fi

license_count=0
if [ -d "$HOME/.qnx/license" ]; then
    license_count=$(find "$HOME/.qnx/license" -maxdepth 1 -type f 2>/dev/null | wc -l)
fi
if [ "$license_count" -gt 0 ]; then
    echo "QNX license keys: $license_count file(s) deployed"
else
    echo "QNX license keys: none synced locally (run qnxsoftwarecenter_clt -syncLicenseKeys after deploying the license)"
    ok=1
fi

if [ -d "$HOME/qnx800" ]; then
    echo "QNX SDP: $HOME/qnx800"
else
    echo "QNX SDP: $HOME/qnx800 not found."
    ok=1
fi

if [ -d "$HOME/qnx800/images/qemu/qemu" ]; then
    echo "QSTI QEMU directory: $HOME/qnx800/images/qemu/qemu"
else
    echo "QSTI QEMU directory: not found (install com.qnx.qnx800.quickstart.qemu and run unpack_qemu_image.sh)."
    ok=1
fi

if command -v mkqnximage >/dev/null 2>&1; then
    echo "mkqnximage: $(command -v mkqnximage)"
else
    echo "mkqnximage: not found (usually available after sourcing qnxsdp-env.sh)."
    ok=1
fi

if command -v virsh >/dev/null 2>&1; then
    echo "libvirt: present"
else
    echo "libvirt: not installed (optional; the QSTI guide recommends it for networking)."
fi

if command -v brctl >/dev/null 2>&1; then
    echo "bridge-utils: present"
else
    echo "bridge-utils: not installed (optional; recommended by the QSTI guide)."
fi

echo
if [ "$ok" -eq 0 ]; then
    echo "QNX host looks ready. Next: make -f Makefile.qnx, then run the QSTI."
else
    echo "QNX host is not ready. The QNX runtime remains pending."
fi
exit "$ok"
