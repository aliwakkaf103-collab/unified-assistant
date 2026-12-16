#!/bin/sh
# Credential-free fixture only. There is no flag for a real hostname or a saved browser profile.
set -eu
if [ "$#" -lt 1 ] || [ "$#" -gt 2 ] || [ ! -d "$1/playwright" ] || { [ "$#" -eq 2 ] && [ "$2" != --live-bridge ] && [ "$2" != --assertions-fixture ]; }; then
  printf '%s\n' 'Supply the directory containing the project-pinned Playwright installation.' >&2
  exit 2
fi
if [ "$(id -u)" -eq 0 ]; then
  printf '%s\n' 'Run the isolation fixture as an unprivileged user.' >&2
  exit 2
fi
mode=${2:-fixture}
fixture=$(CDPATH='' cd -- "$(dirname -- "$0")" && pwd)
libs=$(realpath "$1")
outer=$(readlink /proc/self/ns/net)
fixture_etc=$(mktemp -d)
trap 'rm -rf -- "$fixture_etc"' EXIT HUP INT TERM
printf 'fixture:x:%s:%s:Fixture:/tmp/home:/bin/sh\n' "$(id -u)" "$(id -g)" > "$fixture_etc/passwd"
printf 'fixture:x:%s:\n' "$(id -g)" > "$fixture_etc/group"
printf '%s\n' 'hosts: files' > "$fixture_etc/nsswitch.conf"
printf '%s\n' '127.0.0.1 localhost' '::1 localhost' > "$fixture_etc/hosts"
# No real home, account config, /run sockets, saved Chromium profile or host network.
# /usr and the signed-in user's browser/profile are not the same thing.
bwrap --unshare-all --die-with-parent --new-session --cap-drop ALL --clearenv \
  --ro-bind /usr /usr --ro-bind /opt/google/chrome /opt/google/chrome \
  --symlink usr/bin /bin --symlink usr/sbin /sbin --symlink usr/lib /lib --symlink usr/lib64 /lib64 \
  --ro-bind "$fixture_etc" /etc --dir /probe --ro-bind "$fixture/public-read.mjs" /probe/public-read.mjs --ro-bind "$libs" /probe/node_modules \
  --proc /proc --dev /dev --dir /dev/shm --tmpfs /dev/shm --tmpfs /tmp --dir /tmp/home \
  --chdir /probe --setenv HOME /tmp/home --setenv TMPDIR /tmp --setenv PATH /usr/bin:/usr/sbin:/bin \
  --setenv A30_PUBLIC_HOST_NET_NAMESPACE "$outer" -- /usr/bin/node /probe/public-read.mjs "$mode"
