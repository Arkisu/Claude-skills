---
name: linux-network-port-triage
description: Diagnose "why can't I reach this service" on Linux, read-only. Walks listening state (ss), local reachability (curl, nc), firewall (ufw, nft, iptables), routes and DNS, port owner, TCP states, and basic tcpdump. Use for "connection refused", "port not open", "what is using port 8080", "service unreachable from another host".
---

# Linux network port triage

Checked against official docs; not run on Linux in this repo's CI.

For an admin or developer whose service does not answer. Work from the host outward, one layer at a time, and stop at the first layer that fails.

## Steps

1. Is anything listening? `ss -ltnp` (TCP) and `ss -lunp` (UDP). Flags: `-l` listening only, `-t`/`-u` TCP/UDP, `-n` no name resolution, `-p` show process. Read the Local Address column:
   - `127.0.0.1:PORT` or `[::1]:PORT`: loopback only, other hosts can never connect. Fix the service's bind address.
   - `0.0.0.0:PORT`: all IPv4 addresses.
   - `[::]:PORT` or `*:PORT`: all IPv6 addresses, and on most systems IPv4 too (depends on the `IPV6_V6ONLY` socket option and the `net.ipv6.bindv6only` sysctl).
   - A specific address (for example a LAN IP): only that interface.
   If the port is absent, the service is down or on another port; check its logs and unit (`systemctl status NAME`) before touching the network.

2. Who owns a port? `ss -ltnp 'sport = :8080'`. Quote the filter so the shell leaves it alone. The syntax is `sport|dport [OP] :PORT`. If the process column is empty, the socket belongs to another user; retry with sudo (the process column normally needs root to show other users' sockets, per ss/iproute2 behaviour, not run here).

3. Reachable from the same host? Use the address the service is bound to:
   - `curl -v http://127.0.0.1:8080/` shows connect, request and response. `curl: (7) Failed to connect ... Connection refused` means nothing is listening on that address and port. A hang until timeout means packets are being dropped (firewall or route), not refused.
   - `nc -zv 127.0.0.1 8080` tests the TCP handshake only (`-z` scan without sending data, `-v` verbose). Add `-u` for UDP, but UDP "success" is unreliable because there is no handshake.
   Local works but remote fails: go to step 4. Local also fails: back to step 1.

4. Firewall, read-only. Run whichever is active; several can coexist.
   - `sudo ufw status verbose` shows whether ufw is active, default policies and rules. On a fresh install ufw is disabled with default incoming policy deny.
   - `sudo nft list ruleset` prints the whole nftables ruleset. Look for `drop` or `reject` rules and policy on `input` chains that match your port.
   - `sudo iptables -S` prints rules as commands (add `-t nat` for the nat table). iptables may be a front end to nftables (`iptables-nft`), so its output can be a partial view; trust `nft list ruleset` when they differ.
   Cloud security groups and the router sit outside the host and none of these show them.

5. Addresses, routes, DNS.
   - `ip -br addr` brief list of interfaces and addresses (`-4` / `-6` restrict the family). Confirm the address the client is using exists on this host.
   - `ip route` shows the routing table; `ip route get 10.0.0.5` shows the exact route and source address the kernel would pick, without sending anything.
   - `resolvectl status` shows DNS servers per link when systemd-resolved is in use; `resolvectl query NAME` resolves through it.
   - `dig +short NAME` asks DNS directly; `getent hosts NAME` uses the system resolver path (nsswitch, `/etc/hosts`), which is what most programs see. If the two disagree, the problem is `/etc/hosts`, nsswitch or caching, not the DNS server.

6. Connection states. `ss -tan state time-wait` and `ss -tan state close-wait` list sockets by state (`-a` includes non-listening sockets; the state names are `established`, `time-wait`, `close-wait`, `listening` and others). `ss -s` prints totals.
   - TIME_WAIT: the side that closed first waits before releasing the port. Many of them are normal for short connections and rarely the cause of an outage.
   - CLOSE_WAIT: the peer closed and the local application never called close. A growing pile points to a leak in the application, not the network.

7. Last resort, packet capture. `sudo tcpdump -n -i any -c 20 port 8080` prints 20 packets and exits (`-n` no name lookups, `-i any` all interfaces, `-c` count). Read it as:
   - SYN arrives, no SYN-ACK back: firewall drop or nothing listening on that path.
   - SYN arrives, RST back: port closed.
   - No SYN at all: the problem is upstream (route, client, cloud firewall).
   Capturing needs elevated privileges. Packets can contain passwords, tokens and personal data, so capture only what you are authorized to see, filter narrowly, keep `-c` small, avoid `-A`/`-w` unless needed, and delete any saved file afterwards.

## Gotchas

- `ss` hides listeners by default; without `-l` or `-a` a healthy service seems missing.
- A name with `-n` omitted is shown as a service name (`http-alt`), which makes grepping for the number fail. Keep `-n`.
- The service bound to `127.0.0.1` while a reverse proxy or container connects from another namespace is a common cause of "works with curl on the host, fails from the container".
- `Connection refused` and a timeout are different failures; do not start with the firewall when you get a fast refusal.
- Rules in `ufw` do not show nftables rules added by Docker, libvirt or fail2ban. Always check `nft list ruleset` too.
- IPv6: a client resolving a name to `::1` or an AAAA record hits a different socket than `127.0.0.1`. Test both with `curl -4` and `curl -6`.

## Verify

After the fix, from the client machine run `nc -zv HOST PORT` and `curl -v http://HOST:PORT/`; on the server `ss -ltnp 'sport = :PORT'` should show the expected process and address, and `ss -tan state established '( sport = :PORT )'` should list the client connection.

## Related

Use `systemctl status` and `journalctl -u NAME` for service-side failures once the port is proven open.

## Sources

- https://man7.org/linux/man-pages/man8/ss.8.html
- https://man7.org/linux/man-pages/man8/ip.8.html
- https://man7.org/linux/man-pages/man8/ip-route.8.html
- https://man7.org/linux/man-pages/man8/ip-address.8.html
- https://man7.org/linux/man-pages/man1/resolvectl.1.html
- https://man7.org/linux/man-pages/man8/iptables.8.html
- https://man7.org/linux/man-pages/man7/tcp.7.html
- https://www.netfilter.org/projects/nftables/manpage.html
- https://manpages.ubuntu.com/manpages/noble/en/man8/ufw.8.html
- https://www.tcpdump.org/manpages/tcpdump.1.html
