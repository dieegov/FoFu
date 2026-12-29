# Install FoFu on a Samsung TV

[Português](instalacao.md) · [Overview](../README.md)

The **host** runs Python while you watch. The **development computer** signs the app. They can be the same machine. Use a trusted LAN, reserve both the TV and host addresses in your router and keep the host awake. The commands below use a POSIX shell.

## 1. Prepare the host

Download and extract the repository or clone it. In the folder containing server.py run:

~~~sh
python3 -m venv .venv
. .venv/bin/activate
python -m pip install -r requirements.txt
cp -n config.example.json config.json
chmod 600 config.json
~~~

Edit config.json with a local text editor. Keep the double quotes and do not add comments. The example starts on loopback so it cannot accidentally serve your LAN.

| Setting | What to enter |
| --- | --- |
| host, tv | The host and TV LAN IPv4 addresses, respectively. No protocol or port. |
| port | 4332 by default. Allow TCP from the TV. Temporarily allow the phone IP for pairing. |
| language | en, es, pt-BR, pt-PT, ja, zh-CN |
| audio | en, es, pt-BR, pt-PT, ja, zh-CN |
| animation_audio | en, es, pt-BR, pt-PT, ja, zh-CN |
| subtitles | en, es, pt-BR, pt-PT, ja, zh-CN, off |
| tmdb_read_token | Your [TMDB API Read Access Token](https://www.themoviedb.org/settings/api), without a Bearer prefix |
| jellyfin_url | Jellyfin server root including scheme and port, for example http://127.0.0.1:8096 if on this host |
| jellyfin_token | A dedicated key from Jellyfin Dashboard → API Keys. Give it a unique name so you can revoke it. |

Start with a movie in Jellyfin that has a TMDB ID and a codec your TV supports. Leave other fields empty. An API key can expose the whole library. Use only with trusted household members.

### Optional phone setup

To enter service credentials on a phone, set host and tv first, leave provider fields empty and continue with steps 2 and 3. Skip the catalog check until pairing is complete. The bridge must be able to write config.json and its parent directory.

Open ⚙ → Server → Set up by phone. Scan the one-time QR code on the same trusted network within three minutes. Enter the TMDB token, Jellyfin URL and key, or your private Meteor manifest. Blank fields keep existing values. Use Test connections afterwards. Back cancels pairing. The phone sends credentials over **unencrypted HTTP**. Use manual configuration instead on any untrusted network. Remove the phone firewall exception afterwards.

## 2. Build and run

~~~sh
python build.py
python server.py
~~~

Keep the second command running. In a second terminal in the same folder, test the host without printing secrets:

~~~sh
. .venv/bin/activate
python check.py
~~~

Expect a reachable bridge and a count of trending titles. If you use Jellyfin, check the library count. A zero count can mean missing TMDB IDs. The host must have the configured address. Run from the project root after each reboot.

## 3. Connect and sign

1. Install [Tizen Studio and Samsung TV tools](https://developer.samsung.com/smarttv/develop/getting-started/setting-up-sdk/installing-tv-sdk.html), including TV Extension, Samsung Certificate Extension and CLI tools.
2. Follow [Samsung TV Device](https://developer.samsung.com/smarttv/develop/getting-started/using-sdk/tv-device.html). On supported TVs open Apps, enter 12345, enable Developer Mode, enter the **development computer** IP and restart the TV. Connect to the TV IP in Remote Device Manager.
3. In Certificate Manager create a Samsung TV profile with an author certificate and distributor certificate including this TV's DUID. Save the author certificate and password privately for updates. In Device Manager use **Permit to install applications** if available. See [Samsung certificate instructions](https://developer.samsung.com/smarttv/develop/getting-started/setting-up-sdk/creating-certificates.html).
4. If signing elsewhere, copy only dist/tv securely to that computer. With the Tizen CLI and sdb on PATH, run the following in the directory containing config.xml. Replace MyProfile with the signing profile and TV_SERIAL with the serial shown by sdb. Use the actual generated widget filename if different.

~~~sh
sdb devices
tizen package -t wgt -s MyProfile -- .
tizen install -s TV_SERIAL -n FoFu.wgt
~~~

See [Samsung CLI](https://developer.samsung.com/smarttv/develop/getting-started/using-sdk/command-line-interface.html). Launch FoFu from Apps. Open My NAS, select the test movie and press OK. Check pause, seek, audio and Back. Watch beyond 5 seconds and exit before 96% to test resume on reopening Home.

## Optional integrations

- **arvio_url** replaces the TMDB token when a self-hosted bridge serves TMDB-compatible JSON at /api/tmdb/movie/ID and related routes, including external_ids. Use its base URL. A standard ARVIO web installation may lack this endpoint.
- **state_file** is an absolute path to an existing, trusted, read-only JSON snapshot. The adapter expects data.profiles, data.activeProfileId, data["installed.addons"] and optionally data["watchlistOutbox.v1:local-device"]. This is a custom integration. No browser login or cloud sync is performed. Jellyfin credentials remain separate.
- **meteor_manifest** optionally takes your own private HTTPS Meteor manifest on meteorfortheweebs.midnightignite.me for authorized, cached TorBox sources. The manual manifest takes precedence over a snapshot. Only supported Meteor and TorBox hosts are accepted. Never paste this URL into an issue. Leave blank to use Jellyfin alone without a snapshot.

## Using the remote

From Home, press ↑ ← OK. Select a group with ↑ ↓, enter with OK, change values with ← → and press Back twice to save. In Arrange home rows, use ← → to move the selected row and OK to hide or restore it. At least one row stays visible. Reset requires confirmation and preserves history and connections.

Playback respects language and compatibility before resolution. A file size limit excludes unknown sizes. Prefer NAS is a tie-breaker at matching quality. Next episode gives you six seconds to cancel with Back. Automatic skips require [Jellyfin media segments](https://jellyfin.org/docs/general/server/metadata/media-segments/) on local videos. Subtitle timing uses [Samsung AVPlay](https://developer.samsung.com/smarttv/develop/api-references/samsung-product-api-references/avplay-api.html) and can vary by track and TV.

## Updates and troubleshooting

Stop Python before editing settings. Restart it after any change. Changes made in the TV settings menu apply without reinstalling. For host or port changes, rebuild, sign and reinstall with the same author certificate. Keep dist/tv free of old widgets and signatures by moving the previous directory aside before rebuilding. If the key leaks, remove private/key, rebuild, restart and reinstall. Revoke exposed service credentials separately.

- Reconnecting → check host address, firewall, TV address and matching build key. Guest Wi-Fi often isolates devices.
- Installation rejected → check Developer Mode, DUID, certificate validity and installation permission. See [Samsung FAQ](https://developer.samsung.com/smarttv/develop/faq/tizen-studio.html).
- Empty sources → verify TMDB IDs, Jellyfin access and the exact episode number. Check that at least one media source is configured.
- Playback failure → try another source with a supported audio/video codec. The bridge does not convert media. After a server restart reopen the title to refresh tickets.
