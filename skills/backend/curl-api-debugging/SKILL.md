---
name: curl-api-debugging
description: Use curl to see exactly what an HTTP API call sends and receives. Covers -v, --trace-ascii, -w timing to find slowness, --fail-with-body, correct JSON bodies, auth without shell-history leaks, redirects, --resolve before DNS, cookies, proxies, exit codes. Use for "my API call fails", "curl 500", "why is this request slow".
---

# Debug an API call with curl

For a developer whose request fails or is slow and who needs to see what really goes over the wire, then reproduce it in a minimal, repeatable form. Examples below were run with curl 8.7.1 against a local test server on 127.0.0.1:18083.

## Steps

1. Look at the request and response headers: `curl -sv http://127.0.0.1:18083/ok`. `-s` drops the progress meter that otherwise tangles with `-v`. Lines starting `>` are sent, `<` are received, `*` is curl's own notes.
   ```
   > GET /ok HTTP/1.1
   > Host: 127.0.0.1:18083
   > Accept: */*
   < HTTP/1.1 200 OK
   < Content-Type: application/json
   ```
2. Just the response headers plus body: `curl -si URL`. Headers only: `curl -sI URL` (sends HEAD, so a server that does not implement HEAD answers 501 or 405, which is not your bug).
3. Need the raw bytes, including the body you sent: `curl -s --trace-ascii trace.txt -d '{"a":1}' URL`. The file shows `=> Send header`, `=> Send data`, `<= Recv header`, `<= Recv data`, each with hex offsets. This is how you catch a wrong `Content-Type` or a body that was altered (see Gotchas).
4. Find where the time goes with `-w` variables, throwing the body away:
   `curl -s -o /dev/null -w 'dns=%{time_namelookup} connect=%{time_connect} ttfb=%{time_starttransfer} total=%{time_total}\n' URL`
   ```
   dns=0.000043 connect=0.000757 ttfb=1.506149 total=1.506193
   ```
   Times are cumulative seconds from the start. Large dns means resolver trouble; connect minus dns is TCP; `time_appconnect` (TLS done, 0 for plain http) minus connect is the TLS handshake; ttfb minus connect is the server thinking (here a 1.5 s handler); total minus ttfb is download. `-w '%{json}'` prints every variable as one JSON object for `jq`.
5. Make failures loud and keep the error body: `curl -sS --fail-with-body URL`. `-S` re-enables the error message that `-s` hides. Plain `--fail` throws the body away; `--fail-with-body` (curl 7.76+) prints it and still exits 22:
   ```
   curl: (22) The requested URL returned error: 500
   {"error":"db_down","detail":"connection refused"}
   ```
   Without either flag, a 500 exits 0 and scripts think it worked. To see just the status: `-o /dev/null -w '%{http_code}\n'`.
6. Send JSON correctly. Shortest: `curl -s --json '{"name":"x"}' URL` (curl 7.82+) which sets `Content-Type: application/json` and `Accept: application/json` and sends the bytes untouched. From a file: `--json @body.json`, or the older spelling `-H 'Content-Type: application/json' --data-binary @body.json URL`. Use `--data-binary` rather than `-d @file` because `-d` strips newlines and carriage returns from files (per the curl man page, not run here).
7. Read JSON responses with jq: `curl -s URL | jq .` or `curl -s URL | jq -r .error`. Combined with `--fail-with-body`, check curl's own status in zsh with `$pipestatus[1]` (bash: `${PIPESTATUS[0]}`); `$?` would report jq's. Observed: `pipe-exit=22`.
8. Keep secrets out of shell history and process lists. Put the header in a file with mode 600 and load it with `-H @file`:
   ```
   printf 'Authorization: Bearer TOKEN\n' > auth.hdr; chmod 600 auth.hdr
   curl -s -H @auth.hdr URL
   ```
   For basic auth use a netrc: a file containing `machine HOST login USER password PW`, mode 600, used as `curl --netrc-file netrc URL` (`-n` reads `~/.netrc`). The request then carries `Authorization: Basic ...`. A command line is visible in `ps` and history; a file is not.
