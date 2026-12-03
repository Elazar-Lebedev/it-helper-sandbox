#!/bin/sh
# One-time setup: use the repo's hooks and a no-reply identity.
git config core.hooksPath scripts/hooks
echo "hooks installed. Set your identity: git config user.name <github-username>; git config user.email <id>+<username>@users.noreply.github.com"
