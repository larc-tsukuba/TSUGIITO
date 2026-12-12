#!/usr/bin/env bash
# The monthly run of the task scheduler: build the update of this month, publish it when PUBLISH=1, and open an issue in the
# development repository when anything stops, needs the author, or (without PUBLISH=1) waits for the author's approval.
# The task runs a copy of this file outside the clones: ~/tsugiito-update/scheduled_update.sh [VERSION]
set -uo pipefail
export PATH=/usr/local/bin:/usr/bin:/bin
home="$HOME/tsugiito-update"
python="${PYTHON:-$HOME/miniforge/envs/env-tsumugi/bin/python}"
gh="/mnt/c/Program Files/GitHub CLI/gh.exe"
version="${1:-$(date +%Y.%m)}"
run="$home/runs/$version"
log="$run/log.txt"
mkdir -p "$run" "$home/code"
cd "$home" || exit 1
[ -e "$run/finished" ] && exit 0

tell() {  # tell TITLE FILE...: one issue with the files as its text
    local title="$1"; shift
    if ! cat "$@" 2>/dev/null | head -c 60000 | "$gh" issue create -R akikuno/TSUGIITO --title "$title" --body-file -; then
        echo "no issue could be opened: $title"
    fi
}

{
    # the code of main, kept apart from the clone the update works in
    git -c credential.helper= -c "credential.https://github.com.helper=!\"$gh\" auth git-credential" -C repo fetch --quiet origin &&
        rm -rf code/pipeline && git -C repo archive origin/main pipeline | tar -x -C code &&
        "$python" code/pipeline/monthly_update.py --version "$version"
    status=$?
    if [ $status -eq 0 ] && [ "${PUBLISH:-0}" = 1 ]; then
        "$python" code/pipeline/publish_release.py --version "$version" --publish
        status=$?
    elif [ $status -eq 0 ]; then
        status=4
    fi
    echo "exit status $status"
} > "$log" 2>&1

tail -n 30 "$log" > "$run/log_end.txt"
case $status in
    0) touch "$run/finished" ;;
    3) tell "TSUGIITO $version: 止める条件に当たったため公開していない" "$run/report.md" ;;
    4) tell "TSUGIITO $version: 公開の前に著者の確認が要る" "$run/report.md" ;;
    *) tell "TSUGIITO $version: 更新が途中で止まった" "$run/log_end.txt" ;;
esac
exit $status
