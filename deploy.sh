#!/bin/sh
# Publishes static/ plus functions/ to Cloudflare Pages. First time:
# npx wrangler login, then, for the WalletConnect button, once:
#   npx wrangler pages secret put WALLETCONNECT_PROJECT_ID --project-name cgs-dashboard
# There is no Zerion key to set: each visitor enters their own on the page.
set -eu
cd "$(dirname "$0")"
npx -y wrangler@4 pages deploy static --project-name "${CGS_PAGES_PROJECT:-cgs-dashboard}" --branch main --commit-dirty=true
