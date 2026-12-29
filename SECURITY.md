# Security / Segurança

Run on a trusted private LAN only. Do not expose the HTTP port via public proxies, tunnels or port forwarding. Traffic is unencrypted. The bridge checks the client IP, uses a device key for API calls and temporary playback URLs for AVPlay. Local artwork uses IP filtering. A Jellyfin API key can grant broad library access. Protect the entire machine and use dedicated, revocable credentials.

Use somente em rede local confiável. O tráfego HTTP não é criptografado. Não exponha a porta à internet. Proteja o servidor e use chaves exclusivas e revogáveis. A chave do Jellyfin pode liberar acesso à biblioteca inteira.

Never share / Nunca compartilhe:
- fofu-data/, config.json, private/, dist/, device.js, *.wgt
- ARVIO snapshots, manifests, signed URLs, playback history
- certificates, passwords, raw logs, screenshots of settings

If exposed, rotate provider tokens, stop the bridge, remove private/key, rebuild and reinstall. Report security problems privately to the maintainer through GitHub private vulnerability reporting if enabled. Never post secrets in issues.

Em caso de vazamento, revogue os tokens, pare o servidor, remova private/key, gere um novo pacote e reinstale. Informe problemas de forma privada. Não publique dados sensíveis em issues.
