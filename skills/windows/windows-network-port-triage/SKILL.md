---
name: windows-network-port-triage
description: Diagnose "why can't I reach this service" on Windows, in order - is anything listening, is it reachable, does the firewall block it, does DNS resolve, is the route right, is the port reserved. Use for "port 8080 not reachable", "connection refused", "Test-NetConnection fails", "what is using this port", "curl not working in PowerShell".
---

# Windows network and port triage

Checked against official docs; not run on Windows in this repo's CI.

For anyone on Windows who cannot reach a service (local dev server, remote host, a port that "should be open"). Work top to bottom: each step rules out one layer so you stop guessing.

## Steps

1. **Is something listening locally?** (skip for purely remote targets)
   ```powershell
   Get-NetTCPConnection -State Listen -LocalPort 8080 |
     Select-Object LocalAddress, LocalPort, OwningProcess
   ```
   No output means nothing is listening: the service is not running or bound a different port. Classic equivalent: `netstat -ano | findstr :8080` (`-a` all, `-n` numeric, `-o` adds the PID).

2. **Who owns it?** Feed the PID from `OwningProcess` (last netstat column) to:
   ```powershell
   Get-Process -Id 4242
   ```
   Add `-IncludeUserName` for the owner (needs an elevated shell). If it is the wrong program, you found a port conflict.

3. **Read the bind address.** In `LocalAddress`, `127.0.0.1` (or `::1`) means loopback only: reachable from this machine, never from another one. `0.0.0.0` (or `::`) means all interfaces. Fix a "works on my machine only" report by making the app bind `0.0.0.0` or the LAN address, not by touching the firewall.

4. **Is it reachable from the client?** Run on the machine that fails:
   ```powershell
   Test-NetConnection example-host -Port 443 -InformationLevel Detailed
   ```
   `TcpTestSucceeded : True` means TCP connects, so the network and firewall are fine and the problem is above TCP (TLS, HTTP, auth). `False` means continue with steps 5-8. Detailed output also shows `RemoteAddress` (what DNS returned), `InterfaceAlias`, `SourceAddress` and `NetRoute (NextHop)`. `-InformationLevel Quiet` returns just True/False.

5. **Firewall.** Check profiles first, then rules for the port:
   ```powershell
   netsh advfirewall show allprofiles
   Get-NetFirewallPortFilter -Protocol TCP | Where-Object LocalPort -eq 8080 |
     Get-NetFirewallRule | Select-Object DisplayName, Enabled, Direction, Action
   ```
   Ports live in separate filter objects, so you query the port filter and pipe to the rule. Look for an enabled `Inbound` rule with `Action Allow`. Remember the rule's `Profile` must match the network's active profile (a Public network will not use a Private-only rule).
   To open a port (administrator shell required; this changes the machine's firewall, so scope it and remove it later):
   ```powershell
   New-NetFirewallRule -DisplayName "Dev 8080 in" -Direction Inbound `
     -Protocol TCP -LocalPort 8080 -Action Allow -Profile Private
   Remove-NetFirewallRule -DisplayName "Dev 8080 in"   # when done
   ```
   `-Protocol TCP` is required whenever you give a numeric port.

6. **DNS.**
   ```powershell
   Resolve-DnsName example-host -DnsOnly
   Resolve-DnsName example-host -Server 1.1.1.1 -DnsOnly   # compare with another resolver
   ```
   `-DnsOnly` skips LLMNR/NetBIOS so you test real DNS. If the answer is stale or wrong, `ipconfig /flushdns` clears the client resolver cache (`ipconfig /displaydns` shows it; the cache also preloads the hosts file). Check `C:\Windows\System32\drivers\etc\hosts` for overrides.

7. **Routes and path.**
   ```powershell
   Get-NetRoute -DestinationPrefix 0.0.0.0/0     # default gateway(s); lowest metric wins
   tracert /d example-host                         # /d skips reverse DNS, faster
   ```
   A missing default route, or a VPN adapter with a lower metric, sends traffic the wrong way. `tracert` uses ICMP: rows of `*` mean a hop does not answer ICMP, not necessarily a break. Where the trace stops is a hint, not proof.

8. **Reserved ports (local bind fails).** If the app cannot bind and reports access denied or error 10013 while step 1 shows nothing listening:
   ```powershell
   netsh int ipv4 show excludedportrange protocol=tcp
   ```
   Any range containing your port is reserved by the OS (often Hyper-V or WinNAT; community reports, not a Learn page). Pick a port outside every listed range.

9. **HTTP test tool.** In Windows PowerShell 5.1, `curl` is an alias for `Invoke-WebRequest`, with different flags and output. Call the real tool as `curl.exe -v http://localhost:8080/`. PowerShell 7+ has no such alias.

## Gotchas

- `Test-NetConnection host -Port N` tests TCP only. A successful ping does not prove a port is open, and a failed ping (ICMP blocked) does not prove the host is down.
- `findstr :8080` also matches `:80800` and remote ports; read the column, or use the PowerShell query in step 1.
- A listening socket on `127.0.0.1` passes a local test and fails every remote one; always test from the failing client.
- Inbound rules are per profile; Windows picks the profile per network (Domain, Private, Public).
- Firewall changes need an elevated shell. Without it the cmdlet fails with an access error; do not work around that with broad allow rules.
- A name that resolves to both IPv4 and IPv6 may fail on one family; compare with `Resolve-DnsName -Type A` and `-Type AAAA`.

## Verify

Start a throwaway listener, then walk steps 1-4 against it:
```powershell
python -m http.server 8080            # in one window (binds all interfaces)
Get-NetTCPConnection -State Listen -LocalPort 8080
Test-NetConnection localhost -Port 8080   # expect TcpTestSucceeded : True
```
Stop the server with Ctrl+C; step 1 should then return nothing.

## Sources

- https://learn.microsoft.com/en-us/powershell/module/nettcpip/get-nettcpconnection
- https://learn.microsoft.com/en-us/powershell/module/nettcpip/test-netconnection
- https://learn.microsoft.com/en-us/powershell/module/nettcpip/get-netroute
- https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.management/get-process
- https://learn.microsoft.com/en-us/powershell/module/netsecurity/get-netfirewallrule
- https://learn.microsoft.com/en-us/powershell/module/netsecurity/get-netfirewallportfilter
- https://learn.microsoft.com/en-us/powershell/module/netsecurity/new-netfirewallrule
- https://learn.microsoft.com/en-us/powershell/module/dnsclient/resolve-dnsname
- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/netstat
- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/ipconfig
- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/tracert
- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/netsh-interface
- https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/netsh-advfirewall
- https://learn.microsoft.com/en-us/windows/curl/
