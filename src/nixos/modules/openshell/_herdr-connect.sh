#!/bin/sh
set -eu

sandbox=${1:?Usage: openshell-herdr-connect SANDBOX REMOTE_COMMAND}
remote_command=${2:?Usage: openshell-herdr-connect SANDBOX REMOTE_COMMAND}

# Start the core with OpenShell's environment. Its receipt must stay off the protocol stream.
# shellcheck disable=SC2016
exec openshell sandbox exec "$sandbox" --no-tty --no-login-shell -- \
    sh -c 'hc server start >/dev/null && exec sh -c "$1"' sh "$remote_command"
