<p align="center"><img src="brand/furia.png" width="84" alt="FoFu mascot"></p>
<h1 align="center">FoFu</h1>
<p align="center"><strong>A self-hosted media center for Samsung Tizen TVs</strong></p>
<p align="center"><a href="#install-on-a-samsung-tv">Install on a Samsung TV</a> · <a href="#install-with-an-agent">Install with an agent</a> · <a href="#compatibility">Compatibility</a> · <a href="#troubleshooting">Troubleshooting</a> · <a href="#contributing">Contributing</a></p>

![FoFu demo showing the home screen, subtitle size, player controls, stream details and seek preview](docs/demo/fofu.gif)

[Watch the 1080p demo](docs/demo/fofu.mp4) · [Full-size screenshots](#screenshots) · [Public-domain artwork credits](docs/artwork.md)

Browse movies and shows with your Samsung remote. Press **OK** to play. FoFu picks a compatible source, remembers your position and lets you set different audio languages for movies and animation. During playback, press **↓** to change tracks or check what Samsung AVPlay reports.

**Already have Jellyfin?** Connect it to FoFu and add a [TMDB API Read Access Token](https://www.themoviedb.org/settings/api). TMDB supplies the catalog and artwork. Jellyfin supplies the video. FoFu matches the two by TMDB ID.

**[ARVIO](https://github.com/ProdigyV21/ARVIO) is optional.** If your server exposes compatible TMDB routes, FoFu can use those instead of a TMDB token. You can also [connect a read-only snapshot](#use-an-arvio-profile) to reuse your active profile, watchlist and supported add-ons.

## Install on a Samsung TV

FoFu has two parts. The **FoFu Docker container** runs on your Linux server. A **signed TV app** connects to that container over your home network. You can turn off the computer used to sign the app after installation. Keep the server running while you watch.

The app targets **Tizen 6.0 or later**. This is a developer installation. You need a Samsung account to sign the app for your TV. The public build is a preview. The private build has run on a Samsung S90C.

### 1. Start the server

Run this in a terminal on your Linux server with [Docker Engine and Compose](https://docs.docker.com/engine/install/) installed. Use your regular Docker user.

~~~sh
wget -qO- https://raw.githubusercontent.com/dieegov/FoFu/main/install.sh | bash
~~~

[Review the installer](install.sh) before running it. Already downloaded FoFu? Run `bash install.sh --local` from the extracted folder instead.

1. Confirm the server IP. Enter the TV's IP from **Settings → Network → Network Status → IP Settings**. If SDB already sees the TV, the installer suggests its address.
2. Confirm your Jellyfin server if detected. If prompted to use ARVIO, enter **n** to connect directly to TMDB. Press Enter at the Jellyfin key prompt to finish setup on your phone.
3. Confirm startup. Wait for **FoFu is ready**. The installer prints the private folder to copy to your signing computer in step 5.

The installer checks Docker, looks for locally published ARVIO and Jellyfin containers, and picks a free port starting at 4332. It saves a new installation in `~/fofu` and leaves existing installations alone. Keep the chosen port accessible only to the TV and, temporarily, your phone. The container uses Linux host networking.

### 2. Check your connections

If you chose phone setup, continue to step 3 and return here after pairing. Otherwise run these commands in the FoFu folder:

~~~sh
cd ~/fofu
docker compose ps
docker compose exec fofu python check.py
~~~

Look for **healthy**, **Bridge OK** and a trending count. If you see **No media provider configured**, connect Jellyfin or Meteor in step 6.

<details>
<summary>Manual connections, custom ports or a separate ARVIO host</summary>

If detection missed a service, edit `fofu-data/config.json` and run `docker compose restart fofu`. To run the bridge without Docker, see [Manual Python setup](docs/setup.md).

**Choose a catalog and a video source.** A catalog alone shows posters but cannot play a movie.

| What you have | What to enter |
| --- | --- |
| ARVIO with a compatible metadata endpoint | Set `arvio_url` to its base URL. For example, use `http://127.0.0.1:4330` only if that is where your server exposes ARVIO. Verify that `/api/tmdb/movie/157336` returns movie JSON. |
| No compatible ARVIO endpoint | Leave `arvio_url` empty and set `tmdb_read_token` to your [TMDB API Read Access Token](https://www.themoviedb.org/settings/api), without the Bearer prefix. |
| Jellyfin library | Set `jellyfin_url` to the server root and `jellyfin_token` to a dedicated key from **Dashboard → API Keys**. Check that a test movie has a TMDB ID. |
| Meteor with TorBox | Set `meteor_manifest` to your private supported Meteor manifest URL. FoFu uses cached sources. Keep this URL private. |

</details>

### 3. Enable Developer Mode on the TV

1. On the **signing computer**, install [Tizen Studio and the Samsung TV SDK](https://developer.samsung.com/smarttv/develop/getting-started/setting-up-sdk/installing-tv-sdk.html). In Package Manager, install **TV Extensions**, **Samsung Certificate Extension** and the CLI tools.
2. On the **TV**, open **Smart Hub → Apps → App Settings**. Enter **12345** with the remote or the on-screen number pad. On some models, enter it directly in Apps.
3. Turn **Developer Mode** on. Enter the **signing computer's IP** from step 1. Confirm and restart the TV.
4. In **Tizen Studio → Tools → Device Manager**, open **Remote Device Manager → +**. Give the TV a name, enter the **TV's IP**, leave the default port and click **Add**. Switch **Connection** on.

[Samsung's illustrated TV connection guide](https://developer.samsung.com/smarttv/develop/getting-started/using-sdk/tv-device.html)

### 4. Sign for your TV

1. Keep the TV connected. Open **Tools → Certificate Manager → + → Samsung → TV**.
2. Name the profile **FoFuTV**. Create an author certificate, choose a password and sign in when prompted. Back up this certificate and password for updates.
3. Create a distributor certificate. Select **Public** and use **+** to add the connected TV's **DUID**. Finish the wizard.
4. Return to **Device Manager**, right-click the connected TV and select **Permit to install applications** if available.

The DUID identifies your TV for signing. The serial in the next step identifies the connected device for installation. [Samsung certificate walkthrough](https://developer.samsung.com/smarttv/develop/getting-started/setting-up-sdk/creating-certificates.html)

### 5. Package, install and launch

On the **signing computer**, securely copy the entire generated `fofu-data/dist/tv` folder from the server. Open a terminal in that copy. You should see `config.xml`, `index.html` and `device.js`. The repository's `app/` folder alone is missing the connection settings.

Make sure the SDK's `tools` and `tools/ide/bin` folders are on your PATH. On macOS or Linux with Tizen Studio in your home directory, run:

~~~sh
export PATH="$HOME/tizen-studio/tools:$HOME/tizen-studio/tools/ide/bin:$PATH"
~~~

Check the TV connection and package the generated web app:

~~~sh
sdb devices
tizen package -t wgt -s FoFuTV -- .
~~~

Find the row marked `device` in the first command's output. Copy its first column. Replace `TV_SERIAL` below with that exact value, including the port if shown. Use the filename printed by the package command if it differs from `FoFu.wgt`.

~~~sh
tizen install -s TV_SERIAL --name FoFu.wgt -- .
tizen run -s TV_SERIAL -p FoFuCinema.TV
~~~

FoFu should open on the TV. You can launch it again from Apps. Keep the signed widget private. [Samsung CLI reference](https://developer.samsung.com/smarttv/develop/getting-started/using-sdk/command-line-interface.html)

### 6. Play your first movie

Choose a menu language with **← →** and confirm with **OK**. If you configured the server earlier, choose **Continue without changes**. Otherwise select **Set up by phone** and scan the QR code within three minutes. The phone needs temporary access to the chosen TCP port on the same trusted LAN. Pairing uses unencrypted HTTP.

Review audio, subtitles and quality, then choose **Save and go home**. Press **↑ ← OK** from Home to open Settings. Under **Server → Test connections**, check your catalog and source. Open **My NAS** for Jellyfin or pick a catalog title with an available source. Press **OK** to play.

## Install with an agent

Copy this prompt into a coding agent with terminal access to your Linux server and, if available, your Tizen signing computer.

~~~text
Install FoFu from https://github.com/dieegov/FoFu on my home server and
Samsung TV. Read README.md and inspect install.sh before running it.

Check Docker, Compose, LAN addresses, existing FoFu services and connected
Tizen devices. Look for Jellyfin and ARVIO in local Docker port mappings.
Use TMDB directly unless I choose an existing compatible ARVIO server.
Do not install ARVIO.
Preserve existing services, configurations, signing keys and watch history.
If FoFu is already running, verify it and reuse it. Ask me before replacing
an installation or interrupting playback.

For a fresh install, download the repository and run bash install.sh --local
in an interactive terminal. Use the detected addresses when unambiguous.
Ask for the TV IP if needed. Skip secret prompts so I can enter credentials
by phone. Keep the service on my LAN.

Check container health and run docker compose exec fofu python check.py.
Verify the generated fofu-data/dist/tv project. If the TV is connected and
a valid Samsung signing profile is available, package, install and launch
FoFu using the Tizen CLI. Otherwise tell me the exact next step on the TV
or signing computer. Leave Samsung sign-in and passwords to me.

Report the server address, install folder, what you verified and anything
still pending. Never print tokens, private URLs or device keys.
~~~

## Compatibility

| Service | Support |
| --- | --- |
| TMDB + Jellyfin | Browse the TMDB catalog and play matching movies and episodes from your Jellyfin library. |
| ARVIO (optional) | Compatible metadata routes can supply the catalog. A separate read-only snapshot can supply the active profile, local watchlist and supported add-ons. FoFu keeps its own playback history. |
| Meteor + TorBox | Cached streams through a supported Meteor configuration. No automatic NAS downloads in the public build. |
| Plex, Emby and other add-ons | No direct adapters. An integration working in ARVIO does not guarantee FoFu can use it. |

FoFu uses Samsung AVPlay for direct playback. The container includes FFmpeg for keyframe previews and ffprobe for stream details. It does not transcode the movie.

### Use an ARVIO profile

If your installation exports a compatible snapshot, create `compose.override.yaml` next to `compose.yaml`. Replace the example path with a directory containing only the exported snapshot. Give the container user read access.

~~~yaml
services:
  fofu:
    volumes:
      - /srv/arvio-export:/arvio:ro
~~~

Set `state_file` to `/arvio/state.json` in `fofu-data/config.json` and run `docker compose up -d --force-recreate`. The snapshot must contain `data.profiles`, an active profile and compatible add-on records. Locked and kids profiles are rejected. FoFu does not log into ARVIO Cloud or write back to the snapshot.

## Languages

Choose English, Spanish, Brazilian Portuguese, European Portuguese, Japanese or Simplified Chinese during setup or in **Settings → Home & menus → Menu language**. The catalog requests titles in that language when available. Under **Audio & subtitles**, choose separate preferences for movies, animation and subtitles. Availability depends on the tracks in each file.

## Screenshots

| First launch | Subtitle preview |
| --- | --- |
| ![Choose animation audio](docs/screenshots/guide.jpg) | ![Adjust subtitle size](docs/screenshots/settings.jpg) |
| **Loading a movie** | **Player controls** |
| ![Loading The General](docs/screenshots/loading.jpg) | ![Select a subtitle track](docs/screenshots/player.jpg) |
| **Seek preview** | **Stats for nerds** |
| ![Preview a nearby keyframe](docs/screenshots/seek.jpg) | ![Compare the file and active stream](docs/screenshots/stats.jpg) |

[Home screen in full resolution](docs/screenshots/home.jpg) · [Artwork sources](docs/artwork.md)

The English demo uses *The General* (1926), a sample profile and simulated playback data. Press **← →** to preview in 10-second steps, hold for 30-second steps, **OK** to play from there or **Back** to cancel. The stats panel shows file and stream details. It cannot verify the panel's HDR mode or the receiver's audio output.

## Troubleshooting

| Symptom | What to check |
| --- | --- |
| No device in `sdb devices` | Confirm Developer Mode has the signing computer's IP, restart the TV and reconnect in Device Manager. |
| Certificate or installation rejected | Check the signing profile, the TV's DUID and installation permission. Updates require the same author certificate. |
| FoFu keeps reconnecting | Run `docker compose logs --tail 40 fofu`. Verify both IPs, the firewall and the device key. Guest Wi-Fi can isolate devices. |
| Posters appear but playback fails | Test the media provider. Check the movie's TMDB ID, the audio codec and the selected source. |
| Permission denied under /data | Check that FOFU_UID and FOFU_GID in .env match the owner of fofu-data. |

After editing the config, run `docker compose restart fofu`. After a code update, run `docker compose up -d --build`. For changes to the TV app, server address, port or device key, copy the fresh TV project and repeat step 5 using the same certificate. Keep `fofu-data/` backed up and private.

## Contributing

**All pull requests are welcome.** Documentation corrections, translations, bug fixes and new features are all appreciated. For TV changes, include your model, Tizen version and the remote buttons you tested. Remove personal data and credentials before sharing logs or screenshots. See [Security](SECURITY.md).

To run the tests with the development dependencies installed:

~~~sh
python -m unittest -v
node controls.cjs
LANG_TEST=en node controls.cjs
~~~

FoFu is an independent community project by Diego Vieira. It uses the TMDB API and is not endorsed or certified by TMDB. Use only content and services you are authorized to access.

## Support FoFu

I built FoFu for the TV in my living room. If you’re using it in yours and feel like buying me a coffee, thank you!

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/X3D12DD694)

## Why FoFu?

Fúria was my first cat. FoFu was my nickname for her. I lost her in November 2025.

I always find a way to include her in whatever I’m working on. It’s how I keep her close. This time I named the whole project after her.