9. Follow redirects with `-L`. Without it you see the 302 and its `Location:` header. With it, confirm where you ended up:
   `curl -sL -o /dev/null -w '%{http_code} %{url_effective} redirects=%{num_redirects}\n' URL`
   gives `200 http://127.0.0.1:18083/ok redirects=1`. A POST redirected by 301/302 is re-sent as GET by default; add `--post301 --post302` only if the API requires otherwise (man page, not run here).
10. Test a host before its DNS exists or points elsewhere. `--resolve NAME:PORT:IP` pins the lookup and keeps `Host:` and TLS SNI as NAME:
    `curl -s --resolve api.example.test:18083:127.0.0.1 http://api.example.test:18083/whoami` returned `"host": "api.example.test:18083"`. `--connect-to HOST:PORT:IP:PORT` redirects the connection to another address and port while the URL stays as is: `--connect-to api.example.test:80:127.0.0.1:18083 http://api.example.test/whoami`. Without either, the same URL fails with exit 6.
11. Pick the HTTP version to rule out protocol problems: `--http1.0`, `--http1.1`, `--http2`, `--http3` (needs an HTTP/3 build; not run here). Check what was used: `-w '%{http_version}\n'` printed `1.1`. Over plain http, `--http2` sends an `Upgrade: h2c` request and a server that ignores it stays on 1.1; HTTP/2 normally needs https.
12. Proxies: `-x http://PROXY:PORT URL` makes curl send an absolute-URI request line (`GET http://example.test/whoami HTTP/1.1`) to the proxy. `--noproxy '*'` ignores `http_proxy`/`https_proxy` environment variables, which is the first thing to try when curl behaves differently from your code.
13. Cookies: `-c jar.txt` saves cookies from the response, `-b jar.txt` sends them. After `curl -s -c jar.txt URL/cookie`, `curl -s -b jar.txt URL/whoami` showed `"cookie": "sid=abc123"`. Use both flags together on every call to keep a session across a multi-step flow.
14. Branch on the exit code in scripts: 6 cannot resolve host, 7 cannot connect, 22 HTTP error under `--fail`/`--fail-with-body`, 28 timeout (set one with `-m SECONDS` or `--connect-timeout`), 35 TLS handshake problem, 60 certificate not trusted. Observed 6, 7, 28 and 22 here; 35 and 60 are from the curl man page (not run here).

## Gotchas

- `-d` defaults the type to `application/x-www-form-urlencoded`. `curl -d '{"name":"x"}' URL` looked fine, but the trace showed the wrong Content-Type and a strict server rejects it. Always add `-H 'Content-Type: application/json'` or use `--json`.
- Single quotes inside JSON are not JSON. `-d "{'name':'x'}"` returned `{"error":"invalid_json"...}` from the server. Prefer `--json @file` for anything nested so shell quoting is out of the picture.
- `-v` and `--trace-ascii` print the `Authorization:` header and cookies in clear text (`> Authorization: Bearer s3cret` appeared even when loaded from a file). Redact before pasting logs into tickets or chat.
- `-I` is HEAD, not GET with headers hidden. To see headers of a real GET use `-si`.
- `-s` alone hides connection errors; you get no output and exit 7. Use `-sS`.
- `time_starttransfer` includes everything before the first byte, so it hides whether the delay was network or server; compare it to `time_connect` and `time_pretransfer`.
- A stray proxy environment variable explains "works in curl, fails in my app" or the reverse; check `env | grep -i proxy`.

## Verify

Start any local server, then run `curl -sS --fail-with-body -w '\n%{http_code} %{time_total}s\n' URL`. A passing call prints the body, the status and the elapsed time and exits 0; a failing one prints the error body and exits non-zero. Confirm the exit code with `echo $?`.

## Related

- `jq` manual for filtering bodies: `jq -r`, `jq -c`, `jq 'keys'`.
