#!/bin/sh
# One OpenCode session on /work: the forwarder to the relay, then the prompt in /oc/prompt.txt. $1 is the run's name.
python3 /opt/al/forward.py &
export HOME=/oc/home XDG_DATA_HOME=/oc/xdg-data XDG_STATE_HOME=/oc/xdg-state XDG_CONFIG_HOME=/oc/xdg-config
export XDG_CACHE_HOME=/oc/xdg-cache OPENCODE_CONFIG=/oc/oc.json
export GIT_AUTHOR_NAME=agent GIT_AUTHOR_EMAIL=agent GIT_COMMITTER_NAME=agent
export GIT_COMMITTER_EMAIL=agent
mkdir -p "$HOME" "$XDG_DATA_HOME" "$XDG_STATE_HOME" "$XDG_CONFIG_HOME" "$XDG_CACHE_HOME"
sleep 1
cd /work || exit 97
exec opencode run --standalone --auto -m al/Inkling-2-Mini --format json --title "$1" "$(cat /oc/prompt.txt)" \
    > /oc/events.jsonl 2> /oc/stderr.log
