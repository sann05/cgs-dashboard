// What this copy offers the page: the WalletConnect project ID (a secret of
// the Pages project). There is no Zerion key here: each visitor brings their
// own, see zerion/[[path]].js. The local server.py answers the same path from .env.
export const onRequestGet = ({ env }) =>
  Response.json({ walletconnect: env.WALLETCONNECT_PROJECT_ID || "" }, { headers: { "Cache-Control": "no-store" } });
