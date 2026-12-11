#!/bin/sh
# Make your own copy of the jot sample project, ready for the factory.
set -eu

here=$(cd "$(dirname "$0")" && pwd)
target=${1:-"$HOME/jot-factory"}

if [ -e "$target" ]; then
  echo "$target already exists: pass another folder, e.g. ./workshop/start.sh ~/jot-2"
  exit 1
fi

mkdir -p "$(dirname "$target")"
cp -R "$here/jot" "$target"
cd "$target"
git init -q -b main
git config user.name >/dev/null 2>&1 || git config user.name "Workshop"
git config user.email >/dev/null 2>&1 || git config user.email "workshop@example.com"
git add -A
git commit -q -m "Start the jot workshop"

echo "Ready: $target"
echo "Next:"
echo "  cd \"$target\" && claude"
echo "  then type: /factory:triage"
