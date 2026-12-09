#!/bin/sh
# pr_head.sh [--git] NUMBER [DIR] -- a pull request's head as a tree in a folder, for a review. One plain command,
# for a session whose guard refuses git in a compound one. It fetches refs/pull/NUMBER/head from origin into
# refs/remotes/origin/pr/NUMBER and keeps that ref (git diff origin/main...origin/pr/NUMBER then reads the change),
# and writes the head's tree into DIR, a new folder under $TMPDIR by default. --git: the folder is a repository of
# one commit, for a check that asks git for its files. Two lines out: the folder, the head's sha. It never checks
# out, switches a branch or touches the working tree; a fetch or a tree that fails leaves no folder behind.
set -eu
git_too=''
if [ "${1:-}" = --git ]; then git_too=yes; shift; fi
case ${1:-} in ''|*[!0-9]*) echo "usage: sh test/pr_head.sh [--git] NUMBER [DIR]" >&2; exit 2 ;; esac
number=$1
git fetch -q origin "+refs/pull/$number/head:refs/remotes/origin/pr/$number" || { echo "pr_head: pull request $number could not be fetched from origin" >&2; exit 1; }
sha=$(git rev-parse --verify -q "refs/remotes/origin/pr/$number^{commit}") || { echo "pr_head: pull request $number has no head here" >&2; exit 1; }
made=''
if [ -n "${2:-}" ]; then
    dir=$2
    if [ -e "$dir" ]; then
        [ -d "$dir" ] && [ -z "$(ls -A "$dir")" ] || { echo "pr_head: $dir is there and is not an empty folder" >&2; exit 1; }
    else mkdir -p "$dir"; made=yes; fi
else dir=$(mktemp -d "${TMPDIR:-/tmp}/pr-$number.XXXXXX"); made=yes; fi
undo() { if [ -n "$made" ]; then rm -rf "$dir"; fi; }
# the archive as a file first: in a pipe, a tar that ends well would hide an archive that did not
if git archive --format=tar -o "$dir/.pr_head.tar" "$sha" && tar -xf "$dir/.pr_head.tar" -C "$dir" && rm -f "$dir/.pr_head.tar"; then :
else undo; echo "pr_head: the tree of $sha could not be written into $dir" >&2; exit 1; fi
if [ -n "$git_too" ]; then
    ( cd "$dir" && git init -q && git add -A && git -c user.name=pr_head -c user.email=pr_head@localhost -c commit.gpgsign=false commit -q --no-verify -m "pull request $number at $sha" ) \
        || { undo; echo "pr_head: $dir could not be made a repository" >&2; exit 1; }
fi
printf '%s\n%s\n' "$dir" "$sha"
